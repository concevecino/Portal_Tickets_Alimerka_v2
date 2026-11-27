"""Asistente de decisiones (chatbot flotante del manager).

Funciona con reglas, sin ningún modelo de lenguaje externo ni conexión a Internet: interpreta la
pregunta por palabras clave y responde solo con cálculos del propio portal (tickets de la base de
datos, motor de predicción y analítica). Cada respuesta termina en una recomendación y cita de
dónde salen las cifras.

Contrato de la respuesta (lo pinta static/js/asistente.js como texto, nunca como HTML):
  {"titulo", "parrafos": [...], "decision", "fuente", "avisos": [...], "enlace": {"texto", "url"}}
"""
from __future__ import annotations

import math
import os
import re
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.models.ticket import Ticket, TicketPriority, TicketStatus
from src.services import forecast as fc
from src.services.campaigns import CAMPAIGNS

# Modelo de las respuestas rápidas: el de menor error medio en la validación con varios cortes
# y el más rápido (las respuestas deben llegar en uno o dos segundos).
MODELO_CHAT = "lineal"
CAPACIDAD_DEFECTO = float(os.getenv("ASISTENTE_CAPACIDAD", "12"))  # tickets por persona y día

PREGUNTAS_SUGERIDAS = [
    "¿Cuánta carga habrá en Navidad?",
    "¿Cuántas personas necesito en Black Friday?",
    "¿Qué tickets atiendo primero?",
    "¿Cómo va el backlog?",
    "¿Qué servicio debo reforzar?",
    "¿A qué horas hay más demanda?",
    "¿Qué campaña será más exigente?",
    "¿Qué modelo de predicción uso?",
]

ALIAS_CAMPANA = {
    "black_friday": ("black friday", "blackfriday", "viernes negro", "cyber monday"),
    "navidad": ("navidad", "navideno", "navidena", "christmas", "diciembre"),
    "rebajas_invierno": ("rebajas de invierno", "rebajas invierno", "enero", "febrero", "cuesta de enero"),
    "rebajas_verano": ("rebajas de verano", "rebajas verano", "verano", "julio", "agosto"),
    "proximos_30": ("proximos dias", "proximo mes", "proximas semanas", "este mes", "30 dias", "semana que viene"),
}

INTENCIONES: list[tuple[str, tuple[str, ...]]] = [
    ("ayuda", ("ayuda", "que puedes", "que sabes", "como funciona", "hola", "opciones")),
    ("modelo", ("modelo", "algoritmo", "fiable", "precision", "acierta", "error")),
    ("comparar", ("que campana", "cual campana", "mas exigente", "mas dura", "comparar campanas", "peor campana", "campanas")),
    ("personal", ("personal", "personas", "plantilla", "refuerzo", "reforzar personal", "contratar", "cuantos agentes",
                  "cuanta gente", "tecnicos", "capacidad", "equipo")),
    ("prioridad", ("primero", "priorizar", "prioridad", "urgente", "urgentes", "critico", "criticos", "atiendo", "atender")),
    ("backlog", ("backlog", "pendiente", "pendientes", "abiertos", "acumul", "atasco", "retraso", "como vamos", "como va")),
    ("servicio", ("servicio", "servicios", "categoria", "departamento", "area", "reforzar", "donde")),
    ("horas", ("hora", "horas", "franja", "turno", "turnos", "pico", "picos", "momento del dia", "cuando")),
    ("carga", ("carga", "cuantos tickets", "volumen", "demanda", "prevision", "prediccion", "habra", "esperar")),
]


def _normalizar(texto: str) -> str:
    sin_tildes = unicodedata.normalize("NFKD", texto.lower())
    return "".join(c for c in sin_tildes if not unicodedata.combining(c))


@dataclass
class Consulta:
    texto: str
    intencion: str
    campana: str | None
    capacidad: float | None


def interpretar(texto: str) -> Consulta:
    limpio = _normalizar(texto)
    campana = next((k for k, alias in ALIAS_CAMPANA.items() if any(a in limpio for a in alias)), None)
    intencion = next((i for i, claves in INTENCIONES if any(c in limpio for c in claves)), "")
    if not intencion:
        intencion = "carga" if campana else "ayuda"
    # Capacidad: "si cada persona atiende 15", "15 tickets por persona", "capacidad de 15"
    capacidad = None
    m = (re.search(r"(\d+(?:[.,]\d+)?)\s*(?:tickets?\s*)?(?:por|cada)\s*(?:persona|agente|tecnico)", limpio)
         or re.search(r"(?:capacidad|atiende|resuelve|resuelven)\D{0,20}(\d+(?:[.,]\d+)?)", limpio))
    if m:
        capacidad = float(m.group(1).replace(",", "."))
        if intencion not in ("personal",):
            intencion = "personal"
    return Consulta(texto=texto, intencion=intencion, campana=campana, capacidad=capacidad)


