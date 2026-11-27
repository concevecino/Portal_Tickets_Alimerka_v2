"""Construye el notebook de Colab de predicciones y su ejecutable a partir del código del portal.

Las celdas del motor se copian literalmente de `campaigns.py` y `forecast.py`, así el notebook,
el ejecutable y la pantalla Predicciones calculan exactamente lo mismo.

  python -m scripts.build_notebook   → notebooks/prediccion_campanas.ipynb  (Colab / Jupyter)
                                     → notebooks/prediccion_campanas.py     (ejecutable)
  GET /manager/analitica/predicciones/notebook.ipynb   (con la configuración elegida)
  GET /manager/analitica/predicciones/ejecutable.py
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from src.services.campaigns import CAMPAIGNS
from src.services.forecast import MODELS, REPRESENTATIONS

SERVICES = Path(__file__).resolve().parent


def _engine_source(name: str) -> str:
    src = (SERVICES / name).read_text(encoding="utf-8")
    src = src.replace("from __future__ import annotations\n", "")
    # Todo vive en el mismo espacio de nombres: fuera los imports del paquete
    src = re.sub(r"from src\.services\.campaigns import \([^)]*\)\n", "", src)
    src = src.replace('matplotlib.use("Agg")\n', "")
    return src.strip() + "\n"


# ---------------------------------------------------------------------------
# Código compartido por el notebook y el ejecutable
# ---------------------------------------------------------------------------

DATA_CODE = '''import io
import sqlite3
from datetime import date, timedelta
from pathlib import Path


def generar_serie_sintetica(dias=730, por_dia=25, semilla=42):
    """Serie diaria con la misma fórmula que scripts/seed_tickets.py (sin el detalle de cada ticket)."""
    rng = np.random.default_rng(semilla)
    hoy = _today()
    fechas = [hoy - timedelta(days=dias - i) for i in range(dias)]
    valores = [rng.poisson(expected_volume(d, i / dias, por_dia)) for i, d in enumerate(fechas)]
    return complete_series({pd.Timestamp(d): v for d, v in zip(fechas, valores)}, hoy), hoy


def cargar_csv(ruta=None):
    """Serie exportada del portal (fecha,tickets). En Colab, sin ruta, abre el diálogo de subida."""
    contenido = ruta
    if contenido is None:
        try:
            from google.colab import files  # type: ignore
            subido = files.upload()
            contenido = io.BytesIO(next(iter(subido.values())))
        except ImportError:
            contenido = "serie_diaria.csv"
    df = pd.read_csv(contenido, parse_dates=["fecha"])
    hoy = (df["fecha"].max() + pd.Timedelta(days=1)).date()  # el portal exporta hasta ayer
    return complete_series(dict(zip(df["fecha"], df["tickets"])), hoy), hoy


def cargar_portal(ruta_db):
    """Tickets por día leídos directamente de la base de datos SQLite del portal (portal.db)."""
    with sqlite3.connect(f"file:{Path(ruta_db).as_posix()}?mode=ro", uri=True) as con:
        filas = con.execute("SELECT substr(created_at, 1, 10), COUNT(*) FROM tickets GROUP BY 1").fetchall()
    hoy = _today()
    return complete_series({pd.Timestamp(d): n for d, n in filas}, hoy), hoy


def comparar_modelos(serie, hoy, campana):
    """Misma validación y cierre previsto con cada uno de los modelos."""
    filas = []
    for clave, nombre in MODELS.items():
        r = predict(serie, hoy, campana, clave, "tabla")
        if r.status == "ok":
            filas.append({"Modelo": nombre, "MAE": r.validation["model"]["mae"], "RMSE": r.validation["model"]["rmse"],
                          "Acierto nivel": r.confusion["accuracy"],
                          "Cierre previsto": r.totals["closing"], "Año anterior": r.totals["prev_total"]})
    return pd.DataFrame(filas).set_index("Modelo").round(2).sort_values("MAE")


def tabla_dia_a_dia(res):
    tabla = pd.DataFrame(res.rows)[["date", "real", "pred", "prev", "prev_date"]]
    tabla.columns = ["Fecha", "Real", "Predicción", "Año anterior", "Fecha año anterior"]
    return tabla.round(1)
'''

# ---------------------------------------------------------------------------
# Notebook (.ipynb)
# ---------------------------------------------------------------------------

def _lines(text: str) -> list[str]:
    parts = text.strip("\n").split("\n")
    return [p + "\n" for p in parts[:-1]] + [parts[-1]]


def _md(text: str) -> dict:
    return {"cell_type": "markdown", "metadata": {}, "source": _lines(text)}


def _code(text: str, title: str | None = None) -> dict:
    meta = {"cellView": "form"} if title else {}
    return {"cell_type": "code", "metadata": meta, "execution_count": None, "outputs": [], "source": _lines(text)}


def _param(var: str, value: str, options: dict) -> str:
    return f'{var} = "{value}"  # @param {json.dumps(list(options))}'


def build_notebook(campana: str = "black_friday", modelo: str = "gradient", representacion: str = "lineas") -> dict:
    tabla = lambda d: "\n".join(f"| `{k}` | {v} |" for k, v in d.items())
    cells = [
        _md("""# Portal de Tickets Alimerka · Predicciones por campaña

