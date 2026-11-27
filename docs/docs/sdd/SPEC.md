# Especificación técnica: historial de tickets y pronóstico de demanda

## 1. Objetivo y alcance
- **Problema a resolver**: estimar el número de tickets por día en los próximos días, con patrones de temporada (verano, Black Friday, Navidad, rebajas), para que el manager pueda anticipar la carga de trabajo.
- **Dentro del alcance**:
  - Historial sintético de cinco años de tickets en la base de datos, generado por `scripts/seed_historical_tickets.py`.
  - Servicio de pronóstico `src/services/forecast_service.py` con scikit-learn: `HistGradientBoostingRegressor` con pérdida de Poisson.
  - Validación fuera de muestra con los últimos 90 días y comparación con un baseline ingenuo.
  - Vista en `/manager/analitica` con selector de horizonte (7, 14, 30, 60 o 90 días), tabla día a día y gráfica real frente a predicho.
  - Pruebas en `tests/test_forecast.py` y `tests/test_setup_local.py` que no requieren base de datos.
- **Fuera del alcance** (de momento):
  - Predicción de la fecha de resolución de un ticket individual.
  - Uso automático del pronóstico para asignar prioridades o tomar decisiones operativas.

## 2. Datos

### Historial sintético
- **Fuente**: tabla `tickets` de la base de datos, con los mismos campos que los tickets reales.
- **Periodo**: desde el 1 de enero de cinco años antes hasta hoy, unos 19.000 tickets.
- **Identificación**: el código de cada ticket empieza por `HST-`. El generador no inserta nada si ya existen tickets con ese prefijo.
- **Reproducibilidad**: semilla fija; la misma fecha de referencia produce el mismo historial.
- **Limitación**: son datos sintéticos. Un modelo entrenado con ellos aprende los patrones programados, no los reales de la empresa.

### Serie diaria
- Número de tickets creados por día (`created_at`), con los días sin tickets como cero.
- El calendario de la serie es continuo: no hay huecos.

### Calendario comercial
- **Black Friday**: viernes siguiente al cuarto jueves de noviembre. Ventana de ±10 días como variable.
- **Navidad**: desplazamiento en días respecto al 25 de diciembre, limitado a ±30.
- **Rebajas**: invierno (7 de enero a 10 de febrero) y verano (julio y agosto).
- **Verano**: julio, agosto y septiembre.
- **Festivos fijos**: 1 de enero, 6 de enero y 25 de diciembre.

## 3. Modelo
- **Tipo**: regresión de conteos diarios.
- **Algoritmo**: `HistGradientBoostingRegressor` de scikit-learn, con `loss="poisson"`, `max_iter=300`, `learning_rate=0.05`, `max_leaf_nodes=31` y `random_state` fijo.
- **Variables**: día de la semana, mes, día del mes, semana del año, fin de semana, festivo, desplazamiento respecto a Black Friday, desplazamiento respecto a Navidad, rebajas, verano y tendencia temporal en años.
- **Sin retardos**: el modelo no usa valores de días anteriores. Al prever varios días seguidos, los retardos alimentados con predicciones acumulan error y el nivel de la previsión se hunde. Las pruebas comparativas confirmaron ese problema.
- **Limitación**: los árboles no extrapolan la tendencia más allá del periodo de entrenamiento. En épocas de crecimiento la previsión puede quedar algo por debajo del nivel real.

## 4. Validación
- **Partición temporal**: los últimos 90 días son la prueba. No se barajan los datos.
- **Métricas**: MAE y RMSE sobre la prueba, junto con las mismas métricas del baseline ingenuo (mismo día de la semana anterior).
- **Comparación de fechas de corte**: en cuatro cortes distintos, el modelo mejora al baseline en todos.
- **Naturaleza de las métricas**: son diagnósticos del modelo con datos sintéticos, no garantía de precisión en producción.

