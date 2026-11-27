#!/usr/bin/env python3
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

DEFAULTS = {"campana": "black_friday", "modelo": "gradient", "representacion": "lineas"}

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
    sys.exit(f"Falta una librería ({falta.name}). Instala las dependencias con:\n"
             "    python -m pip install numpy pandas matplotlib scikit-learn\n"
             "o usa ejecutar_prediccion.bat / ejecutar_prediccion.command, que lo hacen solos.")
matplotlib.use("Agg")


# ===========================================================================
# Motor: calendario comercial (copiado de src/services/campaigns.py)
# ===========================================================================

"""Calendario comercial: campañas y festivos (mismas ventanas que la aplicación anterior)."""

from datetime import date, timedelta

CAMPAIGNS = {
    "black_friday": "Black Friday",
    "navidad": "Navidad",
    "rebajas_invierno": "Rebajas de invierno",
    "rebajas_verano": "Rebajas de verano",
    "proximos_30": "Sin campaña · próximos 30 días",
}

FESTIVOS = {(1, 1), (1, 6), (12, 25)}

# Tickets por día de la semana (lunes = 0) en el generador sintético
WEEKDAY_FACTOR = [1.25, 1.10, 1.0, 1.0, 1.05, 0.75, 0.25]


def black_friday(year: int) -> date:
    """Viernes siguiente al cuarto jueves de noviembre."""
    first = date(year, 11, 1)
    first_thursday = first + timedelta(days=(3 - first.weekday()) % 7)
    return first_thursday + timedelta(weeks=3, days=1)


def campaign_window(key: str, year: int) -> tuple[date, date]:
    """Primer y último día (incluidos) de la campaña en ese año."""
    if key == "black_friday":
        friday = black_friday(year)
        return friday - timedelta(days=10), friday + timedelta(days=7)
    if key == "navidad":
        return date(year, 12, 5), date(year, 12, 24)
    if key == "rebajas_invierno":
        return date(year, 1, 7), date(year, 2, 10)
    if key == "rebajas_verano":
        return date(year, 7, 1), date(year, 8, 31)
    raise KeyError(key)


def next_window(key: str, today: date) -> tuple[date, date]:
    """Edición en curso o la próxima de la campaña (la que aún no ha terminado)."""
    if key == "proximos_30":
        return today, today + timedelta(days=29)
    for year in (today.year, today.year + 1):
        start, end = campaign_window(key, year)
        if end >= today:
            return start, end
    raise ValueError(key)


def previous_window(key: str, start: date, end: date) -> tuple[date, date]:
    """Misma campaña un año antes (o los mismos días del año anterior)."""
    if key == "proximos_30":
        return start - timedelta(days=364), end - timedelta(days=364)  # mismo día de la semana
    return campaign_window(key, start.year - 1)


def demand_factor(day: date) -> float:
    """Multiplicador de demanda por campaña y festivo (lo usa el generador sintético)."""
    if (day.month, day.day) in FESTIVOS:
        return 0.3
    bf = black_friday(day.year)
    offset = (day - bf).days
    if -1 <= offset <= 3:
        return 1.7  # Black Friday y fin de semana hasta Cyber Monday
    if -10 <= offset <= 7:
        return 1.2
    if date(day.year, 12, 5) <= day <= date(day.year, 12, 24):
        return 1.45
    if day.month == 12 and day.day >= 26 or day.month == 1 and day.day <= 6:
        return 1.15
    if date(day.year, 1, 7) <= day <= date(day.year, 2, 10):
        return 1.25
    if day.month in (7, 8):
        return 1.15
    return 1.0


def expected_volume(day: date, progress: float, media: float) -> float:
    """Tickets esperados un día: media × día de la semana × tendencia × campaña/festivo.

    `progress` va de 0 (inicio del historial) a 1 (hoy): la demanda crece un 50 % en el periodo.
    """
    tendencia = 0.8 + 0.4 * progress
    return media * WEEKDAY_FACTOR[day.weekday()] * tendencia * demand_factor(day)


