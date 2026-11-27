"""Analítica: carga los tickets de la BD y genera gráficas con matplotlib (pandas puro).

Funciona sin el notebook: las mismas funciones que usa el notebook están aquí inline.
El notebook de Colab también puede usar este mismo código ejecutando las celdas.
"""
from __future__ import annotations

import base64
import io
from datetime import datetime, timezone

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.models.ticket import Ticket


# ---------------------------------------------------------------------------
# Carga de datos
# ---------------------------------------------------------------------------

def load_dataframe(db: Session) -> pd.DataFrame:
    """Carga todos los tickets como DataFrame."""
    # Columnas sueltas (sin objetos ORM): mucho más rápido con volúmenes grandes
    cols = ["id", "code", "title", "category", "priority", "status", "created_by", "created_at", "updated_at"]
    rows = db.execute(select(*(getattr(Ticket, c) for c in cols))).all()
    df = pd.DataFrame(rows, columns=cols)
    if df.empty:
        return df
    for c in ("category", "priority", "status"):
        df[c] = df[c].map(lambda v: v.value if hasattr(v, "value") else str(v))
    df["created_at"] = pd.to_datetime(df["created_at"])
    df["updated_at"] = pd.to_datetime(df["updated_at"])
    return df


# ---------------------------------------------------------------------------
# Paleta Alimerka
# ---------------------------------------------------------------------------

COLORS = {  # BRAND_TOKENS.md (misma paleta que la aplicación anterior)
    "primary": "#003B71",
    "secondary": "#D6E3FF",
    "accent": "#FECF07",
    "success": "#2E7D32",
    "warning": "#E65100",
    "error": "#C62828",
    "text": "#1A1C1E",
    "surface": "#FFFFFF",
}

CAT_COLORS = ["#003B71", "#FECF07", "#2E7D32", "#E65100", "#5C6BC0"]


def _fig_to_b64(fig) -> str:
    buf = io.BytesIO()
    fig.savefig(buf, format="svg", bbox_inches="tight", facecolor=fig.get_facecolor())
    plt.close(fig)
    return buf.getvalue().decode("utf-8")


def _style_axes(ax, title: str = "", xlabel: str = "", ylabel: str = ""):
    ax.set_facecolor(COLORS["surface"])
    ax.figure.set_facecolor("white")
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color("#C4C6D0")
    ax.tick_params(colors=COLORS["text"], labelsize=9)
    if title:
        ax.set_title(title, color=COLORS["text"], fontsize=11, fontweight="bold", pad=10)
    if xlabel:
        ax.set_xlabel(xlabel, color=COLORS["text"], fontsize=9)
    if ylabel:
        ax.set_ylabel(ylabel, color=COLORS["text"], fontsize=9)


# ---------------------------------------------------------------------------
# Gráficas
# ---------------------------------------------------------------------------

def chart_por_categoria(df: pd.DataFrame) -> str:
    counts = df["category"].value_counts()
    fig, ax = plt.subplots(figsize=(6, 3.5))
    bars = ax.barh(counts.index, counts.values, color=CAT_COLORS[:len(counts)], height=0.6)
    ax.bar_label(bars, padding=4, fontsize=9, color=COLORS["text"])
    _style_axes(ax, "Tickets por servicio")
    ax.set_xlabel("Tickets")
    fig.tight_layout()
    return _fig_to_b64(fig)


def chart_por_estado(df: pd.DataFrame) -> str:
    estado_colors = {
        "abierto": COLORS["warning"],
        "en_progreso": COLORS["primary"],
        "resuelto": COLORS["success"],
        "cerrado": "#78909C",
    }
    counts = df["status"].value_counts()
    colors = [estado_colors.get(s, COLORS["primary"]) for s in counts.index]
    fig, ax = plt.subplots(figsize=(5, 3.5))
    wedges, _, autotexts = ax.pie(
        counts.values, labels=None, colors=colors,
        autopct=lambda p: f"{p:.0f}%" if p >= 4 else "", startangle=90, pctdistance=0.78,
        wedgeprops={"width": 0.45, "edgecolor": "white"},
    )
    for t in autotexts:
        t.set_color("white")
        t.set_fontsize(9)
        t.set_fontweight("bold")
    # Etiquetas en leyenda: los estados pequeños (abierto, en progreso) no se solapan
    ax.legend(wedges, [f"{s.replace('_', ' ')} · {n:,}".replace(",", ".") for s, n in counts.items()],
              loc="center left", bbox_to_anchor=(1, 0.5), frameon=False, fontsize=9)
    ax.set_title("Estado actual", color=COLORS["text"], fontsize=11, fontweight="bold")
    fig.tight_layout()
    return _fig_to_b64(fig)


