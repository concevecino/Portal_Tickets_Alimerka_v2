"""Espacio del usuario: ver mis tickets y crear uno nuevo."""
from pathlib import Path

from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.database import get_db
from src.models.ticket import Ticket, TicketCategory, TicketPriority, TicketStatus
from src.models.user import User
from src.security import require_user

router = APIRouter(prefix="/usuario")
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parents[1] / "templates"))


@router.get("", response_class=HTMLResponse)
def mis_tickets(request: Request, user: User = Depends(require_user), db: Session = Depends(get_db)):
    tickets = db.scalars(
        select(Ticket).where(Ticket.created_by == user.id).order_by(Ticket.created_at.desc())
    ).all()
    return templates.TemplateResponse(request, "usuario/lista.html", {"user": user, "tickets": tickets})


@router.get("/tickets/nuevo", response_class=HTMLResponse)
def nuevo_form(request: Request, user: User = Depends(require_user)):
    return templates.TemplateResponse(request, "usuario/nuevo.html", {
        "user": user,
        "categories": list(TicketCategory),
        "priorities": list(TicketPriority),
    })


@router.post("/tickets/nuevo")
def crear_ticket(
    request: Request,
    title: str = Form(...),
    description: str = Form(""),
    category: str = Form(...),
    priority: str = Form("media"),
    user: User = Depends(require_user),
    db: Session = Depends(get_db),
):
    from src.services.ticket_service import next_code
    ticket = Ticket(
        code=next_code(db),
        title=title[:200],
        description=description,
        category=TicketCategory(category),
        priority=TicketPriority(priority),
        status=TicketStatus.ABIERTO,
        created_by=user.id,
    )
    db.add(ticket)
    db.commit()
    return RedirectResponse("/usuario", status_code=status.HTTP_303_SEE_OTHER)
