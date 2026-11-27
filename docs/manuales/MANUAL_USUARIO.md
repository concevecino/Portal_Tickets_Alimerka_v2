# Manual de usuario · Portal de Tickets Alimerka

Versión 2.1.0 · Simulación con datos ficticios: no contiene información real de tiendas ni personas.

**Contenido:** 1. Acceso · 2. Pantallas · 3. Usuario de tienda · 4. Manager (Bandeja, Resumen, Hoy,
Predicciones, descargas, Colab, asistente) · 5. Preguntas frecuentes

---

## 1. Acceso

Haz doble clic en el icono **Portal de Tickets Alimerka** del escritorio (lo crea la instalación;
ver *Manual de instalación*). El navegador se abre en la pantalla de acceso:

| Rol | Email | Contraseña | Qué puede hacer |
|---|---|---|---|
| **Manager** | `manager@alimerka.es` | `manager123` | Bandeja de todos los tickets, analítica (Resumen, Hoy y Predicciones) y asistente de decisiones |
| **Usuario** | `usuario@alimerka.es` | `usuario123` | Crear tickets y consultar los suyos |

En la barra superior aparecen tu nombre y, en una etiqueta amarilla, **tu tienda**
(Oviedo Centro para el manager de demostración, Gijón Calzada para el usuario).
Para salir, pulsa **Cerrar sesión**.

---

## 2. Pantallas

```
Usuario de tienda                Manager
├── Mis tickets                  ├── Bandeja
└── Nuevo ticket                 └── Analítica
                                     ├── Resumen       gráficas de todo el histórico
                                     ├── Hoy           el día en curso hasta ahora
                                     └── Predicciones  previsión por campaña + Colab
                                 Asistente de decisiones (botón flotante en todas las pantallas)
```

El menú principal está arriba a la derecha (la opción activa aparece en amarillo). Dentro de
Analítica, las pestañas **Resumen · Hoy · Predicciones** cambian de pantalla.

---

## 3. Usuario de tienda

### Mis tickets
Lista de los tickets que has creado, del más reciente al más antiguo, con código, servicio,
prioridad, estado y fecha.

### Nuevo ticket
1. Pulsa **+ Nuevo ticket**.
2. Escribe un **título** breve y, si quieres, una **descripción**.
3. Elige el **servicio** (TI, Logística, Caja, RRHH, Mantenimiento) y la **prioridad** (baja, media, alta, crítica).
4. Pulsa **Crear ticket**. Recibe un código correlativo del año, por ejemplo `T2026-0153`.

---

## 4. Manager

### 4.1 Bandeja
- **Indicadores**: total de tickets, abiertos, en progreso y resueltos/cerrados (sobre toda la base de datos).
- **Tabla**: los 300 tickets más recientes, con prioridad y estado en etiquetas de color.
- **Cambiar estado**: elige el nuevo estado en la columna *Acción* y pulsa **✓**.
- **Ver analítica** y **+ Nuevo ticket** están arriba a la derecha.

### 4.2 Analítica → Resumen
Gráficas de todo el histórico:

- Tickets por servicio, estado actual y distribución por prioridad.
- Evolución diaria de las últimas 8 semanas.
- **Mapa de calor por día y hora**: media de tickets en cada franja (lunes a domingo, 8 h a 21 h)
  de las últimas 12 semanas. Cuanto más intenso el color, más carga.

### 4.3 Analítica → Hoy
Resumen del día en curso **hasta este momento** (la hora aparece en el subtítulo; pulsa
**Actualizar** para refrescarlo):

- **Indicadores**: tickets de hoy, abiertos, en progreso, resueltos/cerrados, críticos y altos, y
  los entrados en la última hora. El total se compara con lo **habitual a esta hora**: la media de
  ese mismo día de la semana en las 4 semanas anteriores, hasta la misma hora (rojo si va más de un
  10 % por encima, verde si va más de un 10 % por debajo).
