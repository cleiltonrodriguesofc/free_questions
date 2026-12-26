from app.core.infrastructure.database.grading import resolve
import json
from app.presentation.web.routers.questions import crop_positions
from typing import Optional
from fastapi import APIRouter, Request, Depends, Form, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.core.infrastructure.database.session import get_db
from app.core.infrastructure.database.repositories.question_repo import (
    SqliteQuestionRepository, SqliteSubjectRepository
)
from app.core.infrastructure.database.repositories.attempt_repo import SqliteAttemptRepository
from app.core.infrastructure.auth import get_current_user_id, get_optional_user_id
from app.core.application.use_cases.get_quiz import GetQuizUseCase
from app.core.application.use_cases.submit_quiz import SubmitQuizUseCase

router = APIRouter(prefix="/quiz", tags=["quiz"])
templates = Jinja2Templates(directory="app/presentation/web/templates")


# ─── helpers ─────────────────────────────────────────────────────────────────

def _make_uc(db: Session) -> GetQuizUseCase:
    return GetQuizUseCase(
        SqliteQuestionRepository(db),
        SqliteSubjectRepository(db),
        SqliteAttemptRepository(db),
    )


def _render_quiz(request, db, result, mode_label, study_mode: bool = False):
    return templates.TemplateResponse("quiz.html", {
        "request": request,
        "attempt": result["attempt"],
        "questions": result["questions"],
        "crops": crop_positions(db, [q.id for q in result["questions"]]),
        "subject": result.get("subject"),
        "mode_label": mode_label,
        "study_mode": study_mode,
    })


def _quiz_notice(request, message, status=400):
    return templates.TemplateResponse("study_notice.html", {"request": request, "message": message}, status_code=status)


# ─── Seleção de Tema (antes de iniciar o simulado por disciplina) ─────────────────

@router.get("/subject/{subject_id}/topics", response_class=HTMLResponse)
def subject_topics(
    request: Request,
    subject_id: int,
    db: Session = Depends(get_db),
):
    get_current_user_id(request, db)
    subject_repo = SqliteSubjectRepository(db)
    question_repo = SqliteQuestionRepository(db)
    subject = subject_repo.get_by_id(subject_id)
    if not subject:
        raise HTTPException(status_code=404, detail="Disciplina não encontrada")
    topics = question_repo.list_topics_by_subject(subject_id)
    total_questions = question_repo.count_by_subject(subject_id)
    return templates.TemplateResponse("subject_topics.html", {
        "request": request,
        "subject": subject,
        "topics": topics,
        "total_questions": total_questions,
    })


# ─── Iniciar simulado por disciplina (com filtro de tópico opcional) ─────────────────

@router.get("/subject/{subject_id}", response_class=HTMLResponse)
def start_subject_quiz(
    request: Request,
    subject_id: int,
    review: bool = False,
    topic: Optional[str] = None,
    db: Session = Depends(get_db),
):
    user_id = get_current_user_id(request, db)
    uc = _make_uc(db)
    try:
        result = uc.execute(
            user_id=user_id,
            mode="subject",
            subject_id=subject_id,
            review_errors=review,
            topic=topic,
        )
    except ValueError as e:
        return _quiz_notice(request, str(e))

    label = f"Simulado: {result['subject'].name}" if result["subject"] else "Simulado"
    if topic:
        label += f" — {topic[:40]}"
    return _render_quiz(request, db, result, label, study_mode=True)


# ─── Simulado completo proporcional ──────────────────────────────────────────

@router.get("/exam", response_class=HTMLResponse)
def start_full_exam(request: Request, db: Session = Depends(get_db)):
    user_id = get_current_user_id(request, db)
    uc = _make_uc(db)
    try:
        result = uc.execute(user_id=user_id, mode="full_exam")
    except ValueError as e:
        return _quiz_notice(request, str(e))
    return _render_quiz(request, db, result, f"Simulado geral · {result['attempt'].total_questions} questões")


# ─── Simulado TCE (preset) ────────────────────────────────────────────────────

@router.get("/tce", response_class=HTMLResponse)
def start_tce_exam(request: Request, db: Session = Depends(get_db)):
    user_id = get_current_user_id(request, db)
    uc = _make_uc(db)
    try:
        result = uc.execute(user_id=user_id, mode="tce")
    except ValueError as e:
        return _quiz_notice(request, str(e))
    return _render_quiz(request, db, result, f"Simulado geral · {result['attempt'].total_questions} questões")


# ─── Simulado customizável ────────────────────────────────────────────────────

@router.get("/custom", response_class=HTMLResponse)
def custom_quiz_form(request: Request, db: Session = Depends(get_db)):
    get_current_user_id(request, db)
    subject_repo = SqliteSubjectRepository(db)
    question_repo = SqliteQuestionRepository(db)
    subjects = subject_repo.list_all()
    # Enriquecer com contagem real de questões
    for s in subjects:
        s.question_count = question_repo.count_by_subject(s.id)
    return templates.TemplateResponse("quiz_custom.html", {
        "request": request,
        "subjects": subjects,
    })


