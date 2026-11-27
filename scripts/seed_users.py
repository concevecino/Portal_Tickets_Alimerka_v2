"""Crea las cuentas iniciales de demo si no existen."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.database import Base, SessionLocal, engine, ensure_columns
from src.models.user import User, UserRole
from src.security import hash_password
from sqlalchemy import select


def seed_users():
    Base.metadata.create_all(bind=engine)
    ensure_columns()
    cuentas = [
        {"email": "manager@alimerka.es", "full_name": "Ana García (Manager)", "password": "manager123", "role": UserRole.MANAGER, "store": "Oviedo Centro"},
        {"email": "usuario@alimerka.es", "full_name": "Carlos López (Usuario)", "password": "usuario123", "role": UserRole.USER, "store": "Gijón Calzada"},
    ]
    with SessionLocal() as db:
        for c in cuentas:
            existe = db.scalar(select(User).where(User.email == c["email"]))
            if existe:
                if not existe.store:
                    existe.store = c["store"]
                print(f"  Ya existe: {c['email']}")
                continue
            db.add(User(
                email=c["email"],
                full_name=c["full_name"],
                hashed_password=hash_password(c["password"]),
                role=c["role"],
                store=c["store"],
            ))
            print(f"  Creado: {c['email']}")
        db.commit()
    print("Listo.")


if __name__ == "__main__":
    seed_users()
