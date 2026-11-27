"""Predicciones de demanda: motor del notebook de Colab ejecutado dentro del portal.

Flujo (mismas celdas que el notebook):
  1. Serie diaria de tickets creados (días sin tickets = 0), hasta ayer.
  2. Variables de calendario: día de la semana, mes, festivos, campañas y tendencia.
     Sin retardos: al prever varios días seguidos acumularían error (ver docs/sdd/SPEC.md).
  3. Validación temporal: últimos 90 días como prueba, frente a un baseline ingenuo.
  4. Reentrenamiento con todo el historial y predicción de la campaña elegida.
"""
from __future__ import annotations

import io
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from src.services.campaigns import (
    CAMPAIGNS, FESTIVOS, black_friday, next_window, previous_window,
)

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