Mismo motor que la pantalla **Analítica → Predicciones** del portal: entrena un modelo con el
historial diario de tickets, lo valida con los últimos 90 días frente a un baseline ingenuo y prevé
la campaña elegida. *Datos ficticios.*

**Cómo usarlo en Colab:** `Entorno de ejecución → Ejecutar todo`. Elige la configuración en el
formulario de la celda siguiente. Para usar los datos del portal, descarga la serie desde
*Predicciones → Descargar serie (CSV)* y pon `FUENTE = "csv"`: Colab te pedirá el archivo.

**Ejecutable:** este notebook tiene una versión ejecutable, `prediccion_campanas.py`, que hace lo
mismo sin Colab ni Jupyter y guarda las gráficas y un informe HTML (doble clic en
`ejecutar_prediccion.bat` en Windows o `ejecutar_prediccion.command` en macOS)."""),
        _md(f"""## 1. Configuración

**Representación**

| Clave | Opción |
|---|---|
{tabla(REPRESENTATIONS)}

**Modelo de entrenamiento**

| Clave | Opción |
|---|---|
{tabla(MODELS)}

**Campaña**

| Clave | Opción |
|---|---|
{tabla(CAMPAIGNS)}"""),
        _code("\n".join([
            "# @title Configuración de la predicción",
            _param("REPRESENTACION", representacion, REPRESENTATIONS),
            _param("MODELO", modelo, MODELS),
            _param("CAMPANA", campana, CAMPAIGNS),
            'FUENTE = "sintetico"  # @param ["sintetico", "csv"]',
            "SEMILLA = 42  # @param {type:\"integer\"}",
        ]), title="config"),
        _md("## 2. Motor: calendario comercial\nCopiado de `src/services/campaigns.py`."),
        _code(_engine_source("campaigns.py")),
        _md("## 3. Motor: modelos y predicción\nCopiado de `src/services/forecast.py`."),
        _code(_engine_source("forecast.py")),
        _md("""## 4. Datos

- `csv`: serie exportada del portal (columnas `fecha,tickets`, hasta ayer). En Colab se sube con
  un diálogo; fuera de Colab se lee `serie_diaria.csv` de la carpeta actual.
