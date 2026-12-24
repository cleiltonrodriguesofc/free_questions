from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.core.infrastructure.auth import get_optional_user_id
from app.core.infrastructure.database.models import StudyGoalModel, StudyProfileModel
from app.core.infrastructure.database.repositories.question_repo import SqliteSubjectRepository, SqliteUserRepository
from app.core.infrastructure.database.session import get_db
from app.core.infrastructure.database.study_progress import get_progress

router = APIRouter(tags=["home"])
templates = Jinja2Templates(directory="app/presentation/web/templates")


@router.get("/", response_class=HTMLResponse)
def home(request: Request, db: Session = Depends(get_db)):
    user_id = get_optional_user_id(request, db)
    if user_id is None:
        return RedirectResponse("/login", status_code=302)
    user = SqliteUserRepository(db).get_by_id(user_id)
    profile = db.get(StudyProfileModel, user_id)
    subjects = sorted(SqliteSubjectRepository(db).list_all(), key=lambda subject: subject.name.casefold())
    return templates.TemplateResponse("home.html", {
        "request": request, "user": user,
        "first_name": profile.name.split()[0] if profile else (
            user.username.split()[0].capitalize() if "@" not in user.username else ""), "subjects": subjects, "progress": get_progress(db, user_id),
    })


@router.post("/study-goal")
def update_study_goal(request: Request, daily_target: int = Form(ge=1, le=200), db: Session = Depends(get_db)):
    user_id = get_optional_user_id(request, db)
    if user_id is None:
        return RedirectResponse("/login", status_code=303)
    db.merge(StudyGoalModel(user_id=user_id, daily_target=daily_target))
    db.commit()
    return RedirectResponse("/#meta", status_code=303)