# ===========================================================================
# Motor: modelos y predicción (copiado de src/services/forecast.py)
# ===========================================================================

"""Predicciones de demanda: motor del notebook de Colab ejecutado dentro del portal.

Flujo (mismas celdas que el notebook):
  1. Serie diaria de tickets creados (días sin tickets = 0), hasta ayer.
  2. Variables de calendario: día de la semana, mes, festivos, campañas y tendencia.
     Sin retardos: al prever varios días seguidos acumularían error (ver docs/sdd/SPEC.md).
  3. Validación temporal: últimos 90 días como prueba, frente a un baseline ingenuo.
  4. Reentrenamiento con todo el historial y predicción de la campaña elegida.
"""

import io
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone

import matplotlib
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

# ---------------------------------------------------------------------------
# Opciones de configuración (pantalla Predicciones)
# ---------------------------------------------------------------------------

MODELS = {
    "gradient": "Gradient boosting (árboles, pérdida de Poisson)",
    "random_forest": "Random forest (bosque de árboles)",
    "lineal": "Regresión lineal (mínimos cuadrados)",
    "ensemble": "Ensemble (media de gradient boosting, random forest y lineal)",
    "ingenuo": "Ingenuo estacional (media de las 4 últimas semanas)",
}
# Modelos que promedia el ensemble: árboles (interacciones) + lineal (efectos aditivos y tendencia)
ENSEMBLE_MEMBERS = ("gradient", "random_forest", "lineal")
REPRESENTATIONS = {
    "lineas": "Líneas: predicción frente a real y año anterior",
    "barras": "Barras agrupadas por día",
    "acumulado": "Curva acumulada de la campaña",
    "calor": "Mapa de calor por semana y día",
    "tabla": "Solo tabla día a día",
}
DEFAULT_MODEL = "gradient"
DEFAULT_REPRESENTATION = "lineas"
DEFAULT_CAMPAIGN = "black_friday"

TEST_DAYS = 90
MIN_DAYS = 365 + TEST_DAYS

# Paleta de BRAND_TOKENS.md (misma asignación que la aplicación anterior)
C_REAL, C_PRED, C_PREV = "#003B71", "#E65100", "#8A8F98"
C_TEXT, C_MUTED, C_GRID = "#1A1C1E", "#44474F", "#C4C6D0"


# ---------------------------------------------------------------------------
# 1. Datos
# ---------------------------------------------------------------------------

def _today() -> date:
    return datetime.now(timezone.utc).date()


def daily_series(db, until: date) -> pd.Series:
    """Tickets creados por día en la base de datos del portal, hasta el día anterior a `until`."""
    from sqlalchemy import func, select  # solo en el portal: el notebook carga un CSV
    from src.models.ticket import Ticket

    dia = func.date(Ticket.created_at)
    rows = db.execute(select(dia, func.count()).group_by(dia)).all()
    return complete_series({pd.Timestamp(d): n for d, n in rows}, until)


def complete_series(counts: dict, until: date) -> pd.Series:
    """Serie diaria continua (días sin tickets = 0) que termina el día anterior a `until`."""
    if not counts:
        return pd.Series(dtype="float64")
    s = pd.Series(counts, dtype="float64").sort_index()
    end = pd.Timestamp(until) - pd.Timedelta(days=1)
    s = s[s.index <= end]
    if s.empty:
        return s
    return s.reindex(pd.date_range(s.index.min(), end, freq="D"), fill_value=0.0)


# ---------------------------------------------------------------------------
# 2. Variables de calendario
# ---------------------------------------------------------------------------

