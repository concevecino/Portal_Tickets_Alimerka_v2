# Plan técnico de implementación: historial de tickets y pronóstico con scikit-learn

## 1. Archivos
- **Creados**:
  - `scripts/seed_historical_tickets.py`: genera cinco años de tickets con estacionalidad y los inserta en la base de datos. Solo usa la librería estándar para generar y SQLAlchemy solo al insertar.
  - `src/services/forecast_service.py`: serie diaria, variables de calendario, entrenamiento, previsión y validación.
  - `tests/test_forecast.py`: pruebas sin base de datos.
  - `docs/sdd/SPEC.md` y `docs/sdd/PLAN.md`: esta documentación.
- **Modificados**:
  - `README.md`: instalación para el cliente, accesos directos, uso y resolución de problemas.
  - `src/routers/analytics.py`, `src/routers/user_space.py`, `src/services/chart_service.py`: integración de la previsión y restricción del espacio de usuario.
  - `scripts/setup_local.py`: genera `.env` la primera vez.
  - `Iniciar Portal.bat`: lanzador único con parámetro `manager` o `usuario`.
- **Eliminados**: `scripts/seed_analytics_tickets.py` (120 tickets de demostración, sustituido por el historial) y el dataset JSON de 2.000 tickets y el LSTM con TensorFlow del plan anterior.
- **No cambia**: `requirements.txt`, porque scikit-learn, pandas y NumPy ya estaban incluidos.

## 2. Diseño

### Firmas principales
```python
def generate_rows(today: date, manager_id: int | None = None, user_id: int | None = None, seed: int = SEED) -> list[dict]: ...
def seed_historical_tickets() -> int: ...
def daily_counts(tickets: pd.DataFrame) -> pd.Series: ...
def forecast_demand(series: pd.Series, horizon_days: int = 30) -> ForecastResult: ...
```

### Decisiones
- **Generador en dos capas**: `generate_rows` es pura y sin base de datos, para poder probarla. `seed_historical_tickets` solo se encarga de insertar en lotes de 2.000 filas.
- **Previsión sin recursión**: cada día se predice solo con su calendario y la tendencia. La versión recursiva con retardos se descartó porque su MAE fue peor (3,09 frente a 2,46 en la prueba de noviembre-diciembre de 2025) y su nivel se hundía.
- **Pérdida de Poisson**: adecuada para conteos no negativos.
- **Corrección de nivel descartada**: una corrección calculada con datos ya ajustados valía 1,00 en todas las pruebas, así que no aportaba nada.

## 3. Ampliación (bandeja paginada y analítica en tres pantallas)
- Nuevos: `src/services/pagination.py`, `src/services/dashboard_service.py`, `tests/test_pagination.py`, `tests/test_analytics_services.py`, plantillas `analytics_today.html`, `analytics_tickets.html`, `analytics_forecast.html` y parciales de navegación y cabecera.
- Modificados: `manager_service.py` (paginación y orden), `routers/manager_space.py`, `routers/analytics.py`, `forecast_service.py` (horario y trimestral), `scripts/seed_historical_tickets.py` (horas realistas, estados), `dashboard.html`, hoja de estilos.

## 4. Tareas
- [x] **Tarea 1**: Generador de historial de cinco años con estacionalidad.
- [x] **Tarea 2**: Serie diaria y variables de calendario.
- [x] **Tarea 3**: Modelo de scikit-learn y previsión sin fuga temporal.
- [x] **Tarea 4**: Validación con baseline y pruebas (`tests/test_forecast.py`).
- [x] **Tarea 5**: Actualizar SPEC.md, PLAN.md y README.
- [x] **Tarea 6**: Vista en `/manager/analitica` con selector de horizonte, gráfica real frente a predicho y tabla día a día.
- [x] **Tarea 7**: Espacio de usuario reducido al generador de tickets y lanzador por rol con perfiles de Chrome separados.
- [x] **Tarea 8**: Configuración local automática (`scripts/setup_local.py`) y SQLite por defecto.
- [x] **Tarea 9**: Bandeja paginada de 20 tickets con orden por defecto por fecha (`src/services/pagination.py`, `manager_service.py`).
- [x] **Tarea 10**: Panel «Hoy», análisis de tickets con resumen trimestral filtrable y previsión por trimestre y hora (`dashboard_service.py`, `forecast_service.py`, `routers/analytics.py`).
- [x] **Tarea 11**: Pruebas de paginación, indicadores, resumen trimestral y previsión horaria.
- [x] **Tarea 12**: Regresión lineal por trimestre (`regression_service.py`), gráfico SVG interactivo de contraste (`svg_chart.py`) y gráficos estáticos por trimestre.
- [x] **Tarea 13**: Corrección de filtros de la bandeja: los filtros llegan como texto y las opciones «Todos» se normalizan a vacío (`manager_filters.py`), evitando el 422 de FastAPI.
- [x] **Tarea 14**: Rediseño ejecutivo con tokens de marca Alimerka (`alimerka-m3.css`, cabecera, KPI, tablas, chips, control segmentado de analítica, selector de trimestre con botones).
- [x] **Tarea 15**: Panel de hoy con regresión lineal frente a predicción por horas (`hourly_comparison.py`, `predict_hours_for_day`, `svg_chart.py` con etiquetas y leyenda propias).
- [x] **Tarea 16**: Contraste por trimestre indexado por año y trimestre, con el trimestre en curso por defecto y su cierre previsto.
- [x] **Tarea 17**: Análisis semanal y gráficas por servicio en el panel de hoy (`weekly_service.py`, `bar_chart_svg` en `svg_chart.py`).
- [ ] **Tarea 18**: Ejecutar el lanzador y las pruebas completas (`unittest discover`) en un equipo Windows con Python 3.11+ e Internet. No se ha podido en el entorno de desarrollo.
