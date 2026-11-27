"""Lógica de tickets: numeración correlativa por año."""
from datetime import datetime, timezone
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.models.ticket import Ticket


def next_code(db: Session) -> str:
    year = datetime.now(timezone.utc).year
    last = db.scalar(
        select(func.max(Ticket.id)).where(Ticket.code.like(f"T{year}-%"))
    ) or 0
    n = db.scalar(select(func.count()).select_from(Ticket).where(Ticket.code.like(f"T{year}-%"))) + 1
    return f"T{year}-{n:04d}"
