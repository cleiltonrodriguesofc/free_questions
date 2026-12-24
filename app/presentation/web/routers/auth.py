from email_validator import validate_email, EmailNotValidError
from sqlalchemy import func
from app.core.infrastructure.database.models import StudyProfileModel, UserModel
from fastapi import APIRouter, Request, Depends, Form, Response
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.core.infrastructure.database.session import get_db
from app.core.infrastructure.database.repositories.question_repo import SqliteUserRepository
from app.core.infrastructure.auth import (
    hash_password, verify_password, PRODUCTION, permitted,
    create_session_cookie, SESSION_COOKIE, get_optional_user_id
)

router = APIRouter(tags=["auth"])
templates = Jinja2Templates(directory="app/presentation/web/templates")


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request, error: str = "", db: Session = Depends(get_db)):
    user_id = get_optional_user_id(request, db)
    if user_id:
        return RedirectResponse("/", status_code=302)
    return templates.TemplateResponse("login.html", {"request": request, "error": error})


@router.post("/login")
def login_submit(
    request: Request,
    response: Response,
    email: str = Form(""),
    username: str = Form(""),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    repo = SqliteUserRepository(db)
    identifier = (email or username).strip()
    user = repo.get_by_username(identifier)
    if not user and "@" in identifier:
        matches = db.query(UserModel).filter(func.lower(UserModel.username) == identifier.lower()).limit(2).all()
        user = matches[0] if len(matches) == 1 else None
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
    if get_optional_user_id(request, db):
        return RedirectResponse("/", status_code=302)
    return templates.TemplateResponse("register.html", {"request": request})


@router.post("/register")
def register_submit(request: Request, name: str = Form(""), email: str = Form(""),
                    password: str = Form(""), confirm_password: str = Form(""),
                    db: Session = Depends(get_db)):
    name = " ".join(name.split())
    email = email.strip().lower()

    def invalid(message):
        return templates.TemplateResponse("register.html", {
            "request": request, "error": message, "name": name, "email": email,
        }, status_code=400)

    if not name or len(name) > 100:
        return invalid("Informe seu nome com até 100 caracteres.")
    try:
        email = validate_email(email, check_deliverability=False).normalized
    except EmailNotValidError:
        return invalid("Informe um e-mail válido.")
    if len(email) > 80:
        return invalid("Use um e-mail de até 80 caracteres.")
    if password != confirm_password:
        return invalid("As senhas não coincidem.")
    if len(password.strip()) < 8 or len(password.encode()) > 72:
        return invalid("Use pelo menos 8 caracteres e no máximo 72 bytes na senha.")
    duplicate = "E-mail já cadastrado. Entre com sua senha."
    if db.query(UserModel.id).filter(func.lower(UserModel.username) == email).first():
        return invalid(duplicate)
    try:
        user = UserModel(username=email, hashed_password=hash_password(password))
        db.add(user)
        db.flush()
        db.add(StudyProfileModel(user_id=user.id, name=name))
        db.commit()
    except IntegrityError:
        db.rollback()
        return invalid(duplicate)
    return RedirectResponse("/login?registered=1", status_code=303)


@router.get("/logout")
def logout():
    resp = RedirectResponse("/login", status_code=302)
    resp.delete_cookie(SESSION_COOKIE)
    return resp