- `sintetico`: dos años generados aquí con la misma fórmula que el generador del portal."""),
        _code(DATA_CODE),
        _code('''serie, HOY = cargar_csv() if FUENTE == "csv" else generar_serie_sintetica(semilla=SEMILLA)
print(f"{len(serie)} días · {int(serie.sum()):,} tickets · del {serie.index[0]:%d/%m/%Y} al {serie.index[-1]:%d/%m/%Y} · hoy = {HOY:%d/%m/%Y}".replace(",", "."))
serie.tail(14).to_frame("tickets")'''),
        _md("## 5. Predicción"),
        _code('''from IPython.display import SVG, Markdown, display

res = predict(serie, HOY, CAMPANA, MODELO, REPRESENTACION)
if res.status != "ok":
    print(res.message)
else:
    t, v = res.totals, res.validation
    variacion = f"{t['variation']:+.1f} %" if t["variation"] is not None else "—"
    display(Markdown(
        f"### {CAMPAIGNS[CAMPANA]} · {res.start:%d/%m/%Y} – {res.end:%d/%m/%Y}\\n\\n"
        f"| Real acumulado | Previsto restante | **Cierre previsto** | Año anterior | Variación |\\n|---|---|---|---|---|\\n"
        f"| {t['real_acc']:.0f} | {t['pred_rest']:.0f} | **{t['closing']:.0f}** | {t['prev_total']:.0f} | {variacion} |\\n\\n"
        f"Modelo: **{MODELS[MODELO]}** · MAE {v['model']['mae']:.2f} frente a {v['baseline']['mae']:.2f} del baseline "
        f"({'mejora' if v['beats_baseline'] else 'no mejora'})."
    ))
    if res.chart:
        display(SVG(res.chart))
    c = res.confusion
    display(Markdown(f"#### Matriz de confusión (validación de 90 días)\\n\\nAcierto por nivel de demanda: **{c['accuracy']*100:.0f} %** "
                     f"(baseline {c['baseline_accuracy']*100:.0f} %, con margen de ±1 nivel {c['adjacent']*100:.0f} %)."))
    display(SVG(res.confusion_chart))'''),
        _md("### Día a día"),
        _code("tabla_dia_a_dia(res)"),
        _md("## 6. Comparar todos los modelos\nMisma validación (últimos 90 días) y cierre previsto de la campaña con cada modelo."),
        _code("comparar_modelos(serie, HOY, CAMPANA)"),
    ]
    return {
        "cells": cells,
        "metadata": {
            "colab": {"provenance": [], "name": "prediccion_campanas.ipynb"},
            "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
            "language_info": {"name": "python"},
        },
        "nbformat": 4,
        "nbformat_minor": 0,
    }


def notebook_json(**kwargs) -> str:
    return json.dumps(build_notebook(**kwargs), ensure_ascii=False, indent=1)


# ---------------------------------------------------------------------------
# Ejecutable (.py)
# ---------------------------------------------------------------------------

_SCRIPT_HEAD = '''#!/usr/bin/env python3
"""Portal de Tickets Alimerka · Predicciones por campaña (ejecutable del notebook de Colab).

Hace lo mismo que notebooks/prediccion_campanas.ipynb sin Colab ni Jupyter: entrena el modelo,
lo valida, prevé la campaña, compara todos los modelos y guarda gráficas (SVG y PNG), tablas
(CSV) y un informe HTML que abre en el navegador.

Generado automáticamente por `python -m scripts.build_notebook` a partir del motor del portal:
no lo edites a mano.

Uso:
  python prediccion_campanas.py                        configuración por defecto
  python prediccion_campanas.py --campana navidad --modelo random_forest --representacion calor
  python prediccion_campanas.py --fuente csv --csv serie_diaria.csv
  python prediccion_campanas.py --ayuda-opciones       lista de valores admitidos

Doble clic: ejecutar_prediccion.bat (Windows) o ejecutar_prediccion.command (macOS), que instalan
lo necesario y lo lanzan.
"""
from __future__ import annotations

import sys

DEFAULTS = {defaults}

if sys.version_info < (3, 10):
    sys.exit("Se necesita Python 3.10 o superior.")
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
try:
    import matplotlib
    import numpy  # noqa: F401
    import pandas  # noqa: F401
    import sklearn  # noqa: F401
except ImportError as falta:
    sys.exit(f"Falta una librería ({{falta.name}}). Instala las dependencias con:\\n"
             "    python -m pip install numpy pandas matplotlib scikit-learn\\n"
             "o usa ejecutar_prediccion.bat / ejecutar_prediccion.command, que lo hacen solos.")
matplotlib.use("Agg")

'''

_SCRIPT_MAIN = r'''
# ===========================================================================
# Ejecución
# ===========================================================================
import argparse
import html
import webbrowser
from datetime import datetime

TOTAL = 6
_PNG: list[bytes] = []
_svg_motor = _svg


def _svg(fig):  # noqa: F811 — además del SVG, guarda una copia PNG de cada gráfica
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=150, bbox_inches="tight", facecolor="#FFFFFF")
    _PNG.append(buf.getvalue())
    return _svg_motor(fig)


def paso(n, texto):
    print(f"\n[{n}/{TOTAL}] {texto}")


def ok(texto):
    print(f"      [OK] {texto}")


def buscar_db(ruta):
    # Primero la base de datos del portal en el que está este ejecutable (notebooks/..), luego la carpeta actual
    candidatos = [Path(ruta)] if ruta else [Path(__file__).resolve().parent.parent / "portal.db", Path("portal.db")]
    return next((c for c in candidatos if c.exists()), None)


def informe_html(res, comparativa, fuente, archivos):
    t, v, c = res.totals, res.validation, res.confusion
    variacion = f"{t['variation']:+.1f} %" if t["variation"] is not None else "—"
    kpi = lambda titulo, valor, nota="": f"<div class='kpi'><span>{titulo}</span><strong>{valor}</strong><small>{nota}</small></div>"
    num = lambda x, dec=0: "" if x is None else f"{x:.{dec}f}"
    filas = "".join(
        "<tr class='{}'><td>{:%d/%m/%Y}</td><td>{}</td><td>{}</td><td>{}</td></tr>".format(
            "fut" if r["future"] else "", r["date"], num(r["real"]), num(r["pred"], 1), num(r["prev"]))
        for r in res.rows)
    descargas = " · ".join(f"<a href='{html.escape(a)}'>{html.escape(a)}</a>" for a in archivos)
    return f"""<!doctype html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Predicción {html.escape(CAMPAIGNS[res.campaign])} · Alimerka</title>
