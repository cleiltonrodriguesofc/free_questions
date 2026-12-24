from fastapi import HTTPException, APIRouter, Request, Depends, Form, Response
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.core.infrastructure.database.session import get_db
from app.core.infrastructure.database.repositories.question_repo import SqliteUserRepository
from app.core.infrastructure.auth import (
    hash_password, verify_password, PRODUCTION, OWNER, permitted, UserModel,
    create_session_cookie, SESSION_COOKIE, get_optional_user_id
)

router = APIRouter(tags=["auth"])
templates = Jinja2Templates(directory="app/presentation/web/templates")


def registration_open(db):
    return not PRODUCTION and not OWNER and db.query(UserModel.id).first() is None


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request, error: str = "", db: Session = Depends(get_db)):
    user_id = get_optional_user_id(request, db)
    if user_id:
        return RedirectResponse("/", status_code=302)
    return templates.TemplateResponse("login.html", {"request": request, "registration_open": registration_open(db), "error": error})


@router.post("/login")
def login_submit(
    request: Request,
    response: Response,
    username: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    repo = SqliteUserRepository(db)
    user = repo.get_by_username(username.strip())
    if not permitted(user) or not verify_password(password, user.hashed_password):
        return templates.TemplateResponse(
            "login.html",
            {"request": request, "error": "Usuário ou senha incorretos."},
            status_code=401,
        )
    token = create_session_cookie(user.id)
    resp = RedirectResponse("/", status_code=302)
    resp.set_cookie(SESSION_COOKIE, token, max_age=60 * 60 * 24 * 7, secure=PRODUCTION, httponly=True, samesite="lax")
    return resp


@router.get("/register", response_class=HTMLResponse)
def register_page(request: Request, db: Session = Depends(get_db)):
    if not registration_open(db):
        raise HTTPException(403, "Cadastro fechado.")
    user_id = get_optional_user_id(request, db)
    if user_id:
        return RedirectResponse("/", status_code=302)
    return templates.TemplateResponse("register.html", {"request": request, "error": ""})


@router.post("/register")
def register_submit(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    if not registration_open(db):
        raise HTTPException(403, "Cadastro fechado.")
    repo = SqliteUserRepository(db)
    username = username.strip()
    if not username or len(username) > 80 or not password or len(password.encode("utf-8")) > 72:
        return templates.TemplateResponse(
            "register.html",
            {"request": request, "error": "Informe um usuário de até 80 caracteres e uma senha de até 72 bytes."},
            status_code=400,
        )
    if repo.get_by_username(username):
        return templates.TemplateResponse(
            "register.html",
            {"request": request, "error": "Nome de usuário já existe."},
            status_code=400,
        )
    hashed = hash_password(password)
    try:
        repo.create(username, hashed)
    except IntegrityError:
        db.rollback()
        return templates.TemplateResponse(
            "register.html",
            {"request": request, "error": "Nome de usuário já existe."},
            status_code=400,
        )
    return RedirectResponse("/login?registered=1", status_code=302)


@router.get("/logout")
def logout():
    resp = RedirectResponse("/login", status_code=302)
    resp.delete_cookie(SESSION_COOKIE)
    return resp