# ---------------------------------------------------------------------------
# Utilidades de formato y caché
# ---------------------------------------------------------------------------

def _n(v: float, dec: int = 0) -> str:
    return f"{v:,.{dec}f}".replace(",", "X").replace(".", ",").replace("X", ".")


_DIAS = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]
_PRIORIDAD = {"critica": "crítica", "alta": "alta", "media": "media", "baja": "baja"}


def _dia(d) -> str:
    """Fecha corta en español: «vie 27/11»."""
    return f"{_DIAS[d.weekday()]} {d:%d/%m}"


def _pct(v: float | None) -> str:
    return "—" if v is None else f"{v:+.0f} %"


def _resp(titulo: str, parrafos: list[str], decision: str = "", fuente: str = "",
          avisos: list[str] | None = None, enlace: tuple[str, str] | None = None) -> dict:
    r = {"titulo": titulo, "parrafos": parrafos, "decision": decision, "fuente": fuente, "avisos": avisos or []}
    if enlace:
        r["enlace"] = {"texto": enlace[0], "url": enlace[1]}
    return r


_CACHE: dict[tuple, object] = {}


def _huella(db: Session) -> tuple:
    """Cambia cuando cambian los tickets: invalida la caché de predicciones."""
    return tuple(db.execute(select(func.count(Ticket.id), func.max(Ticket.updated_at), func.max(Ticket.id))).one())


def _cacheado(db: Session, clave: tuple, calcular):
    k = (_huella(db), *clave)
    if k not in _CACHE:
        if len(_CACHE) > 64:
            _CACHE.clear()
        _CACHE[k] = calcular()
    return _CACHE[k]


def _serie(db: Session) -> tuple[pd.Series, object]:
    hoy = fc._today()
    return _cacheado(db, ("serie",), lambda: (fc.daily_series(db, hoy), hoy))


def _prediccion(db: Session, campana: str, modelo: str = MODELO_CHAT) -> fc.PredictionResult:
    serie, hoy = _serie(db)
    return _cacheado(db, ("pred", campana, modelo), lambda: fc.predict(serie, hoy, campana, modelo, "tabla"))


def _dia_normal(serie: pd.Series) -> float:
    """Media de tickets por día laborable en las últimas 8 semanas (referencia de 'día normal')."""
    ult = serie.tail(56)
    laborables = ult[ult.index.day_of_week < 6]
    return float(laborables.mean()) if len(laborables) else float(ult.mean())


def _tickets(db: Session) -> pd.DataFrame:
    def cargar():
        cols = [Ticket.code, Ticket.title, Ticket.category, Ticket.priority, Ticket.status, Ticket.created_at, Ticket.updated_at]
        df = pd.DataFrame(db.execute(select(*cols)).all(), columns=["code", "title", "category", "priority", "status", "created_at", "updated_at"])
        for c in ("category", "priority", "status"):
            df[c] = df[c].map(lambda v: v.value if hasattr(v, "value") else str(v))
        df["created_at"] = pd.to_datetime(df["created_at"])
        df["updated_at"] = pd.to_datetime(df["updated_at"])
        return df
    return _cacheado(db, ("tickets",), cargar)


def _ahora() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


# ---------------------------------------------------------------------------
# Respuestas por intención
# ---------------------------------------------------------------------------

