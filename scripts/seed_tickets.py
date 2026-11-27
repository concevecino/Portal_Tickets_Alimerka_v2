"""Genera un volumen grande de tickets sintéticos de los últimos dos años.

Se ejecuta en cada arranque de la aplicación (ver main.py): borra los tickets
existentes y crea un histórico nuevo. Configurable por entorno:

  SYNTHETIC_DATA=0          desactiva la generación en el arranque
  SYNTHETIC_DAYS=730        días hacia atrás (por defecto, dos años)
  SYNTHETIC_PER_DAY=25      media de tickets por día laborable
  SYNTHETIC_SEED=123        semilla fija para datos reproducibles (opcional)

Uso manual:  python -m scripts.seed_tickets
"""
from __future__ import annotations

import math
import os
import random
import secrets
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import delete, insert, select

from src.database import Base, SessionLocal, engine
from src.models.ticket import Ticket, TicketCategory, TicketPriority, TicketStatus
from src.models.user import User, UserRole
from src.security import hash_password
from src.services.campaigns import expected_volume
from scripts.seed_users import seed_users

# ---------------------------------------------------------------------------
# Catálogo ficticio
# ---------------------------------------------------------------------------

TIENDAS = [
    "Oviedo Centro", "Gijón Calzada", "Avilés", "Mieres", "Langreo", "Pola de Siero",
    "Llanes", "Cangas de Onís", "León Eras", "Ponferrada", "Astorga", "Luarca",
    "Navia", "Grado", "Villaviciosa", "Ribadesella", "Lugones", "La Felguera",
    "Gijón Pumarín", "Oviedo Buenavista", "Benavente", "Zamora", "Valladolid Parquesol",
    "Salamanca", "Laviana",
]

TITULOS = {
    TicketCategory.TI: [
        "TPV no arranca", "Impresora de etiquetas sin conexión", "Fallo de red en tienda",
        "PDA no sincroniza", "Báscula no envía precios", "Error al acceder al portal",
        "Ordenador de oficina muy lento", "Escáner de códigos no lee", "Wifi de almacén caído",
        "Pantalla de cartelería apagada",
    ],
    TicketCategory.LOGISTICA: [
        "Pedido incompleto", "Retraso en la entrega", "Palé dañado en recepción",
        "Producto refrigerado fuera de temperatura", "Error en albarán", "Falta de stock en lineal",
        "Devolución pendiente de recoger", "Camión sin franja asignada",
    ],
    TicketCategory.CAJA: [
        "Descuadre de caja", "Datáfono rechaza tarjetas", "Cajón portamonedas bloqueado",
        "Error en devolución de ticket", "Promoción no aplicada en caja", "Impresora de tickets atascada",
        "Cambio insuficiente", "Vale de descuento no válido",
    ],
    TicketCategory.RRHH: [
        "Consulta de nómina", "Solicitud de vacaciones", "Cambio de turno",
        "Alta de nuevo empleado", "Fichaje no registrado", "Solicitud de formación",
        "Baja médica", "Certificado de empresa",
    ],
    TicketCategory.MANTENIMIENTO: [
        "Cámara frigorífica con alarma", "Fuga de agua en almacén", "Puerta automática averiada",
        "Iluminación fundida en sala", "Climatización no funciona", "Mueble refrigerado con hielo",
        "Persiana de entrada atascada", "Goteras en cubierta", "Carro elevador averiado",
    ],
}

# Reparto relativo de categorías y prioridades
PESO_CATEGORIA = {
    TicketCategory.TI: 0.30, TicketCategory.LOGISTICA: 0.22, TicketCategory.CAJA: 0.20,
    TicketCategory.MANTENIMIENTO: 0.18, TicketCategory.RRHH: 0.10,
}
PESO_PRIORIDAD = {
    TicketPriority.BAJA: 0.30, TicketPriority.MEDIA: 0.42,
    TicketPriority.ALTA: 0.21, TicketPriority.CRITICA: 0.07,
}
# Horas medias de resolución por prioridad
HORAS_RESOLUCION = {
    TicketPriority.CRITICA: 6, TicketPriority.ALTA: 24,
    TicketPriority.MEDIA: 72, TicketPriority.BAJA: 160,
}
N_EMPLEADOS = 40


def _empleados_sinteticos(db) -> list[int]:
    """Crea (una sola vez) cuentas de empleados de tienda que firman los tickets."""
    existentes = db.scalars(
        select(User.id).where(User.email.like("empleado%@sintetico.alimerka.es"))
    ).all()
    if len(existentes) >= N_EMPLEADOS:
        for u in db.scalars(select(User).where(User.email.like("empleado%@sintetico.alimerka.es"), User.store.is_(None))):
            u.store = u.full_name.split(" · ", 1)[-1]
        db.commit()
        return list(existentes)
    # Contraseña aleatoria no comunicada: son cuentas solo para dar autoría a los tickets.
    hashed = hash_password(secrets.token_urlsafe(24))
    for i in range(len(existentes) + 1, N_EMPLEADOS + 1):
        tienda = TIENDAS[(i - 1) % len(TIENDAS)]
        db.add(User(
            email=f"empleado{i:02d}@sintetico.alimerka.es",
            full_name=f"Empleado {i:02d} · {tienda}",
            hashed_password=hashed,
            role=UserRole.USER,
            store=tienda,
        ))
    db.commit()
    return list(db.scalars(
        select(User.id).where(User.email.like("empleado%@sintetico.alimerka.es"))
    ).all())