def chart_por_prioridad(df: pd.DataFrame) -> str:
    orden = ["critica", "alta", "media", "baja"]
    pri_colors = {"critica": COLORS["error"], "alta": COLORS["warning"],
                  "media": COLORS["primary"], "baja": COLORS["success"]}
    # Siempre las cuatro prioridades, también con 0: una barra ausente se confunde con un dato que falta
    counts = df["priority"].value_counts().reindex(orden, fill_value=0)
    fig, ax = plt.subplots(figsize=(5, 3))
    colors = [pri_colors.get(p, COLORS["primary"]) for p in counts.index]
    etiquetas = [{"critica": "crítica"}.get(p, p) for p in counts.index]
    bars = ax.bar(etiquetas, counts.values, color=colors, width=0.5)
    ax.bar_label(bars, padding=3, fontsize=9, color=COLORS["text"])
    _style_axes(ax, "Tickets por prioridad", ylabel="Tickets")
    from matplotlib.ticker import MaxNLocator
    ax.yaxis.set_major_locator(MaxNLocator(integer=True))
    fig.tight_layout()
    return _fig_to_b64(fig)


def chart_evolucion_diaria(df: pd.DataFrame) -> str:
    df2 = df.copy()
    df2["fecha"] = df2["created_at"].dt.date
    daily = df2.groupby("fecha").size().reset_index(name="n")
    daily["fecha"] = pd.to_datetime(daily["fecha"])
    # Últimas 8 semanas
    daily = daily.tail(56)
    fig, ax = plt.subplots(figsize=(7, 3.5))
    ax.fill_between(daily["fecha"], daily["n"], alpha=0.15, color=COLORS["primary"])
    ax.plot(daily["fecha"], daily["n"], color=COLORS["primary"], linewidth=1.5)
    _style_axes(ax, "Altas diarias (últimas 8 semanas)", ylabel="Tickets/día")
    import matplotlib.dates as mdates
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%d/%m"))
    ax.xaxis.set_major_locator(mdates.WeekdayLocator(byweekday=0))
    plt.setp(ax.xaxis.get_majorticklabels(), rotation=30, ha="right", fontsize=8)
    fig.tight_layout()
    return _fig_to_b64(fig)


def chart_calor_semana_hora(df: pd.DataFrame, semanas: int = 12) -> str:
    """Mapa de calor: media de tickets por día de la semana y hora (últimas `semanas` semanas)."""
    from matplotlib.colors import LinearSegmentedColormap

    fin = df["created_at"].max().normalize()
    ini = fin - pd.Timedelta(weeks=semanas)
    d = df[(df["created_at"] >= ini) & (df["created_at"] < fin)]
    horas = list(range(8, 22))
    tabla = (d.groupby([d["created_at"].dt.day_of_week, d["created_at"].dt.hour]).size()
             .unstack(fill_value=0).reindex(index=range(7), columns=horas, fill_value=0) / semanas)
    cmap = LinearSegmentedColormap.from_list("alimerka", ["#FFFFFF", "#FFF3B0", "#FECF07", "#E65100"])
    fig, ax = plt.subplots(figsize=(9, 3.6))
    im = ax.imshow(tabla.to_numpy(), cmap=cmap, aspect="auto")
    tope = tabla.to_numpy().max() or 1
    for i in range(7):
        for j, h in enumerate(horas):
            v = tabla.iat[i, j]
            ax.text(j, i, f"{v:.1f}", ha="center", va="center", fontsize=7.5,
                    color="#FFFFFF" if v > tope * 0.75 else COLORS["text"])
    ax.set_xticks(range(len(horas)), [f"{h}h" for h in horas])
    ax.set_yticks(range(7), ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"])
    ax.tick_params(length=0, colors=COLORS["text"], labelsize=8)
    for sp in ax.spines.values():
        sp.set_visible(False)
    cb = fig.colorbar(im, ax=ax, fraction=.025, pad=.02)
    cb.set_label("Tickets/hora (media)", fontsize=8)
    cb.ax.tick_params(labelsize=8)
    ax.set_title(f"Demanda por día y hora · últimas {semanas} semanas", color=COLORS["text"],
                 fontsize=11, fontweight="bold", loc="left")
    fig.tight_layout()
    return _fig_to_b64(fig)


# ---------------------------------------------------------------------------
# Punto de entrada
# ---------------------------------------------------------------------------

def run_notebook_analytics(db: Session) -> dict[str, str]:
    """Devuelve un dict {nombre: svg_string} con todas las gráficas."""
    df = load_dataframe(db)
    if df.empty:
        return {}
    return {
        "por_categoria": chart_por_categoria(df),
        "por_estado": chart_por_estado(df),
        "por_prioridad": chart_por_prioridad(df),
        "evolucion_diaria": chart_evolucion_diaria(df),
        "calor_semana_hora": chart_calor_semana_hora(df),
    }


# ---------------------------------------------------------------------------
# Hoy: resumen del día hasta este momento
# ---------------------------------------------------------------------------

SERVICIOS = ["TI", "Logistica", "Caja", "RRHH", "Mantenimiento"]
_DIAS_LARGOS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
_MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
          "septiembre", "octubre", "noviembre", "diciembre"]
