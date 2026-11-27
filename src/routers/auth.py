from fastapi import APIRouter, Depends, Form, Request, Response, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pathlib import Path
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.database import get_db
from src.models.user import User
from src.security import COOKIE_NAME, make_session_cookie, verify_password

router = APIRouter()
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parents[1] / "templates"))


@router.get("/login", response_class=HTMLResponse)
def login_form(request: Request, error: str = ""):
    return templates.TemplateResponse(request, "auth/login.html", {"error": error})


@router.post("/login")
def login(
    request: Request,
    response: Response,
    email: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    user = db.scalar(select(User).where(User.email == email.lower().strip()))
    if user is None or not verify_password(password, user.hashed_password) or not user.is_active:
        return templates.TemplateResponse(
            request, "auth/login.html", {"error": "Email o contraseña incorrectos"}, status_code=401
        )
    cookie = make_session_cookie(user.id)
    dest = "/manager" if user.role.value == "manager" else "/usuario"
    resp = RedirectResponse(dest, status_code=status.HTTP_303_SEE_OTHER)
    resp.set_cookie(COOKIE_NAME, cookie, httponly=True, samesite="lax", max_age=8 * 3600)
    return resp


@router.post("/logout")
def logout():
    resp = RedirectResponse("/login", status_code=status.HTTP_303_SEE_OTHER)
    resp.delete_cookie(COOKIE_NAME)
    return resp