- **Tickets por servicio**: hoy frente a lo habitual a esta hora, con los cinco servicios.
- **Estado actual** de los tickets creados hoy.
- **Distribución por prioridad**: las cuatro, también las que van a cero.
- **Tabla por servicio** con hoy, lo habitual y la variación.

A primera hora hay pocos tickets y las variaciones en porcentaje cambian mucho (pasar de 1 a 3 es
+200 %): tómalas como orientación hasta media mañana.

### 4.4 Analítica → Predicciones
Prevé cuántos tickets entrarán cada día en una campaña.

**Configuración**

| Opción | Valores |
|---|---|
| **Representación** | Líneas (predicción, real y año anterior) · Barras por día · Curva acumulada · Mapa de calor por semana y día · Solo tabla |
| **Modelo de entrenamiento** | Gradient boosting · Random forest · Regresión lineal · **Ensemble** (media de los tres anteriores) · Ingenuo estacional (referencia) |
| **Campaña** | Black Friday · Navidad · Rebajas de invierno · Rebajas de verano · Próximos 30 días |

Pulsa **Generar predicción**. El modelo se entrena con el historial hasta ayer: tarda 1–4 s
(unos 10 s el ensemble, que entrena tres modelos).

**¿Qué modelo elegir?**

| Modelo | Cuándo usarlo |
|---|---|
| **Ensemble** | Opción recomendada para planificar: promedia tres modelos y sus errores se compensan en parte |
| Regresión lineal | Rápido y fácil de explicar; con estos datos suele tener el menor error |
| Gradient boosting / Random forest | Captan combinaciones de efectos (por ejemplo, lunes en plena campaña) |
| Ingenuo estacional | Solo como referencia: un modelo es útil si lo mejora |

La tabla *Comparar todos los modelos* del notebook o del ejecutable, o la pregunta «¿Qué modelo de
predicción uso?» del asistente, los enfrentan con los mismos datos.

**Resultados**

1. **Indicadores**: real acumulado (días ya vividos de la campaña), previsto restante, **cierre previsto**
   y comparación con la misma campaña del año anterior.
2. **Gráfica** según la representación elegida. En el mapa de calor, cada casilla es un día: las de
   **borde amarillo** son predicción y las demás son datos reales.
3. **Calidad del modelo**: error medio (MAE y RMSE) en los últimos 90 días, comparado con el baseline
   ingenuo. El recuadro es verde si el modelo lo mejora y naranja si no.
4. **Matriz de confusión**: clasifica cada día de esos 90 en un nivel de demanda (Baja, Normal, Alta,
   Pico, según los percentiles del historial) y compara el nivel real (filas) con el previsto
   (columnas). La **diagonal** (borde amarillo) son los aciertos. Se muestran el acierto del modelo,
   el del baseline y el acierto con margen de ±1 nivel.
5. **Día a día**: tabla con real, predicción y año anterior. Las filas sombreadas son días futuros.

> Las métricas son diagnósticos con datos sintéticos, no una garantía de precisión real.

### 4.5 Descargar gráficas
Debajo de cada gráfica (Resumen, Hoy y Predicciones) hay botones **SVG** y **PNG**:

- **SVG**: vectorial, ideal para documentos e impresión (se amplía sin perder calidad).
- **PNG**: imagen a doble resolución con fondo blanco, para correo o presentaciones.

### 4.6 Notebook de Colab y su ejecutable
En Predicciones, debajo del formulario:

- **Descargar notebook para Colab**: notebook con el mismo motor y la configuración que tienes elegida.
- **Descargar ejecutable (.py)**: la misma predicción como programa, sin Colab.
- **Descargar serie (CSV)**: tickets por día del portal, hasta ayer.

**En Colab:** entra en <https://colab.research.google.com>, **Archivo → Subir notebook**, y
**Entorno de ejecución → Ejecutar todo**. En el formulario de la primera celda puedes cambiar la
configuración; con `FUENTE = "csv"` Colab te pide el archivo CSV descargado. El notebook muestra los
mismos indicadores, gráficas, matriz de confusión y una comparación de todos los modelos.