<style>
:root {{ --azul:#003B71; --amarillo:#FECF07; --gris:#44474F; --linea:#E3E5EA; }}
body {{ margin:0; font-family:Roboto,Arial,sans-serif; color:#1A1C1E; background:#fff; }}
header {{ border-bottom:4px solid var(--amarillo); padding:1rem 1.5rem; }}
header b {{ color:#B38F00; font-size:1.3rem; letter-spacing:.02em; }}
main {{ max-width:1100px; margin:0 auto; padding:1.5rem; }}
h1 {{ margin:.2rem 0; }} h2 {{ margin-top:2rem; }}
.meta {{ color:var(--gris); font-size:.9rem; }}
.kpis {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(180px,1fr)); gap:1rem; margin:1rem 0; }}
.kpi {{ border:1px solid var(--linea); border-top:4px solid var(--azul); padding:.8rem 1rem; display:grid; gap:.2rem; }}
.kpi.dest {{ border-top-color:var(--amarillo); }}
.kpi span {{ font-size:.72rem; font-weight:700; text-transform:uppercase; color:var(--gris); }}
.kpi strong {{ font-size:1.8rem; }} .kpi small {{ color:var(--gris); }}
figure {{ margin:1rem 0; border:1px solid var(--linea); padding:1rem; }} figure svg {{ width:100%; height:auto; }}
table {{ border-collapse:collapse; width:100%; font-size:.9rem; }}
th, td {{ padding:.45rem .6rem; border-bottom:1px solid var(--linea); text-align:left; }}
th {{ background:#F4F5F7; font-size:.75rem; text-transform:uppercase; color:var(--gris); }}
tr.fut td {{ background:#FFFBEA; }}
.nota {{ color:var(--gris); font-size:.85rem; }}
</style></head><body>
<header><b>ALIMERKA</b> · Portal de Tickets · Predicciones</header>
<main>
<p class="meta">Generado el {datetime.now():%d/%m/%Y %H:%M} · fuente de datos: {html.escape(fuente)} · datos ficticios</p>
<h1>{html.escape(CAMPAIGNS[res.campaign])} · {res.start:%d/%m/%Y} – {res.end:%d/%m/%Y}</h1>
<p class="meta">Modelo: {html.escape(MODELS[res.model])} · Representación: {html.escape(REPRESENTATIONS[res.representation])}</p>
<div class="kpis">
{kpi("Real acumulado", f"{t['real_acc']:.0f}", f"{t['days'] - t['days_left']} de {t['days']} días")}
{kpi("Previsto restante", f"{t['pred_rest']:.0f}", f"{t['days_left']} días por delante")}
<div class='kpi dest'><span>Cierre previsto</span><strong>{t['closing']:.0f}</strong><small>tickets en la campaña</small></div>
{kpi("Año anterior", f"{t['prev_total']:.0f}", f"variación prevista {variacion}")}
</div>
{f"<figure>{res.chart}</figure>" if res.chart else ""}
<h2>Validación (últimos 90 días)</h2>
<table><tr><th>Modelo</th><th>MAE</th><th>RMSE</th></tr>
<tr><td>{html.escape(MODELS[res.model])}</td><td>{v['model']['mae']:.2f}</td><td>{v['model']['rmse']:.2f}</td></tr>
<tr><td>Baseline ingenuo estacional</td><td>{v['baseline']['mae']:.2f}</td><td>{v['baseline']['rmse']:.2f}</td></tr></table>
<h2>Matriz de confusión</h2>
<p>Acierto por nivel de demanda: <b>{c['accuracy']*100:.0f} %</b> · baseline {c['baseline_accuracy']*100:.0f} % · con margen de ±1 nivel {c['adjacent']*100:.0f} %</p>
<figure style="max-width:520px">{res.confusion_chart}</figure>
<h2>Comparativa de modelos</h2>
{comparativa.to_html(classes="comp", float_format=lambda x: f"{x:.2f}")}
<h2>Día a día</h2>
<table><tr><th>Fecha</th><th>Real</th><th>Predicción</th><th>Año anterior</th></tr>{filas}</table>
<p class="nota">Archivos: {descargas}</p>
<p class="nota">Métricas de diagnóstico con datos sintéticos, no garantía de precisión en producción.</p>
</main></body></html>"""


def main():
    p = argparse.ArgumentParser(description="Predicción de tickets por campaña (ejecutable del notebook de Colab).")
    p.add_argument("--campana", choices=list(CAMPAIGNS), default=DEFAULTS["campana"])
    p.add_argument("--modelo", choices=list(MODELS), default=DEFAULTS["modelo"])
    p.add_argument("--representacion", choices=list(REPRESENTATIONS), default=DEFAULTS["representacion"])
    p.add_argument("--fuente", choices=["auto", "portal", "csv", "sintetico"], default="auto",
                   help="auto: la base de datos del portal si existe; si no, datos sintéticos")
    p.add_argument("--csv", help="ruta del CSV exportado del portal (fecha,tickets)")
    p.add_argument("--db", help="ruta de portal.db (por defecto, la del portal)")
    p.add_argument("--semilla", type=int, default=42, help="semilla de los datos sintéticos")
    p.add_argument("--salida", default="resultados_prediccion", help="carpeta de resultados")
    p.add_argument("--sin-abrir", action="store_true", help="no abrir el informe en el navegador")
    p.add_argument("--ayuda-opciones", action="store_true", help="muestra los valores admitidos y sale")
    a = p.parse_args()

    if a.ayuda_opciones:
        for titulo, opciones in (("--campana", CAMPAIGNS), ("--modelo", MODELS), ("--representacion", REPRESENTATIONS)):
            print(f"\n{titulo}")
            for clave, texto in opciones.items():
                print(f"  {clave:18} {texto}")
        return

    print("Portal de Tickets Alimerka · Predicciones por campaña (ejecutable del notebook)")

    paso(1, "Configuración")
    ok(f"Campaña: {CAMPAIGNS[a.campana]}")
    ok(f"Modelo: {MODELS[a.modelo]}")
    ok(f"Representación: {REPRESENTATIONS[a.representacion]}")

    paso(2, "Cargando los datos")
    fuente = a.fuente
    if fuente == "csv" or (fuente == "auto" and a.csv):
        if not a.csv or not Path(a.csv).exists():
            sys.exit("      [ERROR] Indica un CSV existente con --csv (descárgalo en Predicciones → Descargar serie).")
        serie, hoy = cargar_csv(a.csv)
        fuente = f"CSV {Path(a.csv).name}"
    else:
        db = buscar_db(a.db) if fuente in ("auto", "portal") else None
        serie = None
        if db:
            try:
                serie, hoy = cargar_portal(db)
            except sqlite3.Error:
                serie = None
            if serie is not None and serie.empty:
                serie = None
            if serie is None:
                if fuente == "portal":
                    sys.exit("      [ERROR] La base de datos del portal aún no tiene tickets. Arranca el portal una vez "
                             "(genera el historial) o usa --fuente sintetico.")
                print("      [AVISO] La base de datos del portal aún no tiene tickets (se generan al arrancar el "
                      "portal); se usan datos sintéticos.")
            else:
                fuente = f"base de datos del portal ({db})"
        elif fuente == "portal":
            sys.exit("      [ERROR] No se encuentra portal.db. Arranca el portal una vez o indica --db.")
        if serie is None:
            serie, hoy = generar_serie_sintetica(semilla=a.semilla)
            fuente = f"sintéticos (semilla {a.semilla})"
    tickets = f"{int(serie.sum()):,}".replace(",", ".")
    ok(f"{fuente}: {len(serie)} días, {tickets} tickets, del {serie.index[0]:%d/%m/%Y} al {serie.index[-1]:%d/%m/%Y}")

    paso(3, "Entrenando y validando el modelo (últimos 90 días)")
    _PNG.clear()
    res = predict(serie, hoy, a.campana, a.modelo, a.representacion)
    if res.status != "ok":
        sys.exit(f"      [ERROR] {res.message}")
    pngs = list(_PNG)
    v, c = res.validation, res.confusion
    ok(f"MAE {v['model']['mae']:.2f} frente a {v['baseline']['mae']:.2f} del baseline "
       f"({'mejora' if v['beats_baseline'] else 'no mejora'})")
    ok(f"Matriz de confusión: acierto {c['accuracy']*100:.0f} % (baseline {c['baseline_accuracy']*100:.0f} %, ±1 nivel {c['adjacent']*100:.0f} %)")

    paso(4, f"Prediciendo {CAMPAIGNS[a.campana]} ({res.start:%d/%m/%Y} – {res.end:%d/%m/%Y})")
    t = res.totals
    ok(f"Real acumulado {t['real_acc']:.0f} + previsto {t['pred_rest']:.0f} = cierre previsto {t['closing']:.0f} tickets")
    if t["variation"] is not None:
        ok(f"Año anterior {t['prev_total']:.0f} · variación {t['variation']:+.1f} %")

    paso(5, "Comparando todos los modelos")
    comparativa = comparar_modelos(serie, hoy, a.campana)
    for nombre, fila in comparativa.iterrows():
        print(f"      · {nombre[:48]:48} MAE {fila['MAE']:.2f} · acierto {fila['Acierto nivel']*100:.0f} % · cierre {fila['Cierre previsto']:.0f}")

    paso(6, "Guardando los resultados")
    carpeta = Path(a.salida) / f"{datetime.now():%Y%m%d-%H%M%S}_{a.campana}_{a.modelo}_{a.representacion}"
    carpeta.mkdir(parents=True, exist_ok=True)
    archivos = []
    graficas = ([("prediccion", res.chart)] if res.chart else []) + [("matriz_confusion", res.confusion_chart)]
    for (nombre, svg), png in zip(graficas, pngs):
        (carpeta / f"{nombre}.svg").write_text(svg, encoding="utf-8")
        (carpeta / f"{nombre}.png").write_bytes(png)
        archivos += [f"{nombre}.svg", f"{nombre}.png"]
    tabla_dia_a_dia(res).to_csv(carpeta / "dia_a_dia.csv", index=False, encoding="utf-8-sig")
    comparativa.to_csv(carpeta / "comparativa_modelos.csv", encoding="utf-8-sig")
    archivos += ["dia_a_dia.csv", "comparativa_modelos.csv"]
    informe = carpeta / "informe.html"
    informe.write_text(informe_html(res, comparativa, fuente, archivos), encoding="utf-8")
    ok(f"Carpeta: {carpeta.resolve()}")
    for nombre in ["informe.html", *archivos]:
        print(f"      · {nombre}")

    if not a.sin_abrir:
        webbrowser.open(informe.resolve().as_uri())
        print("\nInforme abierto en el navegador.")
    print("\nListo.")


if __name__ == "__main__":
    main()
'''


def build_script(campana: str = "black_friday", modelo: str = "gradient", representacion: str = "lineas") -> str:
    defaults = json.dumps({"campana": campana, "modelo": modelo, "representacion": representacion}, ensure_ascii=False)
    partes = [
        _SCRIPT_HEAD.format(defaults=defaults),
        "# ===========================================================================\n"
        "# Motor: calendario comercial (copiado de src/services/campaigns.py)\n"
        "# ===========================================================================\n",
        _engine_source("campaigns.py"),
        "\n# ===========================================================================\n"
        "# Motor: modelos y predicción (copiado de src/services/forecast.py)\n"
        "# ===========================================================================\n",
        _engine_source("forecast.py"),
        "\n# ===========================================================================\n"
        "# Datos y comparativa (mismas funciones que el notebook)\n"
        "# ===========================================================================\n",
        DATA_CODE,
        _SCRIPT_MAIN,
    ]
    return "\n".join(partes)
