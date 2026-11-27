# Plan Técnico: Analítica, ML y Gráficos

**Especificaciones de origen:** [`../00_SPEC_PORTAL_MAESTRO.md`](../00_SPEC_PORTAL_MAESTRO.md) y [`../04_SPEC_ANALITICA_Y_GRAFICOS.md`](../04_SPEC_ANALITICA_Y_GRAFICOS.md).  
**Dependencias:** modelos `Ticket` y `TicketHistory` de los ciclos 02 y 03; autenticación y rol manager.  
**Estado:** aprobado e implementado; compilación sintáctica y respuesta HTTP de `/docs` verificadas. La verificación funcional con datos queda pendiente porque MySQL no está disponible en `localhost:3306`.

## 1. Estado actual y decisiones del diseño

- `Ticket` aporta `id`, `title`, `description`, `category`, `priority`, `status`, `created_at` y `updated_at`. Sus categorías, prioridades y estados son enums SQLAlchemy; sus valores persistidos son las cadenas definidas en los enums.
- `TicketHistory` registra cambios en `field_name`, `old_value`, `new_value` y `changed_at`. En particular, las transiciones a `resuelto` o `cerrado` quedan auditadas. No hay una columna `resolved_at`.
- El KPI de tiempo medio seguirá la fórmula literal de la especificación: para tickets actualmente `resuelto` o `cerrado`, `(updated_at - created_at)` en horas. `updated_at` puede reflejar un comentario o cambio posterior al cierre; por tanto, esta métrica es tiempo hasta última actualización, no necesariamente tiempo exacto hasta resolución. Se deja explícita esta limitación sin cambiar ahora el contrato aprobado.
- El modelo de ML clasificará la etiqueta histórica `priority` como riesgo alto (`alta` o `critica`) frente a riesgo no alto (`baja` o `media`). No se presentará como predictor de SLA: el esquema no almacena umbrales/SLA y la especificación no define una etiqueta histórica de incumplimiento.
- La regla de mínimo de 20 registros se aplicará además de las comprobaciones necesarias para que el split y el estimador sean entrenables: debe haber ambas clases y suficientes ejemplos en cada clase para el conjunto de entrenamiento. Si no se cumple, se devolverá el aviso de insuficiencia y la vista seguirá funcionando.

## 2. Archivos afectados

### Modificar

- `src/services/analytics_service.py`: extracción ORM, DataFrame, KPIs, agregaciones de gráficas y preparación/entrenamiento/evaluación del clasificador.
- `src/services/chart_service.py`: generación de los tres PNG en `src/static/charts/`, estilo de marca y manejo de datos vacíos.
- `src/routers/analytics.py`: ruta `GET /manager/analitica`, protegida por `require_manager`, composición de resultados y renderizado de `manager/analytics.html`.
- `src/main.py`: incluir el router de analítica.
- `src/templates/manager/analytics.html`: cuatro KPI, mensaje del estado del modelo y las tres imágenes; enlace de navegación desde el espacio manager si no está presente.
- `src/static/css/alimerka-m3.css`: presentación accesible de tarjetas, gráficas y estado de disponibilidad del modelo.

### Crear

- `tests/test_analytics_service.py`: dataframe, KPIs, intervalos temporales, dataset vacío y disponibilidad del modelo.
- `tests/test_chart_service.py`: generación de los tres gráficos, ramas vacías y cierre de figuras.
- `tests/test_analytics_routes.py`: autorización, status HTTP, contexto/template y archivos PNG servidos.

No se modificarán modelos ORM ni se añadirá dependencia de migración: el ciclo utiliza tablas y columnas actuales. Los gráficos son artefactos regenerables en `src/static/charts/`, no datos fuente.

## 3. Diseño técnico

### Extracción SQLAlchemy y cálculo de KPIs

Firmas previstas en `analytics_service.py`:

```python
def load_ticket_dataframe(db: Session) -> pd.DataFrame: ...
def calculate_kpis(df: pd.DataFrame) -> dict[str, int | float]: ...
def build_chart_data(df: pd.DataFrame, today: date) -> dict[str, pd.DataFrame]: ...
def train_priority_risk_model(df: pd.DataFrame) -> ModelTrainingResult: ...
```