SEMANAS_REFERENCIA = 4


def chart_hoy_servicio(hoy: pd.Series, habitual: pd.Series) -> str:
    """Barras horizontales: tickets de hoy por servicio frente a lo habitual a esta hora."""
    import numpy as np

    y = np.arange(len(SERVICIOS))
    fig, ax = plt.subplots(figsize=(6, 3.6))
    b_hoy = ax.barh(y - 0.19, hoy.values, height=0.38, color=COLORS["primary"], label="Hoy")
    ax.barh(y + 0.19, habitual.values, height=0.38, color="#C4C6D0",
            label=f"Habitual a esta hora (media {SEMANAS_REFERENCIA} semanas)")
    ax.bar_label(b_hoy, padding=3, fontsize=9, color=COLORS["text"])
    ax.set_yticks(y, SERVICIOS)
    ax.invert_yaxis()
    _style_axes(ax, "Tickets por servicio", xlabel="Tickets")
    from matplotlib.ticker import MaxNLocator
    ax.xaxis.set_major_locator(MaxNLocator(integer=True))
    ax.set_xlim(0, max(hoy.max(), habitual.max(), 1) * 1.15)
    ax.legend(frameon=False, fontsize=8, loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=2)
    fig.tight_layout()
    return _fig_to_b64(fig)


def resumen_hoy(db: Session) -> dict:
    """Tickets creados hoy hasta ahora y su comparación con el mismo día de la semana anterior."""
    df = load_dataframe(db)
    ahora = datetime.now(timezone.utc).replace(tzinfo=None)
    inicio = ahora.replace(hour=0, minute=0, second=0, microsecond=0)
    transcurrido = ahora - inicio
    hoy = df[(df["created_at"] >= inicio) & (df["created_at"] <= ahora)] if not df.empty else df

    # Referencia: el mismo día de la semana de las 4 semanas anteriores, hasta la misma hora
    refs = []
    for k in range(1, SEMANAS_REFERENCIA + 1):
        ini = inicio - pd.Timedelta(weeks=k)
        refs.append(df[(df["created_at"] >= ini) & (df["created_at"] <= ini + transcurrido)])
    ref = pd.concat(refs) if refs and not df.empty else df.iloc[0:0]
    esperado = len(ref) / SEMANAS_REFERENCIA
    total = len(hoy)

    estados = hoy["status"].value_counts() if total else pd.Series(dtype=int)
    prioridades = hoy["priority"].value_counts() if total else pd.Series(dtype=int)
    ultima_hora = int((hoy["created_at"] >= ahora - pd.Timedelta(hours=1)).sum()) if total else 0
    por_servicio = (hoy["category"].value_counts() if total else pd.Series(dtype=int)).reindex(SERVICIOS, fill_value=0)
    habitual = (ref["category"].value_counts() / SEMANAS_REFERENCIA).reindex(SERVICIOS, fill_value=0)

    servicios = []
    for s in SERVICIOS:
        h, e = int(por_servicio[s]), float(habitual[s])
        servicios.append({"servicio": s, "hoy": h, "habitual": e,
                          "variacion": (h / e - 1) * 100 if e >= 1 else None})

    charts = {}
    if total:
        charts = {
            "servicio": chart_hoy_servicio(por_servicio, habitual),
            "estado": chart_por_estado(hoy),
            "prioridad": chart_por_prioridad(hoy),
        }
    return {
        "fecha": f"{_DIAS_LARGOS[ahora.weekday()]} {ahora.day} de {_MESES[ahora.month - 1]} de {ahora.year}",
        "hora": f"{ahora:%H:%M}",
        # Plural: lunes…viernes no cambian; sábado y domingo añaden «s»
        "dia_semana": _DIAS_LARGOS[ahora.weekday()] + ("" if _DIAS_LARGOS[ahora.weekday()].endswith("s") else "s"),
        "total": total,
        "esperado": esperado,
        "variacion": (total / esperado - 1) * 100 if esperado >= 1 else None,
        "ultima_hora": ultima_hora,
        "abiertos": int(estados.get("abierto", 0)),
        "en_progreso": int(estados.get("en_progreso", 0)),
        "resueltos": int(estados.get("resuelto", 0) + estados.get("cerrado", 0)),
        "criticos": int(prioridades.get("critica", 0)),
        "altos": int(prioridades.get("alta", 0)),
        "servicios": servicios,
        "charts": charts,
    }