def _carga(db: Session, campana: str) -> dict:
    r = _prediccion(db, campana)
    if r.status != "ok":
        return _resp("Sin datos suficientes", [r.message])
    serie, _ = _serie(db)
    t = r.totals
    normal = _dia_normal(serie)
    dias = [x for x in r.rows if x["pred"] is not None or x["real"] is not None]
    media_campana = t["closing"] / max(len(dias), 1)
    sobre_normal = (media_campana / normal - 1) * 100 if normal else None
    picos = sorted((x for x in r.rows if x["pred"] is not None), key=lambda x: x["pred"], reverse=True)[:3]
    nombre = CAMPAIGNS[campana]
    parrafos = [
        f"{nombre} ({r.start:%d/%m} – {r.end:%d/%m}): se esperan unos {_n(t['closing'])} tickets en total, "
        f"{_n(media_campana, 1)} al día de media.",
    ]
    if t["prev_total"]:
        parrafos.append(f"El año anterior fueron {_n(t['prev_total'])}: variación prevista {_pct(t['variation'])}.")
    if sobre_normal is not None:
        parrafos.append(f"Frente a un día laborable normal ({_n(normal, 1)} tickets) supone {_pct(sobre_normal)}.")
    if t["real_acc"]:
        parrafos.append(f"Ya van {_n(t['real_acc'])} tickets reales; quedan {_n(t['pred_rest'])} previstos en {t['days_left']} días.")
    if picos:
        parrafos.append("Días de más carga: " + ", ".join(f"{_dia(p['date'])} ({_n(p['pred'])})" for p in picos) + ".")
    dias_pico = ", ".join(_dia(p["date"]) for p in picos[:2])
    if sobre_normal is not None and sobre_normal >= 20:
        decision = (f"Planifica refuerzo para toda la campaña de {nombre}: la carga media sube un {sobre_normal:.0f} % "
                    f"sobre un día normal. Refuerza sobre todo {dias_pico}.")
    elif sobre_normal is not None and sobre_normal >= 8:
        decision = (f"Refuerzo moderado en {nombre}: la carga media sube un {sobre_normal:.0f} %. Basta con reforzar "
                    f"los días pico ({dias_pico}) y evitar vacaciones en esas fechas.")
    elif sobre_normal is not None and sobre_normal < -10:
        decision = f"{nombre} trae menos carga que un día normal: buen momento para vacaciones o formación."
    else:
        decision = f"Carga similar a la habitual en {nombre}: basta con la plantilla normal y vigilar los días pico."
    return _resp(f"Carga prevista · {nombre}", parrafos, decision,
                 f"Predicción con {fc.MODELS[MODELO_CHAT].split(' (')[0].lower()} sobre el historial hasta ayer; "
                 f"error medio en validación {_n(r.validation['model']['mae'], 1)} tickets/día.",
                 enlace=("Ver la predicción completa", f"/manager/analitica/predicciones?campana={campana}&modelo=ensemble&representacion=lineas"))


def _personal(db: Session, campana: str, capacidad: float | None) -> dict:
    r = _prediccion(db, campana)
    if r.status != "ok":
        return _resp("Sin datos suficientes", [r.message])
    serie, _ = _serie(db)
    cap = capacidad or CAPACIDAD_DEFECTO
    normal = _dia_normal(serie)
    base = math.ceil(normal / cap)
    futuros = [x for x in r.rows if x["pred"] is not None]
    if not futuros:
        return _resp("Campaña terminada", [f"{CAMPAIGNS[campana]} ya ha pasado este año."])
    necesidades = [(x["date"], x["pred"], math.ceil(x["pred"] / cap)) for x in futuros]
    maximo = max(n for _, _, n in necesidades)
    dias_refuerzo = [(d, p, n) for d, p, n in necesidades if n > base]
    nombre = CAMPAIGNS[campana]
    parrafos = [
        f"Con una capacidad de {_n(cap, 1)} tickets por persona y día, un día normal ({_n(normal, 1)} tickets) "
        f"necesita {base} persona{'s' if base != 1 else ''}.",
        f"En {nombre} ({r.start:%d/%m} – {r.end:%d/%m}) el día de más carga necesita {maximo} "
        f"(+{maximo - base} sobre lo normal).",
    ]
    if dias_refuerzo:
        detalle = ", ".join(f"{_dia(d)}: {n}" for d, _, n in dias_refuerzo[:8])
        cierre = "…" if len(dias_refuerzo) > 8 else "."
        parrafos.append(f"Días con refuerzo ({len(dias_refuerzo)} de {len(necesidades)}): {detalle}{cierre}")
        extra_max = maximo - base
        picos = [d for d, _, n in dias_refuerzo if n == maximo]
        decision = (f"Programa {maximo} personas (+{extra_max}) {('el ' + _dia(picos[0])) if len(picos) == 1 else f'en {len(picos)} días pico'}")
        if len(dias_refuerzo) > len(picos):
            decision += f" y refuerzo parcial en otros {len(dias_refuerzo) - len(picos)} días marcados"
        decision += f"; el resto de días basta la plantilla de {base}."
    else:
        decision = f"No hace falta refuerzo en {nombre}: la plantilla de {base} cubre todos los días previstos."
    avisos = [] if capacidad else [f"Supuesto: {_n(cap)} tickets por persona y día. Puedes cambiarlo, p. ej. «personal en {nombre} si cada persona atiende 15»."]
    return _resp(f"Personal necesario · {nombre}", parrafos, decision,
                 "Predicción diaria de la campaña dividida por la capacidad por persona (redondeo hacia arriba).",
                 avisos, ("Ver la predicción día a día", f"/manager/analitica/predicciones?campana={campana}&modelo=ensemble&representacion=calor"))