def features(dates: pd.DatetimeIndex, origin: pd.Timestamp) -> pd.DataFrame:
    d = pd.DatetimeIndex(dates)
    bf_off = [(x.date() - black_friday(x.year)).days for x in d]
    # Días respecto a la Navidad más cercana (en enero cuenta la del año anterior)
    xmas_off = [(x.date() - date(x.year - (x.month < 7), 12, 25)).days for x in d]
    return pd.DataFrame({
        "dow": d.day_of_week,
        "month": d.month,
        "dom": d.day,
        "woy": d.isocalendar().week.to_numpy().astype(int),
        "weekend": (d.day_of_week >= 5).astype(int),
        "festivo": [int((x.month, x.day) in FESTIVOS) for x in d],
        "bf_offset": np.clip(bf_off, -11, 11),
        "xmas_offset": np.clip(xmas_off, -31, 31),
        "rebajas_inv": [int(date(x.year, 1, 7) <= x.date() <= date(x.year, 2, 10)) for x in d],
        "rebajas_ver": [int(x.month in (7, 8)) for x in d],
        "verano": [int(x.month in (7, 8, 9)) for x in d],
        "trend": (d - origin).days / 365.25,
    }, index=d)


# ---------------------------------------------------------------------------
# 3. Modelos
# ---------------------------------------------------------------------------

def _make_model(key: str):
    from sklearn.compose import ColumnTransformer
    from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
    from sklearn.linear_model import LinearRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import OneHotEncoder

    if key == "random_forest":
        return RandomForestRegressor(n_estimators=300, min_samples_leaf=2, random_state=42, n_jobs=-1)
    if key == "lineal":
        cat = ["dow", "month"]
        pre = ColumnTransformer([("cat", OneHotEncoder(handle_unknown="ignore"), cat)], remainder="passthrough")
        return make_pipeline(pre, LinearRegression())
    return HistGradientBoostingRegressor(
        loss="poisson", max_iter=300, learning_rate=0.05, max_leaf_nodes=31, random_state=42,
    )


def _naive(history: pd.Series, dates: pd.DatetimeIndex) -> np.ndarray:
    """Ingenuo estacional: media de las 4 últimas semanas del mismo día de la semana."""
    out = []
    for d in dates:
        same = history[history.index.day_of_week == d.day_of_week].tail(4)
        out.append(float(same.mean()) if len(same) else 0.0)
    return np.asarray(out)


def _fit_predict(key: str, history: pd.Series, dates: pd.DatetimeIndex) -> np.ndarray:
    if key == "ingenuo":
        return _naive(history, dates)
    from threadpoolctl import threadpool_limits
    # Con ~700 filas, el paralelismo OpenMP cuesta más de lo que aporta
    with threadpool_limits(1):
        if key == "ensemble":
            # Media simple: los errores de modelos distintos se compensan en parte
            return np.mean([_fit_predict_model(m, history, dates) for m in ENSEMBLE_MEMBERS], axis=0)
        return _fit_predict_model(key, history, dates)


def _fit_predict_model(key: str, history: pd.Series, dates: pd.DatetimeIndex) -> np.ndarray:
    origin = history.index[0]
    X, Xf = features(history.index, origin), features(dates, origin)
    y = history.to_numpy()
    model = _make_model(key)
    if key == "lineal":
        model.fit(X, y)
        return np.clip(model.predict(Xf), 0, None)
    # Árboles: no extrapolan la tendencia. Se separa una tendencia lineal y los árboles
    # aprenden el efecto de calendario como cociente sobre ella.
    from sklearn.linear_model import LinearRegression
    trend = LinearRegression().fit(X[["trend"]], y)
    base = np.clip(trend.predict(X[["trend"]]), 1, None)
    base_f = np.clip(trend.predict(Xf[["trend"]]), 1, None)
    model.fit(X.drop(columns="trend"), y / base)
    return np.clip(model.predict(Xf.drop(columns="trend")) * base_f, 0, None)


# Niveles de demanda para la matriz de confusión (percentiles del entrenamiento)
DEMAND_LEVELS = ["Baja", "Normal", "Alta", "Pico"]
LEVEL_PERCENTILES = (25, 75, 90)


