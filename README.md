# Portal de Tickets Alimerka

Demo técnica de gestión de incidencias con analítica, predicción de demanda por campaña y un
asistente de decisiones.
Stack: **FastAPI · SQLite/MySQL · SQLAlchemy · Jinja2 · pandas · scikit-learn · Matplotlib**

> Datos ficticios. No contiene información real de ninguna tienda ni persona.

Versión actual: **2.1.0** (archivo `VERSION`) ·
Manuales: [instalación](docs/manuales/MANUAL_INSTALACION.md) · [usuario](docs/manuales/MANUAL_USUARIO.md)

---

## Arranque rápido (Windows y macOS)

Único requisito: **Python 3.10+**. Doble clic en:

- **Windows:** `iniciar.bat`
- **macOS:** `iniciar.command`

El lanzador portable `portal.py` (solo biblioteca estándar) indica cada paso:

1. comprueba Python · 2. crea `.venv` · 3. instala las dependencias mínimas · 4. crea `.env` con una
clave aleatoria · 5. prepara la base de datos y los usuarios demo · 6. **crea el acceso directo en el
escritorio** · 7. arranca el servidor (genera los datos sintéticos) · 8. abre el navegador.

Opciones: `--puerto`, `--sin-navegador`, `--solo-instalar`, `--reinstalar`, `--sin-acceso-directo`,
`--prediccion`. La primera instalación tarda 3–6 min y ocupa unos 450 MB; después arranca en segundos.

### Accesos demo

| Rol     | Email                  | Contraseña   | Tienda        |
|---------|------------------------|--------------|---------------|
| Manager | manager@alimerka.es    | manager123   | Oviedo Centro |
| Usuario | usuario@alimerka.es    | usuario123   | Gijón Calzada |

---

## Funcionalidades

| Pantalla | Quién | Qué hace |
|---|---|---|
| Mis tickets / Nuevo ticket | Usuario | Alta y consulta de sus incidencias |
| Bandeja | Manager | Indicadores y los 300 tickets más recientes, con cambio de estado |
| Analítica → **Resumen** | Manager | Servicio, estado, prioridad, evolución diaria y mapa de calor día × hora |
| Analítica → **Hoy** | Manager | El día en curso hasta ahora (servicio, estado, prioridad) frente al mismo día de la semana a la misma hora |
| Analítica → **Predicciones** | Manager | Previsión diaria por campaña, validación, matriz de confusión, descargas para Colab |
| **Asistente de decisiones** | Manager | Chatbot flotante con recomendaciones sobre carga, personal, prioridades, backlog, servicios, turnos, campañas y modelos |

Todas las gráficas se pueden descargar en **SVG** y **PNG**. La identidad visual (logo amarillo,
`alimerka-m3.css`) es la de la aplicación anterior; la etiqueta amarilla de la barra superior muestra
la tienda del usuario.

---

## Predicciones

`src/services/forecast.py` entrena con la serie diaria de tickets hasta ayer y prevé una campaña
(`src/services/campaigns.py`: Black Friday, Navidad, rebajas de invierno y de verano, próximos 30 días).

- **Modelos:** gradient boosting (Poisson), random forest, regresión lineal, **ensemble** (media de los
  tres) e ingenuo estacional como referencia. Variables de calendario sin retardos; los modelos de
  árboles aprenden el efecto de calendario sobre una tendencia lineal para poder extrapolar el crecimiento.
- **Validación:** últimos 90 días fuera de muestra frente al baseline ingenuo (MAE, RMSE) y **matriz de
  confusión** por nivel de demanda (Baja < P25, Normal, Alta > P75, Pico > P90).
- **Representaciones:** líneas, barras, curva acumulada, **mapa de calor** semana × día y tabla.

### Notebook de Colab y ejecutable

`src/services/notebook.py` genera, copiando literalmente el código de `campaigns.py` y `forecast.py`:

- [`notebooks/prediccion_campanas.ipynb`](notebooks/prediccion_campanas.ipynb): notebook para Colab,
  con formulario de configuración y fuente `csv` o `sintetico`.
- [`notebooks/prediccion_campanas.py`](notebooks/prediccion_campanas.py): **ejecutable** sin Colab
  (6 pasos en consola; guarda informe HTML, gráficas SVG/PNG y CSV en `resultados_prediccion/`).
  Doble clic en `ejecutar_prediccion.bat` / `ejecutar_prediccion.command`, o
  `python portal.py --prediccion --campana navidad --modelo ensemble`.

Ambos dan las mismas cifras que la pantalla Predicciones. Desde el portal se descargan con la
configuración elegida. Si cambias el motor: `python -m scripts.build_notebook`.

---

## Asistente de decisiones

`src/services/asistente.py` + `src/static/js/asistente.js`, API `GET /manager/asistente/api?pregunta=`
(sin pregunta devuelve las sugerencias). Interpreta la pregunta con reglas y responde solo con datos y
modelos del portal, **sin servicios externos**. Cada respuesta trae recomendación, fuente y enlace al
detalle. Usa regresión lineal para responder en 1–2 s y cachea los cálculos hasta que cambian los
tickets. Capacidad por persona para el cálculo de personal: `ASISTENTE_CAPACIDAD` (12 por defecto).