## 5. Contratos del servicio
- `forecast_demand(series, horizon_days=30) -> ForecastResult`
- Estados posibles: `ok` e `insufficient_data`. Con menos de 455 días de historial (365 de entrenamiento y 90 de prueba) no se entrena y no se lanza excepción.
- El resultado incluye la previsión diaria, la tabla de validación y las métricas.
- Las predicciones se recortan a cero.

## 6. Criterios de aceptación
- **CA-01**: el generador crea el historial de cinco años con códigos únicos y no duplica datos si se ejecuta dos veces.
- **CA-02**: la serie diaria no tiene huecos y cuenta correctamente los días sin tickets.
- **CA-03**: el servicio devuelve `ok` con un historial suficiente, con métricas y una previsión del número de días pedido.
- **CA-04**: con historial insuficiente, el servicio devuelve `insufficient_data` sin lanzar excepción.
- **CA-05**: los valores de prueba no influyen en sus propias predicciones (ausencia de fuga temporal).
- **CA-06**: el modelo supera al baseline ingenuo en MAE y RMSE sobre el periodo de prueba.
- **CA-07**: las fechas de Black Friday se calculan correctamente y el modelo prevé un volumen mayor en esa semana que en una semana normal.
- **CA-08**: el README documenta cómo generar el historial y ejecutar las pruebas.
- **CA-09**: `/manager/analitica` muestra la previsión con el horizonte elegido; un horizonte no válido vuelve al valor por defecto sin error.
- **CA-10**: el espacio de usuario solo ofrece el generador de tickets; `/usuario` redirige al formulario y, tras crear un ticket, el formulario muestra el código creado.
- **CA-11**: el primer arranque crea `.env` con claves y contraseñas generadas y no sobrescribe un `.env` existente.

## 7. Ampliación: bandeja paginada, analítica en tres pantallas y previsión por trimestre y hora

### Bandeja
- Muestra 20 tickets por página, ordenados por fecha de creación descendente por defecto. El orden por prioridad sigue disponible.
- Los filtros se conservan al cambiar de página.
- CA-12: la primera visita muestra los 20 tickets más recientes.
- CA-13: una página fuera de rango o no numérica vuelve a la primera sin error.

### Analítica (tres pantallas)
1. **Hoy** (`/manager/analitica`): tickets hasta la hora actual frente a la media de las últimas 8 semanas para el mismo día de la semana y hora; media diaria de 30 días; activos; tiempo medio de resolución; desglose por categoría (servicio).
   - CA-14: las medias se calculan con la hora UTC de la base de datos; la pantalla muestra la hora local del equipo.
2. **Tickets** (`/manager/analitica/tickets`): KPIs, gráficas por categoría, altas diarias y estado, y resumen por trimestre con filtros de año, categoría, prioridad y estado.
   - CA-15: el resumen de cada trimestre suma los mismos tickets que el total anual con los mismos filtros.
3. **Previsión** (`/manager/analitica/prevision`): previsión diaria a 365 días agregada por trimestre, comparada con el real de los mismos días del año anterior; gráfica diaria; matriz día de la semana × hora de los próximos 28 días.
   - CA-16: los trimestres incompletos se marcan como parciales y su variación se calcula solo sobre los días disponibles.
   - CA-17: el modelo horario supera en MAE al método de referencia (misma hora de la semana anterior) en la validación de 14 días.

### Datos
- El historial incorpora horas de atención realistas (picos a media mañana, sábados solo hasta las 14:00) y solo deja en estado activo los tickets de los últimos 30 días.
- Requiere regenerar `portal.db` si existía un historial anterior.

### Limitaciones
- El modelo no usa retardos de la serie; la tendencia a 12 meses es orientativa.
- Las previsiones se guardan en memoria y se recalculan al cambiar los tickets.

## 8. Regresión lineal por trimestre