def _levels(values: np.ndarray, thresholds: np.ndarray) -> np.ndarray:
    return np.digitize(values, thresholds)  # 0 Baja · 1 Normal · 2 Alta · 3 Pico


def _confusion(train: pd.Series, y: np.ndarray, p: np.ndarray, p_base: np.ndarray) -> dict:
    """Compara nivel real y previsto en los días de validación (filas = real, columnas = predicción)."""
    from sklearn.metrics import confusion_matrix

    thresholds = np.percentile(train.to_numpy(), LEVEL_PERCENTILES)
    real, pred, base = _levels(y, thresholds), _levels(p, thresholds), _levels(p_base, thresholds)
    labels = list(range(len(DEMAND_LEVELS)))
    return {
        "labels": DEMAND_LEVELS,
        "thresholds": [float(t) for t in thresholds],
        "matrix": confusion_matrix(real, pred, labels=labels).tolist(),
        "accuracy": float(np.mean(real == pred)),
        "baseline_accuracy": float(np.mean(real == base)),
        "adjacent": float(np.mean(np.abs(real - pred) <= 1)),
    }


def _metrics(y: np.ndarray, p: np.ndarray) -> dict:
    err = y - p
    return {"mae": float(np.mean(np.abs(err))), "rmse": float(np.sqrt(np.mean(err ** 2)))}


# ---------------------------------------------------------------------------
# 4. Ejecución completa
# ---------------------------------------------------------------------------

@dataclass
class PredictionResult:
    status: str                       # ok | insufficient_data
    message: str = ""
    today: date | None = None
    campaign: str = ""
    model: str = ""
    representation: str = ""
    start: date | None = None
    end: date | None = None
    prev_start: date | None = None
    prev_end: date | None = None
    rows: list[dict] = field(default_factory=list)
    totals: dict = field(default_factory=dict)
    validation: dict = field(default_factory=dict)
    confusion: dict = field(default_factory=dict)
    confusion_chart: str = ""
    chart: str = ""


def run_prediction(db, campaign: str, model: str, representation: str) -> PredictionResult:
    """Portal: carga la serie de la base de datos y predice."""
    today = _today()
    return predict(daily_series(db, today), today, campaign, model, representation)


def predict(series: pd.Series, today: date, campaign: str, model: str, representation: str) -> PredictionResult:
    """Motor completo (portal y notebook): validación, entrenamiento y predicción de la campaña."""
    res = PredictionResult(status="ok", campaign=campaign, model=model, representation=representation, today=today)
    if len(series) < MIN_DAYS:
        res.status = "insufficient_data"
        res.message = (f"Historial insuficiente para entrenar: {len(series)} días "
                       f"(se necesitan {MIN_DAYS}: 365 de entrenamiento y {TEST_DAYS} de prueba).")
        return res

    # Validación fuera de muestra (sin fuga temporal)
    train, test = series.iloc[:-TEST_DAYS], series.iloc[-TEST_DAYS:]
    pred_test = _fit_predict(model, train, test.index)
    pred_base = _naive(train, test.index)
    m_model = _metrics(test.to_numpy(), pred_test)
    m_base = _metrics(test.to_numpy(), pred_base)
    res.confusion = _confusion(train, test.to_numpy(), pred_test, pred_base)
    res.validation = {
        "model": m_model, "baseline": m_base,
        "beats_baseline": m_model["mae"] < m_base["mae"],
        "test_from": test.index[0].date(), "test_to": test.index[-1].date(),
        "train_days": len(train),
    }

    # Ventana de la campaña y misma campaña del año anterior
    start, end = next_window(campaign, today)
    prev_start, prev_end = previous_window(campaign, start, end)
    res.start, res.end, res.prev_start, res.prev_end = start, end, prev_start, prev_end

    days = pd.date_range(start, end, freq="D")
    future = days[days >= pd.Timestamp(today)]
    pred = dict(zip(future, _fit_predict(model, series, future))) if len(future) else {}
    prev_days = pd.date_range(prev_start, prev_end, freq="D")

    rows = []
    for i, d in enumerate(days):
        real = float(series[d]) if d in series.index else None
        prev_d = prev_days[i] if i < len(prev_days) else None
        prev = float(series[prev_d]) if prev_d is not None and prev_d in series.index else None
        rows.append({
            "date": d.date(), "real": real, "pred": pred.get(d), "prev": prev,
            "prev_date": prev_d.date() if prev_d is not None else None,
            "future": d.date() >= today,
        })
    res.rows = rows

    real_acc = sum(r["real"] for r in rows if r["real"] is not None)
    pred_rest = sum(r["pred"] for r in rows if r["pred"] is not None)
    prev_total = sum(r["prev"] for r in rows if r["prev"] is not None)
    closing = real_acc + pred_rest
    res.totals = {
        "real_acc": real_acc, "pred_rest": pred_rest, "closing": closing, "prev_total": prev_total,
        "variation": (closing / prev_total - 1) * 100 if prev_total else None,
        "days": len(rows), "days_left": len(future),
    }
    if representation != "tabla":
        res.chart = _chart(res, representation)
    res.confusion_chart = _confusion_chart(res.confusion, MODELS[model])
    return res