@router.post("/custom", response_class=HTMLResponse)
def start_custom_quiz(
    request: Request,
    db: Session = Depends(get_db),
    quantities: str = Form(...),   # JSON: {"subject_id": count, ...}
):
    user_id = get_current_user_id(request, db)
    try:
        raw = json.loads(quantities)
        selections = {int(k): int(v) for k, v in raw.items() if int(v) > 0}
    except Exception:
        return _quiz_notice(request, "Não foi possível ler a seleção de disciplinas. Tenta novamente.")

    uc = _make_uc(db)
    try:
        result = uc.execute(user_id=user_id, mode="custom", selections=selections)
    except ValueError as e:
        return _quiz_notice(request, str(e))

    total = result["attempt"].total_questions
    return _render_quiz(request, db, result, f"✏️ Simulado Customizado — {total} Questões", study_mode=True)


# ─── Revisão de erros ─────────────────────────────────────────────────────────

@router.get("/review", response_class=HTMLResponse)
def start_review(request: Request, db: Session = Depends(get_db)):
    user_id = get_current_user_id(request, db)
    uc = _make_uc(db)
    try:
        result = uc.execute(user_id=user_id, mode="review")
    except ValueError:
        return _quiz_notice(request, "Nenhuma revisão está agendada para agora.", status=200)
    return _render_quiz(request, db, result, "📝 Revisão de Erros", study_mode=True)


# ─── Submeter respostas ───────────────────────────────────────────────────────

@router.post("/submit/{attempt_id}")
def submit_quiz(
    request: Request,
    attempt_id: int,
    answers_json: str = Form(...),
    elapsed_s: int = Form(0),
    db: Session = Depends(get_db),
):
    user_id = get_optional_user_id(request, db)
    if user_id is None:
        return RedirectResponse("/login", status_code=303)
    try:
        raw = json.loads(answers_json)
        if not isinstance(raw, dict) or any(not isinstance(v, str) or len(v) != 1 for v in raw.values()):
            raise ValueError("Respostas inválidas")
        answers = {int(k): v for k, v in raw.items()}
    except Exception:
        raise HTTPException(status_code=400, detail="Formato de respostas inválido")

    uc = SubmitQuizUseCase(SqliteQuestionRepository(db), SqliteAttemptRepository(db))
    try:
        uc.execute(attempt_id=attempt_id, user_id=user_id, answers=answers, elapsed_s=max(0, elapsed_s))
    except LookupError as exc:
        db.rollback()
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        db.rollback()
        return _quiz_notice(request, str(exc))
    return RedirectResponse(f"/result/{attempt_id}", status_code=303)



@router.post("/feedback/{attempt_id}/{qid}")
def feedback(request: Request, attempt_id: int, qid: int, selected: str, db: Session = Depends(get_db)):
    from app.core.infrastructure.database.models import (
        QuizAttemptModel, QuizAttemptQuestionModel, QuestionModel,
    )
    uid = get_current_user_id(request, db)
    attempt = db.get(QuizAttemptModel, attempt_id)
    if (not attempt or attempt.user_id != uid or attempt.finished_at
            or attempt.mode not in {"custom", "subject", "review"}
            or not db.get(QuizAttemptQuestionModel, (attempt_id, qid))):
        raise HTTPException(404)
    question = db.get(QuestionModel, qid)
    if not question or selected not in {o.label for o in question.options}:
        raise HTTPException(422)
    decision = resolve(question)
    if not decision["correct_label"]:
        raise HTTPException(409)
    return decision


@router.get("/fgv/senado/{book}", response_class=HTMLResponse)
def fgv_senado(book: int, request: Request, db: Session = Depends(get_db)):
    from app.core.infrastructure.database.fgv import NAMES, mapping, KEY_URL
    from app.core.infrastructure.database.grading import active
    from app.core.infrastructure.database.models import QuestionModel, AnswerReview
    uid = get_current_user_id(request, db)
    if book not in (9, 10):
        raise HTTPException(404)
    numbers = mapping(book-9)
    ids = list(numbers)
    rows = active(db.query(QuestionModel)).filter(
        QuestionModel.id.in_(ids), QuestionModel.review_key.has(AnswerReview.source == KEY_URL)).all()
    if len(rows)!=len(ids):
        return _quiz_notice(request, "Caderno em preparação. Nenhuma tentativa foi registrada.", 409)
    repo = SqliteQuestionRepository(db)
    by_id = {row.id: repo._to_entity(row) for row in rows}
    questions = [by_id[i] for i in ids]
    for q in questions:
        q.statement = f"Questão original {numbers[q.id]}\n" + q.statement
    attempt = SqliteAttemptRepository(db).create_attempt(uid,"full_exam",None,len(ids),16200,ids)
    return _render_quiz(request, db, {"questions":questions, "attempt":attempt},
                        "FGV · Senado 2022 · " + NAMES[book-9])