- La consulta seleccionará solo `id`, `category`, `priority`, `status`, `created_at`, `updated_at`, `title` y `description` desde `Ticket`; el resultado se transformará en DataFrame con columnas estables incluso cuando no existan filas.
- No se consultarán usuarios, comentarios ni contenido interno. Sesión proporcionada por `get_db()` y consultas de solo lectura.
- Conversión de timestamps a `datetime64[ns]` de forma consistente con el `DateTime` naive UTC usado por los modelos. Las categorías/estados/prioridades Enum se normalizarán a sus `.value` antes de crear el DataFrame.
- `total_tickets`: número de filas. `tickets_activos`: estados `abierto` o `en_progreso`. `tasa_resolucion_pct`: `(resueltos + cerrados) / total * 100`, redondeada a una decimal, o `0.0` si total es cero. `tiempo_medio_resolucion_horas`: `np.mean` de las duraciones no negativas `updated_at - created_at` para estados `resuelto`/`cerrado`, redondeado a una decimal; `0.0` si no hay valores válidos.
- El servicio valida columnas, timestamps y duraciones. Fechas ausentes o duración negativa no deben propagar NaN/inf a las tarjetas; se excluyen de la media y se deja el contador de tickets del KPI intacto.
- Los datos de las gráficas serán agregados en Pandas: tickets por categoría; tickets creados por día en los 14 días naturales que terminan en la fecha de ejecución, rellenando días sin altas con cero; y conteos por estado en orden estable del enum.

### Clasificador de riesgo de prioridad

Resultado explícito, por ejemplo `ModelTrainingResult`, contendrá estado (`trained`/`insufficient_data`), mensaje, modelo opcional y métricas disponibles. La ruta solo consume su estado/mensaje; el entrenamiento no interrumpe el renderizado de KPIs.

- Etiqueta binaria: `priority in {alta, critica}`. Características disponibles al crear el ticket: `category` y texto `title + " " + description`.
- `ColumnTransformer`: `TfidfVectorizer(max_features=200)` sobre texto y `OneHotEncoder(handle_unknown="ignore")` sobre categoría; `LogisticRegression(random_state=42, max_iter=500)` como estimador, empaquetados en `Pipeline`.
- Se usará `train_test_split(test_size=0.2, random_state=42)` conforme a la especificación, con estratificación solo cuando las frecuencias de ambas clases hagan viable el split. Todo el preprocesamiento se ajusta dentro del Pipeline usando únicamente la partición de entrenamiento.
- No se incluyen `status`, `updated_at`, `TicketHistory`, comentarios, asignación ni ningún dato posterior a la apertura. Así se evita fuga de información del desenlace.
- Con menos de 20 registros etiquetados, una sola clase o tamaños de clase que impidan entrenar/validar de forma segura, no se ajusta el modelo. Se informa `Datos históricos insuficientes para entrenar modelo (<20 registros)` para el umbral de muestra, o un mensaje equivalente para la distribución inválida, y se conserva HTTP 200.
- El plan no persiste ni serializa el modelo, no introduce endpoint de reentrenamiento y no ofrece una predicción individual en el formulario de alta; el comportamiento es evaluación/entrenamiento bajo demanda en la página de analítica según el alcance actual. Cualquier predicción para tickets nuevos o caché persistente requerirá especificación adicional.
- Las métricas de evaluación se calculan en test y se mostrarán como diagnóstico solo si se aprueba su presentación. No se define un umbral de calidad de producción en la especificación, por lo que este plan no habilita el clasificador para decisiones automáticas.

### Gráficos Matplotlib y branding

Firmas previstas:

```python
def generate_analytics_charts(
    chart_data: dict[str, pd.DataFrame], output_dir: Path
) -> dict[str, str]: ...
def _save_chart(fig: Figure, output_path: Path) -> None: ...
```