- **Regresión (pantalla Tickets)**: para cada trimestre, recta de mínimos cuadrados sobre los tickets diarios de todos los años, con el tiempo en años decimales. Muestra pendiente anual, ordenada, R², media diaria y una lectura de tendencia («Al alza», «A la baja» o «Estable», según la pendiente relativa a la media, con umbral del 3 %). Cada trimestre tiene su propio gráfico estático, independiente de los demás.
- **Contraste interactivo (pantalla Previsión)**: para el trimestre elegido en el selector, se compara la recta de regresión con la predicción del modelo y con el real de los mismos días del año anterior. Es el único gráfico que cambia al elegir trimestre; se dibuja como SVG generado en servidor y un script mínimo muestra el panel seleccionado. Sin script, se muestran los cuatro paneles.
- CA-18: con menos de 30 días en un trimestre, la regresión se marca como insuficiente sin error.
- CA-19: la recta de cada trimestre solo usa los días de ese trimestre.
- CA-20: el contraste usa las mismas fechas que la previsión a 12 meses.

Limitación: la recta por trimestre no recoge la estacionalidad semanal ni los picos de campaña, por lo que la diferencia día a día con la predicción es esperable; la comparación válida es la de niveles medios. El R² es bajo porque el volumen diario varía sobre todo por calendario.

## 9. Filtros de la bandeja y diseño corporativo

- CA-21: los filtros de estado, prioridad, categoría, asignación, búsqueda y orden funcionan combinados; la opción «Todos» equivale a no filtrar y no provoca errores.
- CA-22: todas las pantallas usan la paleta y tipografía de `BRAND_TOKENS.md`: azul institucional `#003B71` para la navegación y los títulos, amarillo `#FECF07` como acento y botón principal, y superficies blancas sobre `#F4F5F7`.
- CA-23: los indicadores se presentan en tarjetas con borde de color y cifra destacada; las tablas tienen cabecera sobria y fila de total diferenciada.
- CA-24: el selector de trimestre en la previsión es un grupo de botones con estado accesible (`aria-pressed`).

## 10. Panel de hoy: regresión lineal frente a predicción por horas

- Para hoy, cada hora de atención (08:00 a 19:00) tiene tres valores: el real recibido hasta la hora actual, la recta de regresión lineal y la predicción del modelo horario.
- La regresión por hora se ajusta a los tickets de esa hora en las últimas 12 semanas del mismo día de la semana, y se extrapola a hoy. Necesita al menos 4 semanas con datos.
- La predicción usa el modelo horario entrenado solo con horas anteriores a hoy.
- CA-25: el gráfico y la tabla muestran el real solo para las horas transcurridas.
- CA-26: la tabla incluye la diferencia entre regresión y predicción y la pendiente semanal de cada hora.
- Limitación: con 12 semanas, cada recta por hora es sensible a días atípicos; por eso se muestra junto a la predicción y no sustituye al modelo.

## 11. Contraste por trimestre con el trimestre en curso por defecto

- Los paneles se identifican por año y trimestre (`2026Q4` y `2027Q4` son paneles distintos).
- Por defecto se muestra el trimestre en curso. Su gráfico tiene el real acumulado del año hasta hoy y la predicción de los días que faltan, con la regresión lineal y el real del mismo periodo del año anterior.
- Resumen del trimestre en curso: real acumulado, previsto para lo que queda, cierre previsto (real acumulado más previsto restante) y variación frente al mismo trimestre del año anterior.
- CA-27: el real nunca aparece en días futuros y la predicción nunca cubre días ya vividos.
- CA-28: el cierre previsto es igual al real acumulado más la predicción de los días restantes.

## 12. Panel de hoy: análisis semanal y servicios con gráficas

- **Análisis semanal**: semana desde el lunes en curso, con tickets acumulados frente a lo esperado a esta altura (media de las últimas 8 semanas para los mismos días), variación, media diaria, gráfica por día de la semana y tabla de las 8 semanas completas con su variación.
- **Servicios**: gráfica de barras de hoy hasta ahora frente a la media a esta hora por servicio; gráfica de líneas con la evolución semanal de cada servicio en las últimas 8 semanas completas; tabla de la última semana completa frente a su media.
- CA-29: la variación semanal compara el mismo número de días transcurridos, no la semana completa.
- CA-30: la semana en curso no se dibuja en la gráfica de evolución semanal por servicio, porque estaría incompleta.