**Sin Colab:** en la carpeta del portal, doble clic en `ejecutar_prediccion.bat` (Windows) o
`ejecutar_prediccion.command` (macOS). Va indicando sus pasos, usa los datos del portal y abre un
informe HTML con los indicadores, las gráficas, la matriz de confusión, la comparativa de modelos y el
día a día. Las gráficas (SVG y PNG) y las tablas (CSV) quedan en `resultados_prediccion/`. Opciones
de campaña, modelo y representación: *Manual de instalación*, apartado 7.

### 4.7 Asistente de decisiones (chatbot)
En todas las pantallas del manager hay un botón amarillo abajo a la derecha: **Asistente de
decisiones**. Ábrelo, pulsa una pregunta sugerida o escribe la tuya. La conversación se mantiene
al cambiar de pantalla; **Nueva conversación** la borra y **Cerrar** (o la tecla Esc) lo oculta.

| Puedes preguntar… | Ejemplo | Qué responde |
|---|---|---|
| Carga prevista | «¿Cuánta carga habrá en Navidad?» | Total previsto, comparación con el año anterior y con un día normal, días pico |
| Personal necesario | «¿Cuántas personas necesito en Black Friday si cada persona atiende 15?» | Personas por día y en qué días reforzar |
| Prioridades | «¿Qué tickets atiendo primero?» | Críticos y altos pendientes, fuera de plazo y orden recomendado |
| Backlog | «¿Cómo va el backlog?» | Pendientes, entradas frente a resueltos de la semana, antigüedad |
| Servicios | «¿Qué servicio debo reforzar?» | Volumen, crecimiento y pendientes por servicio |
| Horas y turnos | «¿A qué horas hay más demanda?» | Franjas pico, reparto mañana/tarde y día más tranquilo |
| Campañas | «¿Qué campaña será más exigente?» | Carga de cada campaña frente a un día normal |
| Modelos | «¿Qué modelo de predicción uso?» | Error y acierto de cada modelo en la validación |

Cada respuesta termina con una **Recomendación** destacada en amarillo, indica la **fuente** de las
cifras y, cuando procede, un enlace a la pantalla donde ver el detalle.

- Funciona **sin Internet ni servicios externos**: interpreta la pregunta con reglas y responde con
  los datos y modelos del propio portal. Por eso entiende estos tipos de pregunta, no conversación libre.
- Si no reconoce la pregunta, muestra lo que sabe responder.
- Si no nombras una campaña, usa los próximos 30 días.
- Para el personal, la capacidad por defecto es de 12 tickets por persona y día; indícala en la
  pregunta («si cada persona atiende 15») o cámbiala con `ASISTENTE_CAPACIDAD` en `.env`.
- Las preguntas sobre campañas tardan 1–2 s; la de modelos, unos 15 s la primera vez (valida todos).
- Solo lo ven los managers.

---

## 5. Preguntas frecuentes

**He creado tickets y han desaparecido.** En esta demostración los datos se regeneran en cada arranque.
Se puede desactivar con `SYNTHETIC_DATA=0` (ver *Manual de instalación*).

**La bandeja no muestra todos los tickets.** Muestra los 300 más recientes; los indicadores cuentan todos.

**La hora de la pantalla Hoy no coincide con mi reloj.** El portal trabaja con la hora UTC del
servidor, la misma con la que se registran los tickets. En España va una hora por detrás en invierno
y dos en verano.

**La predicción dice “Historial insuficiente”.** Se necesitan al menos 455 días de datos
(365 de entrenamiento y 90 de validación).

**¿Por qué existe el modelo “ingenuo”?** Es la referencia: un modelo solo es útil si lo mejora.

**El asistente no entiende mi pregunta.** Reformúlala con alguna de las palabras de la tabla del
apartado 4.7 (carga, personal, primero, backlog, servicio, horas, campaña, modelo) o pulsa una
pregunta sugerida.

**¿Necesito Internet?** Solo para la primera instalación. El portal, las predicciones y el asistente
funcionan sin conexión; Colab, lógicamente, sí la necesita.
