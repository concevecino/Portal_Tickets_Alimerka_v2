"""Portal de Tickets Alimerka — punto de entrada."""
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.responses import RedirectResponse
import os
from contextlib import asynccontextmanager
from pathlib import Path

from src.database import Base, engine, ensure_columns
from src.models import User, Ticket  # noqa: F401 — registra los modelos en Base
from src.routers import auth, usuario, manager

# Crear tablas si no existen
Base.metadata.create_all(bind=engine)
ensure_columns()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Regenera el histórico sintético de dos años en cada arranque (SYNTHETIC_DATA=0 lo desactiva)
    if os.getenv("SYNTHETIC_DATA", "1") != "0":
        from scripts.seed_tickets import seed_tickets
        seed_tickets()
    # El asistente de decisiones usa scikit-learn: se importa ya, sin bloquear el arranque
    import threading
    from src.services.asistente import precalentar
    threading.Thread(target=precalentar, daemon=True).start()
    yield


app = FastAPI(title="Portal de Tickets Alimerka", docs_url=None, redoc_url=None, lifespan=lifespan)

# Estáticos
app.mount("/static", StaticFiles(directory=str(Path(__file__).parent / "src" / "static")), name="static")

# Routers
app.include_router(auth.router)
app.include_router(usuario.router)
app.include_router(manager.router)


@app.get("/")
def root():
    return RedirectResponse("/login")
