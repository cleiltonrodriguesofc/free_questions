from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.core.infrastructure.auth import get_current_user_id
from app.core.infrastructure.database.models import QuizAttemptModel
from app.core.infrastructure.database.session import get_db
from app.core.infrastructure.database.study_progress import get_progress

router = APIRouter(prefix="/stats", tags=["stats"])
templates = Jinja2Templates(directory="app/presentation/web/templates")


@router.get("", response_class=HTMLResponse)
def stats_page(request: Request, db: Session = Depends(get_db)):
    user_id = get_current_user_id(request, db)
    completed = db.query(QuizAttemptModel).filter(QuizAttemptModel.user_id == user_id,
                                                  QuizAttemptModel.finished_at.is_not(None))
    recent = completed.order_by(QuizAttemptModel.finished_at.desc()).limit(10).all()
    return templates.TemplateResponse("stats.html", {
        "request": request, "progress": get_progress(db, user_id),
        "attempts_count": completed.count(), "recent": recent,
    })