def _volumen_dia(dia: datetime, inicio: datetime, total_dias: int, media: float, rnd: random.Random) -> int:
    # Semana, tendencia (+50 % en el periodo), Black Friday, Navidad, rebajas y festivos
    lam = expected_volume(dia.date(), (dia - inicio).days / max(total_dias, 1), media)
    # Aproximación normal a Poisson (rápida para lam grande)
    return max(0, int(round(rnd.gauss(lam, math.sqrt(lam)))))


def _estado(edad_h: float, horas_res: float, rnd: random.Random) -> tuple[TicketStatus, float | None]:
    """Devuelve el estado y las horas hasta la última actualización."""
    duracion = rnd.expovariate(1 / horas_res)
    estancado = edad_h < 24 * 60 and rnd.random() < 0.08  # backlog de los dos últimos meses
    if duracion < edad_h and not estancado:
        cerrado = edad_h - duracion > 72 and rnd.random() < 0.8
        return (TicketStatus.CERRADO if cerrado else TicketStatus.RESUELTO), duracion
    if rnd.random() < 0.55:
        return TicketStatus.EN_PROGRESO, rnd.uniform(0, edad_h)
    return TicketStatus.ABIERTO, None


def seed_tickets(dias: int | None = None, por_dia: float | None = None, seed: int | None = None) -> int:
    dias = dias or int(os.getenv("SYNTHETIC_DAYS", "730"))
    por_dia = por_dia or float(os.getenv("SYNTHETIC_PER_DAY", "25"))
    if seed is None and os.getenv("SYNTHETIC_SEED"):
        seed = int(os.getenv("SYNTHETIC_SEED"))
    rnd = random.Random(seed)

    t0 = time.perf_counter()
    Base.metadata.create_all(bind=engine)
    seed_users()

    ahora = datetime.now(timezone.utc).replace(tzinfo=None, microsecond=0)
    inicio = (ahora - timedelta(days=dias)).replace(hour=0, minute=0, second=0)

    with SessionLocal() as db:
        empleados = _empleados_sinteticos(db)
        demo_user = db.scalar(select(User.id).where(User.email == "usuario@alimerka.es"))
        managers = db.scalars(select(User.id).where(User.role == UserRole.MANAGER)).all()
        autores = empleados + ([demo_user] * 3 if demo_user else [])

        cats, pcat = zip(*PESO_CATEGORIA.items())
        prios, pprio = zip(*PESO_PRIORIDAD.items())

        filas: list[dict] = []
        for d in range(dias + 1):
            dia = inicio + timedelta(days=d)
            for _ in range(_volumen_dia(dia, inicio, dias, por_dia, rnd)):
                # Horario de tienda: 8:00–22:00 con pico a media mañana
                hora = rnd.gauss(12.5, 3.2)
                while not 8 <= hora < 22:  # se repite el sorteo: recortar acumularía tickets a las 8:00
                    hora = rnd.gauss(12.5, 3.2)
                creado = dia + timedelta(hours=hora, seconds=rnd.randint(0, 59))
                if creado >= ahora:
                    continue
                cat = rnd.choices(cats, pcat)[0]
                prio = rnd.choices(prios, pprio)[0]
                edad_h = (ahora - creado).total_seconds() / 3600
                estado, horas_upd = _estado(edad_h, HORAS_RESOLUCION[prio], rnd)
                actualizado = creado + timedelta(hours=horas_upd) if horas_upd else creado
                tienda = rnd.choice(TIENDAS)
                titulo = rnd.choice(TITULOS[cat])
                filas.append({
                    "title": f"{titulo} · {tienda}",
                    "description": f"[Sintético] {titulo} en la tienda de {tienda}. Prioridad {prio.value}.",
                    "category": cat,
                    "priority": prio,
                    "status": estado,
                    "created_by": rnd.choice(autores),
                    "assigned_to": rnd.choice(managers) if managers and estado != TicketStatus.ABIERTO else None,
                    "created_at": creado,
                    "updated_at": actualizado,
                })

        # Numeración correlativa por año, en orden cronológico (igual que next_code)
        filas.sort(key=lambda f: f["created_at"])
        contador: dict[int, int] = {}
        for f in filas:
            y = f["created_at"].year
            contador[y] = contador.get(y, 0) + 1
            f["code"] = f"T{y}-{contador[y]:04d}"

        db.execute(delete(Ticket))
        for i in range(0, len(filas), 5000):
            db.execute(insert(Ticket), filas[i:i + 5000])
        db.commit()

    print(f"Datos sintéticos: {len(filas)} tickets ({dias} días) en {time.perf_counter() - t0:.1f}s")
    return len(filas)


if __name__ == "__main__":
    seed_tickets()
