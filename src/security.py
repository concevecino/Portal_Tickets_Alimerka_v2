"""Autenticación con sesión en cookie firmada (itsdangerous) y contraseñas con bcrypt."""
from __future__ import annotations

import os
from typing import Optional

from fastapi import Cookie, Depends, HTTPException, status
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from sqlalchemy.orm import Session

from src.database import get_db
from src.models.user import User, UserRole

SECRET_KEY = os.getenv("SECRET_KEY", "cambia-esto-en-produccion")
SESSION_HOURS = int(os.getenv("SESSION_HOURS", "8"))
COOKIE_NAME = "session"

_signer = URLSafeTimedSerializer(SECRET_KEY)


# --- Contraseñas: bcrypt si está disponible, sha256+salt como fallback ---

def _use_bcrypt() -> bool:
    try:
        import bcrypt  # noqa: F401
        return True
    except ImportError:
        return False


def hash_password(plain: str) -> str:
    if _use_bcrypt():
        import bcrypt
        return bcrypt.hashpw(plain.encode(), bcrypt.gensalt()).decode()
    # Fallback: sha256 con salt fijo en SECRET_KEY (solo para demo)
    import hashlib, hmac
    return hmac.new(SECRET_KEY.encode(), plain.encode(), hashlib.sha256).hexdigest()


def verify_password(plain: str, hashed: str) -> bool:
    if hashed.startswith("$2"):  # bcrypt hash
        try:
            import bcrypt
            return bcrypt.checkpw(plain.encode(), hashed.encode())
        except Exception:
            return False
    # Fallback sha256
    import hashlib, hmac
    expected = hmac.new(SECRET_KEY.encode(), plain.encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, hashed)


# --- Sesión ---

def make_session_cookie(user_id: int) -> str:
    return _signer.dumps(user_id)


def _decode_cookie(token: str) -> Optional[int]:
    try:
        return _signer.loads(token, max_age=SESSION_HOURS * 3600)
    except (BadSignature, SignatureExpired):
        return None


def get_current_user(
    session: Optional[str] = Cookie(default=None),
    db: Session = Depends(get_db),
) -> Optional[User]:
    if not session:
        return None
    uid = _decode_cookie(session)
    if uid is None:
        return None
    return db.get(User, uid)


def require_user(user: Optional[User] = Depends(get_current_user)) -> User:
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_303_SEE_OTHER, headers={"Location": "/login"})
    return user


def require_manager(user: User = Depends(require_user)) -> User:
    if user.role != UserRole.MANAGER:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Se requiere rol manager")
    return user
