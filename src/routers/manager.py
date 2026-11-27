"""Espacio del manager: bandeja de tickets + analítica del notebook."""
from pathlib import Path

from fastapi import APIRouter, Depends, Form, Query, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.database import get_db
from src.models.ticket import Ticket, TicketStatus
from src.models.user import User
from src.security import require_manager

router = APIRouter(prefix="/manager")
LIMITE_BANDEJA = 300  # tickets más recientes que se muestran en la bandeja
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parents[1] / "templates"))


@router.get("", response_class=HTMLResponse)
def bandeja(request: Request, user: User = Depends(require_manager), db: Session = Depends(get_db)):
    # Contadores en SQL: la tabla puede tener decenas de miles de tickets
    por_estado = dict(db.execute(select(Ticket.status, func.count()).group_by(Ticket.status)).all())
    stats = {
        "total": sum(por_estado.values()),
        "abiertos": por_estado.get(TicketStatus.ABIERTO, 0),
        "en_progreso": por_estado.get(TicketStatus.EN_PROGRESO, 0),
        "cerrados": por_estado.get(TicketStatus.RESUELTO, 0) + por_estado.get(TicketStatus.CERRADO, 0),
    }
    tickets = db.scalars(select(Ticket).order_by(Ticket.created_at.desc()).limit(LIMITE_BANDEJA)).all()
    return templates.TemplateResponse(request, "manager/bandeja.html", {
        "user": user, "tickets": tickets, "stats": stats, "limite": LIMITE_BANDEJA,
    })


@router.post("/tickets/{ticket_id}/estado")
def cambiar_estado(
    ticket_id: int,
    nuevo_estado: str = Form(...),
    user: User = Depends(require_manager),
    db: Session = Depends(get_db),
):
    ticket = db.get(Ticket, ticket_id)
    if ticket:
        ticket.status = TicketStatus(nuevo_estado)
        db.commit()
    return RedirectResponse("/manager", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/analitica", response_class=HTMLResponse)
def analitica(request: Request, user: User = Depends(require_manager), db: Session = Depends(get_db)):
    """Ejecuta el notebook y muestra las gráficas embebidas."""
    from src.services.analytics import run_notebook_analytics
    charts = run_notebook_analytics(db)
    return templates.TemplateResponse(request, "manager/analitica.html", {
        "user": user, "charts": charts, "active_page": "resumen",
    })


@router.get("/analitica/hoy", response_class=HTMLResponse)
def analitica_hoy(request: Request, user: User = Depends(require_manager), db: Session = Depends(get_db)):
    """Resumen de hoy hasta este momento: servicio, estado y prioridad."""
    from src.services.analytics import resumen_hoy
    return templates.TemplateResponse(request, "manager/hoy.html", {
        "user": user, "active_page": "hoy", "r": resumen_hoy(db),
    })


@router.get("/analitica/predicciones", response_class=HTMLResponse)
def predicciones(
    request: Request,
    campana: str | None = Query(None),
    modelo: str | None = Query(None),
    representacion: str | None = Query(None),
    user: User = Depends(require_manager),
    db: Session = Depends(get_db),
):
    """Predicción de demanda por campaña con el motor del notebook de Colab."""
    from src.services.campaigns import CAMPAIGNS
    from src.services import forecast as fc

    generar = campana is not None  # solo se entrena al pulsar «Generar predicción»
    campana = campana if campana in CAMPAIGNS else fc.DEFAULT_CAMPAIGN
    modelo = modelo if modelo in fc.MODELS else fc.DEFAULT_MODEL
    representacion = representacion if representacion in fc.REPRESENTATIONS else fc.DEFAULT_REPRESENTATION
    result = fc.run_prediction(db, campana, modelo, representacion) if generar else None
    return templates.TemplateResponse(request, "manager/predicciones.html", {
        "user": user, "active_page": "predicciones", "result": result,
        "campaigns": CAMPAIGNS, "models": fc.MODELS, "representations": fc.REPRESENTATIONS,
        "sel": {"campana": campana, "modelo": modelo, "representacion": representacion},
    })


@router.get("/analitica/predicciones/notebook.ipynb")
def descargar_notebook(
    campana: str | None = Query(None),
    modelo: str | None = Query(None),
    representacion: str | None = Query(None),
    user: User = Depends(require_manager),
):
    """Notebook de Colab con el mismo motor y la configuración elegida en pantalla."""
    from fastapi.responses import Response
    from src.services.campaigns import CAMPAIGNS
    from src.services import forecast as fc
    from src.services.notebook import notebook_json

    contenido = notebook_json(
        campana=campana if campana in CAMPAIGNS else fc.DEFAULT_CAMPAIGN,
        modelo=modelo if modelo in fc.MODELS else fc.DEFAULT_MODEL,
        representacion=representacion if representacion in fc.REPRESENTATIONS else fc.DEFAULT_REPRESENTATION,
    )
    return Response(contenido, media_type="application/x-ipynb+json", headers={
        "Content-Disposition": 'attachment; filename="prediccion_campanas.ipynb"',
    })


@router.get("/analitica/predicciones/serie.csv")
def descargar_serie(user: User = Depends(require_manager), db: Session = Depends(get_db)):
    """Serie diaria de tickets hasta ayer (entrada del notebook con FUENTE = "csv")."""
    from datetime import datetime, timezone
    from fastapi.responses import Response
    from src.services.forecast import daily_series

    serie = daily_series(db, datetime.now(timezone.utc).date())
    filas = ["fecha,tickets"] + [f"{d:%Y-%m-%d},{int(n)}" for d, n in serie.items()]
    return Response("\n".join(filas) + "\n", media_type="text/csv", headers={
        "Content-Disposition": 'attachment; filename="serie_diaria.csv"',
    })


@router.get("/analitica/predicciones/ejecutable.py")
def descargar_ejecutable(
    campana: str | None = Query(None),
    modelo: str | None = Query(None),
    representacion: str | None = Query(None),
    user: User = Depends(require_manager),
):
    """Ejecutable del notebook (Python) con la configuración elegida como valores por defecto."""
    from fastapi.responses import Response
    from src.services.campaigns import CAMPAIGNS
    from src.services import forecast as fc
    from src.services.notebook import build_script

    contenido = build_script(
        campana=campana if campana in CAMPAIGNS else fc.DEFAULT_CAMPAIGN,
        modelo=modelo if modelo in fc.MODELS else fc.DEFAULT_MODEL,
        representacion=representacion if representacion in fc.REPRESENTATIONS else fc.DEFAULT_REPRESENTATION,
    )
    return Response(contenido, media_type="text/x-python; charset=utf-8", headers={
        "Content-Disposition": 'attachment; filename="prediccion_campanas.py"',
    })


@router.get("/asistente/api")
def asistente_api(
    pregunta: str | None = Query(None, max_length=300),
    user: User = Depends(require_manager),
    db: Session = Depends(get_db),
):
    """Chatbot de decisiones: sin pregunta devuelve las sugerencias; con pregunta, la respuesta."""
    from fastapi.responses import JSONResponse
    from src.services.asistente import PREGUNTAS_SUGERIDAS, responder

    if not pregunta or not pregunta.strip():
        return JSONResponse({"preguntas": PREGUNTAS_SUGERIDAS})
    return JSONResponse(responder(db, pregunta))