def _prioridad(db: Session) -> dict:
    df = _tickets(db)
    pend = df[df["status"].isin(["abierto", "en_progreso"])].copy()
    if pend.empty:
        return _resp("Nada pendiente", ["No hay tickets abiertos ni en progreso."], "Sin acciones urgentes.")
    ahora = _ahora()
    pend["horas"] = (ahora - pend["created_at"]).dt.total_seconds() / 3600
    orden = {"critica": 0, "alta": 1, "media": 2, "baja": 3}
    sla = {"critica": 6, "alta": 24, "media": 72, "baja": 160}  # horas objetivo (mismas que el generador)
    pend["orden"] = pend["priority"].map(orden)
    pend["fuera_plazo"] = pend["horas"] > pend["priority"].map(sla)
    criticos = pend[pend["priority"] == "critica"]
    altos = pend[pend["priority"] == "alta"]
    top = pend.sort_values(["orden", "horas"], ascending=[True, False]).head(5)
    fuera = int(pend["fuera_plazo"].sum())
    parrafos = [
        f"Pendientes: {len(pend)} ({len(criticos)} críticos, {len(altos)} de prioridad alta); "
        f"{fuera} superan su tiempo objetivo.",
        "Orden recomendado: " + "; ".join(
            f"{r.code} ({_PRIORIDAD[r.priority]}, {r.category}, {_n(r.horas / 24, 1)} días)" for r in top.itertuples()) + ".",
    ]
    if len(criticos):
        decision = f"Atiende ya los {len(criticos)} críticos empezando por {top.iloc[0]['code']}; después los altos más antiguos."
    elif fuera:
        decision = f"No hay críticos: ataca los {fuera} tickets fuera de plazo, de mayor a menor prioridad."
    else:
        decision = "Todo dentro de plazo: sigue el orden por prioridad y antigüedad."
    return _resp("Qué atender primero", parrafos, decision,
                 "Tickets abiertos y en progreso; tiempos objetivo: crítica 6 h, alta 24 h, media 72 h, baja 160 h.",
                 enlace=("Abrir la bandeja", "/manager"))


def _backlog(db: Session) -> dict:
    df = _tickets(db)
    ahora = _ahora()
    pend = df[df["status"].isin(["abierto", "en_progreso"])]
    hace7, hace14 = ahora - timedelta(days=7), ahora - timedelta(days=14)
    creados = int((df["created_at"] >= hace7).sum())
    creados_ant = int(((df["created_at"] >= hace14) & (df["created_at"] < hace7)).sum())
    resueltos = int((df["status"].isin(["resuelto", "cerrado"]) & (df["updated_at"] >= hace7)).sum())
    edad = ((ahora - pend["created_at"]).dt.total_seconds() / 86400) if len(pend) else pd.Series(dtype=float)
    neto = creados - resueltos
    parrafos = [
        f"Pendientes ahora: {len(pend)} ({int((pend['status'] == 'abierto').sum())} abiertos, "
        f"{int((pend['status'] == 'en_progreso').sum())} en progreso).",
        f"Últimos 7 días: {creados} creados y {resueltos} resueltos (saldo {neto:+d}). "
        f"La entrada cambia un {_pct((creados / creados_ant - 1) * 100 if creados_ant else None)} frente a la semana anterior.",
    ]
    if len(edad):
        parrafos.append(f"Antigüedad de lo pendiente: mediana {_n(edad.median(), 1)} días; {int((edad > 7).sum())} llevan más de una semana.")
    if neto > max(10, 0.1 * creados):
        decision = "El backlog crece: entra más de lo que se resuelve. Refuerza la resolución o revisa los tickets estancados."
    elif len(edad) and (edad > 14).sum() > 5:
        decision = f"Hay {int((edad > 14).sum())} tickets con más de dos semanas: dedica una sesión a cerrarlos o reasignarlos."
    else:
        decision = "Backlog bajo control: se resuelve al ritmo que entra."
    return _resp("Estado del backlog", parrafos, decision, "Tickets de la base de datos del portal.",
                 enlace=("Abrir la bandeja", "/manager"))