---

## Datos sintéticos

En cada arranque, `scripts/seed_tickets.py` **borra los tickets** y genera un histórico ficticio de los
últimos dos años (~18.000 tickets): estacionalidad semanal y horaria, Black Friday, Navidad, rebajas,
festivos, tendencia creciente y backlog reciente. Los tickets creados a mano se pierden al reiniciar.

| Variable            | Por defecto | Efecto                                   |
|---------------------|-------------|------------------------------------------|
| `SYNTHETIC_DATA`    | `1`         | `0` desactiva la generación              |
| `SYNTHETIC_DAYS`    | `730`       | días hacia atrás                         |
| `SYNTHETIC_PER_DAY` | `25`        | media de tickets por día laborable       |
| `SYNTHETIC_SEED`    | —           | semilla fija para datos reproducibles    |

Generación manual: `python -m scripts.seed_tickets`

---

## Distribución

```
python empaquetar.py
```

Indica sus 6 pasos y deja en **`descarga/`** lo que se entrega: `PortalTicketsAlimerka-<versión>.zip`
(solo lo necesario: sin `.venv`, base de datos ni `.env`), su huella `.sha256`, los dos manuales y
`LEEME.txt`. La versión se toma de `VERSION`.

---

## Arranque manual (desarrollo)

```bash
python -m venv .venv
.venv\Scripts\activate            # Windows   ·   source .venv/bin/activate en macOS/Linux
pip install -r requirements.txt
cp .env.example .env              # opcional: edita SECRET_KEY
python -m scripts.seed_users
uvicorn main:app --reload
```

Abre **http://localhost:8000**. En Windows, la recarga automática (`--reload`) no siempre reinicia el
proceso: si no ves un cambio de código, detén y vuelve a arrancar el servidor.

---

## Estructura

```
├── portal.py                    ← lanzador portable (instalación + arranque, pasos visibles)
├── iniciar.bat / .command       ← doble clic Windows / macOS
├── ejecutar_prediccion.bat / .command  ← ejecutable del notebook
├── empaquetar.py                ← genera descarga/ (zip, huella, manuales, LEEME)
├── main.py                      ← FastAPI: genera datos al arrancar
├── requirements.txt · .env.example · VERSION
├── src/
│   ├── database.py              ← SQLAlchemy (SQLite o MySQL) + columnas nuevas automáticas
│   ├── security.py              ← sesión por cookie firmada, bcrypt
│   ├── models/                  ← user.py (con tienda), ticket.py
│   ├── routers/                 ← auth.py, usuario.py, manager.py (bandeja, analítica, hoy,
│   │                               predicciones, descargas, API del asistente)
│   ├── services/
│   │   ├── analytics.py         ← gráficas de Resumen y Hoy
│   │   ├── campaigns.py         ← calendario comercial y festivos
│   │   ├── forecast.py          ← modelos, validación, matriz de confusión, gráficas
│   │   ├── notebook.py          ← genera el notebook de Colab y su ejecutable
│   │   ├── asistente.py         ← asistente de decisiones
│   │   └── ticket_service.py    ← numeración de tickets
│   ├── templates/               ← base, auth, usuario, manager (bandeja, analitica, hoy, predicciones)
│   └── static/                  ← css/alimerka-m3.css, img/ (logo, icono), js/ (graficas, asistente)
├── scripts/                     ← seed_users, seed_tickets, build_notebook
├── notebooks/                   ← prediccion_campanas.ipynb y .py (generados)
└── docs/
    ├── manuales/                ← manuales de instalación y de usuario (versión actual)
    └── docs/                    ← especificaciones (sdd/) y manuales PDF de la aplicación anterior
```

`src/static/css/main.css` es la hoja de estilos original; ya no se usa.

---

## Base de datos MySQL (opcional)

En `.env`:
```
DATABASE_URL=mysql+pymysql://usuario:contraseña@localhost/alitickets
```

Instala el driver en el entorno del portal: `pip install pymysql`

---

## Comprobaciones

No hay pruebas automáticas (`tests/` está vacío). Lo verificado en esta versión:

- Instalación limpia desde el zip en Windows (8 pasos, acceso directo, segundo arranque en segundos).
- Notebook ejecutado de principio a fin y ejecutable con las tres fuentes de datos; mismas cifras que
  el portal con los mismos datos.
- Pantallas, descargas de gráficas, asistente y permisos (un usuario no ve ni puede consultar el asistente).
- Compatibilidad del código con Python 3.10+ (compilado con 3.11); el lanzador rechaza versiones anteriores.
- macOS: los lanzadores solo se han comprobado con bash, no en un Mac real.

---

## Historial de versiones

| Versión | Cambios |
|---|---|
| 2.1.0 | Pestaña **Hoy**, modelo **ensemble**, **asistente de decisiones**; manuales y README revisados |
| 2.0.0 | Predicciones por campaña con matriz de confusión y mapas de calor, notebook de Colab y su ejecutable, gráficas descargables, estilos de la aplicación anterior, etiqueta de tienda, lanzador portable con acceso directo, programa de distribución, datos sintéticos de dos años |