- Nombres exactos: `tickets_por_categoria.png`, `evolucion_diaria.png`, `distribucion_estados.png`; la ruta se resuelve desde el archivo del servicio hasta `src/static/charts/`, nunca depende del directorio actual del proceso.
- `tickets_por_categoria.png`: barras usando `#FECF07`, borde `#D4A900` y etiquetas `#1A1C1E` tal como pide la especificación. Para respetar CA-04, se confirmará que `#D4A900` está incorporado como token oficial; actualmente no aparece en `BRAND_TOKENS.md`. Hasta esa confirmación, se usará `#FECF07` sin borde diferenciado (alternativa permitida por la regla visual: la especificación pide borde, pero CA-04 limita los colores a tokens).
- `evolucion_diaria.png`: línea `#003B71`, grosor 2.5; área `#D6E3FF`.
- `distribucion_estados.png`: barras por estado con colores en el orden categórico oficial de `BRAND_TOKENS.md`, usando cuatro colores distintos de la paleta.
- Aplicar fondo `#FFFFFF`, tipografía admitida por tokens, títulos 14 pt, ticks 9 pt, ejes legibles, sin bordes superior/derecho y cuadrícula tenue `#C4C6D0`. Exportación PNG a 300 DPI. Cada `Figure` se cerrará con `plt.close(fig)` dentro de `finally`, incluso si falla el guardado.
- Dataset vacío: producir los tres PNG con el mensaje “Sin datos suficientes para mostrar”, sin errores ni escalas engañosas. El directorio se crea si no existe.

### Router y vista

- `GET /manager/analitica` inyecta `Session` mediante `get_db()` y requiere `Depends(require_manager)`, siguiendo el patrón de `manager_space.py`.
- En cada solicitud, extrae datos, calcula KPIs, arma agregados, genera o sobrescribe los tres gráficos y entrena el modelo bajo demanda (sin entrenamiento dentro de otras peticiones HTTP).
- Responde `HTMLResponse` con `manager/analytics.html`; incluye `user`, KPIs, mensaje/estado de entrenamiento y URLs estáticas versionadas por `mtime` o un nombre de archivo estable regenerado. Los errores recuperables del modelo no alteran el status 200. Los fallos de DB se dejan al manejo normal de la aplicación, no se convierten en una página de datos vacíos.
- La plantilla muestra siempre cuatro tarjetas KPI y estados de carga/insuficiencia claros. Cada imagen tiene `alt` descriptivo y alternativa textual/resumen de los datos agregados; color no es el único canal informativo.

## 4. Mapeo de criterios de aceptación

- **CA-01:** la ruta manager calcula y representa los cuatro KPIs, genera tres PNG bajo `src/static/charts/` y muestra las imágenes.
- **CA-02:** DataFrame vacío produce KPIs `0`/`0.0`, tres gráficos de estado vacío y respuesta HTTP 200.
- **CA-03:** menos de 20 filas etiquetadas no intenta entrenar, muestra el aviso definido y mantiene la vista operativa.
- **CA-04:** los estilos de los gráficos usan únicamente colores registrados en `BRAND_TOKENS.md` y todas las figuras se cierran. El borde `#D4A900` se resolverá como se indica arriba para hacer compatibles la especificación visual y CA-04.

## 5. Checklist de tareas atómicas

- [x] Implementar extracción de columnas de tickets y construcción/normalización del DataFrame.
- [x] Calcular KPIs y agregados con las reglas de estado, fechas, valores vacíos y duraciones válidas.
- [x] Implementar comprobaciones de disponibilidad, split, Pipeline y clasificación sin fuga de datos.
- [x] Generar los tres PNG con tokens oficiales, manejo de dataset vacío y cierre garantizado de figuras.
- [x] Conectar ruta protegida, plantilla, navegación manager y recursos estáticos.
- [ ] Añadir pruebas de servicio, gráficos y ruta que cubran CA-01 a CA-04, estados límite y acceso por rol.
- [ ] Verificar criterios de aceptación y revisar visualmente los PNG antes de cerrar el ciclo.

## 6. Dependencias, supuestos y límites

- Se presupone que las columnas y enums actuales de `Ticket` y las dependencias Pandas, NumPy, Scikit-learn y Matplotlib están instaladas en el entorno del proyecto.
- La especificación no determina una etiqueta de SLA ni define un endpoint para entrenar el modelo; por eso el clasificador se limita a la etiqueta proxy de prioridad y no toma decisiones automáticas.
- Para cumplir CA-04 se omitió el borde `#D4A900` del gráfico por categoría, ya que no está registrado en `BRAND_TOKENS.md`; se mantiene el amarillo oficial `#FECF07`.
- La media basada en `updated_at` sigue el contrato escrito aunque puede no medir la resolución exacta. Cambiar a la marca de transición de `TicketHistory` sería una modificación de especificación y queda pendiente de decisión futura.

**Fin del plan. No se iniciará la implementación hasta recibir aprobación.**