def _servicio(db: Session) -> dict:
    df = _tickets(db)
    ahora = _ahora()
    ult = df[df["created_at"] >= ahora - timedelta(days=30)]
    ant = df[(df["created_at"] >= ahora - timedelta(days=60)) & (df["created_at"] < ahora - timedelta(days=30))]
    pend = df[df["status"].isin(["abierto", "en_progreso"])]
    filas = []
    for cat in sorted(df["category"].unique()):
        a, b = int((ult["category"] == cat).sum()), int((ant["category"] == cat).sum())
        graves = int(((ult["category"] == cat) & ult["priority"].isin(["alta", "critica"])).sum())
        filas.append({"cat": cat, "n": a, "var": (a / b - 1) * 100 if b else None, "graves": graves,
                      "pend": int((pend["category"] == cat).sum())})
    # Puntuación: volumen + crecimiento + pendientes (lo que más presión pone)
    for f in filas:
        f["score"] = f["n"] * (1 + max(f["var"] or 0, 0) / 100) + 3 * f["pend"]
    filas.sort(key=lambda f: f["score"], reverse=True)
    parrafos = ["Últimos 30 días por servicio: " + "; ".join(
        f"{f['cat']} {f['n']} ({_pct(f['var'])}, {f['graves']} altos/críticos, {f['pend']} pendientes)" for f in filas) + "."]
    crece = [f for f in filas if (f["var"] or 0) > 15]
    top = filas[0]
    decision = f"Refuerza {top['cat']}: es el servicio con más presión (volumen, crecimiento y pendientes)."
    if crece and crece[0]["cat"] != top["cat"]:
        decision += f" Vigila también {crece[0]['cat']}, que crece un {crece[0]['var']:.0f} %."
    return _resp("Qué servicio reforzar", parrafos, decision,
                 "Tickets creados en los últimos 30 días frente a los 30 anteriores y pendientes actuales.",
                 enlace=("Ver el resumen de analítica", "/manager/analitica"))


def _horas(db: Session) -> dict:
    df = _tickets(db)
    fin = df["created_at"].max().normalize()
    d = df[(df["created_at"] >= fin - pd.Timedelta(weeks=12)) & (df["created_at"] < fin)]
    tabla = d.groupby([d["created_at"].dt.day_of_week, d["created_at"].dt.hour]).size() / 12
    dias = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
    top = tabla.sort_values(ascending=False).head(4)
    por_hora = d.groupby(d["created_at"].dt.hour).size() / (12 * 7)
    manana = por_hora[(por_hora.index >= 8) & (por_hora.index < 15)].sum()
    tarde = por_hora[(por_hora.index >= 15) & (por_hora.index < 22)].sum()
    por_dia = d.groupby(d["created_at"].dt.day_of_week).size() / 12
    parrafos = [
        "Franjas de más demanda (media semanal): " + "; ".join(
            f"{dias[dw]} {h}:00 ({_n(v, 1)} tickets)" for (dw, h), v in top.items()) + ".",
        f"Reparto del día: mañana (8–15 h) {manana / (manana + tarde) * 100:.0f} %, tarde (15–22 h) {tarde / (manana + tarde) * 100:.0f} %.",
        f"Día más cargado: {dias[int(por_dia.idxmax())]} ({por_dia.max():.0f} tickets); más tranquilo: {dias[int(por_dia.idxmin())]} ({por_dia.min():.0f}).",
    ]
    decision = (f"Concentra el turno de mañana (sobre todo {dias[int(top.index[0][0])]} de {top.index[0][1]}:00 a "
                f"{top.index[0][1] + 2}:00) y deja la tarde con equipo mínimo; usa el {dias[int(por_dia.idxmin())]} para tareas internas.")
    return _resp("Horas y turnos", parrafos, decision, "Tickets creados en las últimas 12 semanas por día y hora.",
                 enlace=("Ver el mapa de calor", "/manager/analitica"))