# ---------------------------------------------------------------------------
# Gráficas (matplotlib → SVG incrustado)
# ---------------------------------------------------------------------------

def _style(ax, title: str, ylabel: str):
    ax.set_facecolor("#FFFFFF")
    ax.figure.set_facecolor("#FFFFFF")
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color(C_GRID)
    ax.grid(axis="y", color=C_GRID, linewidth=.6, alpha=.6)
    ax.set_axisbelow(True)
    ax.tick_params(colors=C_MUTED, labelsize=9)
    ax.set_title(title, color=C_TEXT, fontsize=12, fontweight="bold", loc="left", pad=12)
    ax.set_ylabel(ylabel, color=C_MUTED, fontsize=9)


def _svg(fig) -> str:
    buf = io.StringIO()
    fig.savefig(buf, format="svg", bbox_inches="tight", facecolor="#FFFFFF")
    plt.close(fig)
    return buf.getvalue()


def _heatmap(res: PredictionResult) -> str:
    """Calendario de la campaña: filas = semanas, columnas = días. Real hasta ayer, predicción desde hoy."""
    from matplotlib.colors import LinearSegmentedColormap
    from matplotlib.patches import Rectangle

    dias = pd.DatetimeIndex([r["date"] for r in res.rows])
    lunes = (dias - pd.to_timedelta(dias.day_of_week, unit="D")).unique()
    valores = np.full((len(lunes), 7), np.nan)
    es_pred = np.zeros((len(lunes), 7), dtype=bool)
    for r, d in zip(res.rows, dias):
        fila = lunes.get_loc(d - pd.Timedelta(days=d.day_of_week))
        v = r["real"] if r["real"] is not None else r["pred"]
        valores[fila, d.day_of_week] = np.nan if v is None else v
        es_pred[fila, d.day_of_week] = r["real"] is None and r["pred"] is not None

    cmap = LinearSegmentedColormap.from_list("alimerka", ["#FFFFFF", "#D6E3FF", "#003B71"])
    cmap.set_bad("#F4F5F7")
    fig, ax = plt.subplots(figsize=(8, 0.75 * len(lunes) + 1.6))
    im = ax.imshow(np.ma.masked_invalid(valores), cmap=cmap, aspect="auto",
                   vmin=0, vmax=np.nanmax(valores) if np.isfinite(valores).any() else 1)
    tope = np.nanmax(valores) if np.isfinite(valores).any() else 1
    for i in range(len(lunes)):
        for j in range(7):
            v = valores[i, j]
            if np.isnan(v):
                continue
            dia = (lunes[i] + pd.Timedelta(days=j)).day
            color = "#FFFFFF" if v > tope * 0.6 else C_TEXT
            ax.text(j, i - 0.18, f"{dia}", ha="center", va="center", fontsize=7, color=color, alpha=.75)
            ax.text(j, i + 0.12, f"{v:.0f}", ha="center", va="center", fontsize=10, fontweight="bold", color=color)
            if es_pred[i, j]:
                ax.add_patch(Rectangle((j - .47, i - .47), .94, .94, fill=False, edgecolor="#FECF07", linewidth=2.5))
    ax.set_xticks(range(7), ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"])
    ax.set_yticks(range(len(lunes)), [f"Semana del {d:%d/%m}" for d in lunes])
    ax.tick_params(length=0, colors=C_MUTED, labelsize=9)
    ax.xaxis.tick_top()
    for sp in ax.spines.values():
        sp.set_visible(False)
    cb = fig.colorbar(im, ax=ax, fraction=.03, pad=.02)
    cb.set_label("Tickets/día", color=C_MUTED, fontsize=8)
    cb.ax.tick_params(labelsize=8, colors=C_MUTED)
    ax.set_title(f"{CAMPAIGNS[res.campaign]}: mapa de calor diario", color=C_TEXT, fontsize=12,
                 fontweight="bold", loc="left", pad=28)
    ax.text(0, -0.08, "Borde amarillo: predicción · sin borde: real", transform=ax.transAxes,
            fontsize=8, color=C_MUTED, va="top")
    fig.tight_layout()
    return _svg(fig)


def _confusion_chart(conf: dict, nombre_modelo: str) -> str:
    """Matriz de confusión por nivel de demanda (validación de 90 días)."""
    from matplotlib.colors import LinearSegmentedColormap
    from matplotlib.patches import Rectangle

    m = np.asarray(conf["matrix"])
    n = len(conf["labels"])
    cmap = LinearSegmentedColormap.from_list("alimerka", ["#FFFFFF", "#D6E3FF", "#003B71"])
    fig, ax = plt.subplots(figsize=(5.6, 4.8))
    ax.imshow(m, cmap=cmap, vmin=0)
    tope = m.max() or 1
    filas = m.sum(axis=1)
    for i in range(n):
        for j in range(n):
            pct = f"{m[i, j] / filas[i] * 100:.0f}%" if filas[i] else "—"
            color = "#FFFFFF" if m[i, j] > tope * 0.55 else C_TEXT
            ax.text(j, i - 0.1, str(m[i, j]), ha="center", va="center", fontsize=13, fontweight="bold", color=color)
            ax.text(j, i + 0.22, pct, ha="center", va="center", fontsize=8, color=color)
            if i == j:
                ax.add_patch(Rectangle((j - .48, i - .48), .96, .96, fill=False, edgecolor="#FECF07", linewidth=2.5))
    t = conf["thresholds"]
    rangos = [f"<{t[0]:.0f}", f"{t[0]:.0f}–{t[1]:.0f}", f"{t[1]:.0f}–{t[2]:.0f}", f">{t[2]:.0f}"]
    etiquetas = [f"{l}\n{r}" for l, r in zip(conf["labels"], rangos)]
    ax.set_xticks(range(n), etiquetas, fontsize=8)
    ax.set_yticks(range(n), etiquetas, fontsize=8)
    ax.set_xlabel("Nivel previsto (tickets/día)", color=C_MUTED, fontsize=9)
    ax.set_ylabel("Nivel real (tickets/día)", color=C_MUTED, fontsize=9)
    ax.tick_params(length=0, colors=C_MUTED)
    for sp in ax.spines.values():
        sp.set_visible(False)
    ax.set_title(f"Matriz de confusión · acierto {conf['accuracy'] * 100:.0f} %", color=C_TEXT,
                 fontsize=12, fontweight="bold", loc="left", pad=10)
    ax.text(0, -0.22, f"{nombre_modelo} · validación de 90 días\nDiagonal (borde amarillo) = acierto; % sobre cada fila real",
            transform=ax.transAxes, fontsize=7.5, color=C_MUTED, va="top")
    fig.tight_layout()
    return _svg(fig)


def _chart(res: PredictionResult, representation: str) -> str:
    if representation == "calor":
        return _heatmap(res)
    df = pd.DataFrame(res.rows)
    x = pd.to_datetime(df["date"])
    real = df["real"].astype("float64")
    pred = df["pred"].astype("float64")
    prev = df["prev"].astype("float64")
    nombre = CAMPAIGNS[res.campaign]
    lbl_prev = f"Año anterior ({res.prev_start:%d/%m/%Y}–{res.prev_end:%d/%m/%Y})"

    fig, ax = plt.subplots(figsize=(10, 4))
    if representation == "barras":
        w = 0.28
        xi = np.arange(len(df))
        ax.bar(xi - w, prev.fillna(0), w, color=C_PREV, label=lbl_prev)
        ax.bar(xi, real.fillna(0), w, color=C_REAL, label="Real")
        ax.bar(xi + w, pred.fillna(0), w, color=C_PRED, label="Predicción")
        step = max(1, len(df) // 12)
        ax.set_xticks(xi[::step], [d.strftime("%d/%m") for d in x[::step]])
        _style(ax, f"{nombre}: tickets por día", "Tickets/día")
    elif representation == "acumulado":
        combinado = real.fillna(0) + pred.fillna(0)
        ax.plot(x, prev.fillna(0).cumsum(), color=C_PREV, linewidth=1.8, label=lbl_prev)
        acum = combinado.cumsum()
        mask_real = real.notna()
        ax.plot(x[mask_real], acum[mask_real], color=C_REAL, linewidth=2.2, label="Real acumulado")
        mask_pred = pred.notna()
        if mask_pred.any():
            # Une la curva prevista con el último real para que no quede un hueco
            idx = np.where(mask_pred)[0]
            if idx[0] > 0:
                idx = np.insert(idx, 0, idx[0] - 1)
            ax.plot(x.iloc[idx], acum.iloc[idx], color=C_PRED, linewidth=2.2, linestyle="--", label="Cierre previsto")
        _style(ax, f"{nombre}: tickets acumulados", "Tickets acumulados")
    else:  # lineas
        ax.plot(x, prev, color=C_PREV, linewidth=1.5, label=lbl_prev)
        ax.plot(x, real, color=C_REAL, linewidth=2.2, marker="o", markersize=3, label="Real")
        ax.plot(x, pred, color=C_PRED, linewidth=2.2, linestyle="--", marker="o", markersize=3, label="Predicción")
        if pred.notna().any():
            ax.fill_between(x, pred * 0.85, pred * 1.15, where=pred.notna(), color="#FFF3B0", alpha=.8, linewidth=0)
        _style(ax, f"{nombre}: predicción frente a real", "Tickets/día")

    if representation != "barras":
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%d/%m"))
        plt.setp(ax.xaxis.get_majorticklabels(), rotation=0, fontsize=8)
    hoy = pd.Timestamp(res.today)
    if x.min() <= hoy <= x.max() and representation != "barras":
        ax.axvline(hoy, color=C_TEXT, linewidth=.8, linestyle=":")
        ax.text(hoy, ax.get_ylim()[1], " hoy", color=C_TEXT, fontsize=8, va="top")
    ax.legend(frameon=False, fontsize=8, loc="upper left", bbox_to_anchor=(0, -0.1), ncol=3)
    fig.tight_layout()
    return _svg(fig)


# ===========================================================================
# Datos y comparativa (mismas funciones que el notebook)
# ===========================================================================

import io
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