def _comparar(db: Session) -> dict:
    serie, _ = _serie(db)
    normal = _dia_normal(serie)
    filas = []
    for clave, nombre in CAMPAIGNS.items():
        if clave == "proximos_30":
            continue
        r = _prediccion(db, clave)
        if r.status != "ok":
            continue
        media = r.totals["closing"] / max(r.totals["days"], 1)
        filas.append((nombre, r, media, (media / normal - 1) * 100 if normal else 0))
    if not filas:
        return _resp("Sin datos suficientes", ["No hay historial suficiente para comparar campañas."])
    filas.sort(key=lambda f: f[3], reverse=True)
    parrafos = ["Carga media diaria prevista frente a un día laborable normal: " + "; ".join(
        f"{n} {_n(m, 1)}/día ({_pct(v)}, {r.start:%d/%m/%Y})" for n, r, m, v in filas) + "."]
    n0, r0, _, v0 = filas[0]
    decision = (f"{n0} es la campaña más exigente ({_pct(v0)} sobre lo normal): reserva ahí el mayor refuerzo y evita "
                f"vacaciones entre el {r0.start:%d/%m} y el {r0.end:%d/%m}.")
    return _resp("Campañas más exigentes", parrafos, decision,
                 f"Predicciones de cada campaña con {fc.MODELS[MODELO_CHAT].split(' (')[0].lower()}.",
                 enlace=("Comparar en Predicciones", "/manager/analitica/predicciones"))


def _modelo(db: Session) -> dict:
    serie, hoy = _serie(db)

    def comparar():
        out = []
        for clave, nombre in fc.MODELS.items():
            r = fc.predict(serie, hoy, "proximos_30", clave, "tabla")
            if r.status == "ok":
                out.append((clave, nombre, r.validation["model"]["mae"], r.confusion["accuracy"]))
        return out

    filas = sorted(_cacheado(db, ("modelos",), comparar), key=lambda f: f[2])
    if not filas:
        return _resp("Sin datos suficientes", ["No hay historial suficiente para validar modelos."])
    base = next((f for f in filas if f[0] == "ingenuo"), None)
    parrafos = ["Error medio (MAE) y acierto por nivel en los últimos 90 días: " + "; ".join(
        f"{n.split(' (')[0]} {_n(mae, 2)} ({acc * 100:.0f} %)" for _, n, mae, acc in filas) + "."]
    mejor = filas[0]
    if base and mejor[0] != "ingenuo":
        parrafos.append(f"El mejor reduce el error un {(1 - mejor[2] / base[2]) * 100:.0f} % frente al baseline ingenuo.")
    decision = (f"Usa {mejor[1].split(' (')[0]} para planificar; si buscas estabilidad entre campañas, el ensemble "
                "promedia tres modelos y suele quedar entre los mejores.")
    return _resp("Qué modelo usar", parrafos, decision, "Validación fuera de muestra de los últimos 90 días (tarda unos segundos la primera vez).",
                 enlace=("Abrir Predicciones", "/manager/analitica/predicciones"))


def _ayuda() -> dict:
    return _resp("Asistente de decisiones", [
        "Respondo con los datos y modelos del portal. Puedes preguntarme por:",
        "· Carga prevista de una campaña (Navidad, Black Friday, rebajas, próximos 30 días).",
        "· Personal necesario (indica la capacidad: «si cada persona atiende 15»).",
        "· Qué tickets atender primero y cómo va el backlog.",
        "· Qué servicio reforzar, horas pico y turnos.",
        "· Qué campaña será más exigente y qué modelo de predicción usar.",
    ], "Elige una de las preguntas sugeridas o escribe la tuya.", "Reglas sobre los datos del portal; sin servicios externos.")


def precalentar() -> None:
    """Carga scikit-learn en segundo plano al arrancar: la primera pregunta no espera la importación."""
    try:
        import sklearn.ensemble  # noqa: F401
        import sklearn.linear_model  # noqa: F401
    except ImportError:
        pass


def responder(db: Session, texto: str) -> dict:
    texto = (texto or "").strip()[:300]
    if not texto:
        return _ayuda()
    c = interpretar(texto)
    campana = c.campana or "proximos_30"
    if c.intencion == "personal":
        return _personal(db, campana, c.capacidad)
    if c.intencion == "carga":
        return _carga(db, campana)
    if c.intencion == "prioridad":
        return _prioridad(db)
    if c.intencion == "backlog":
        return _backlog(db)
    if c.intencion == "servicio":
        return _servicio(db)
    if c.intencion == "horas":
        return _horas(db)
    if c.intencion == "comparar":
        return _comparar(db)
    if c.intencion == "modelo":
        return _modelo(db)
    r = _ayuda()
    r["avisos"] = [f"No he entendido «{texto}». Prueba con alguna de las preguntas sugeridas."]
    return r
