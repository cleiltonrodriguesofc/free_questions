from app.core.infrastructure.database.grading import resolve, active as training_only
from typing import Optional
from urllib.parse import urlencode
from fastapi import APIRouter, Depends, Request, Query, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, StrictBool

from app.core.infrastructure.auth import get_current_user_id, get_optional_user_id
from app.core.infrastructure.database.session import get_db
from sqlalchemy.orm import Session
from app.core.application.use_cases.get_questions import GetQuestionsUseCase
from app.core.infrastructure.database.repositories.question_repo import SqliteQuestionRepository
from app.core.infrastructure.database.models import QuestionModel, StudyAnswerModel, QuestionCrop
from app.core.infrastructure.database.review import schedule_review

router = APIRouter(prefix="/questions", tags=["questions"])
templates = Jinja2Templates(directory="app/presentation/web/templates")


def crop_positions(db, ids):
    result = {}
    for qid, pos in (db.query(QuestionCrop.question_id, QuestionCrop.position)
                     .filter(QuestionCrop.question_id.in_(ids)).order_by(QuestionCrop.position)):
        result.setdefault(qid, []).append(pos)
    return result


@router.get("/{question_id}/recorte/{position}")
def crop(request: Request, question_id: int, position: int, db: Session = Depends(get_db)):
    get_current_user_id(request, db)
    image = db.get(QuestionCrop, (question_id, position))
    if image is None:
        raise HTTPException(status_code=404, detail="Recorte indisponível")
    return Response(image.content, media_type="image/png",
                    headers={"Cache-Control":"private, no-store","X-Content-Type-Options":"nosniff"})


from app.core.application.use_cases.contest import PROFILES, selection


def contest_filter(request, db):
    values = {key: request.query_params.get(key, "") for key in ("contest", "education", "difficulty")}
    if (values["contest"] not in ("", *PROFILES)
            or values["education"] not in ("", "higher", "unknown", "lower")
            or values["difficulty"] not in ("", "medium", "hard", "unknown", "easy")):
        raise HTTPException(422, "Filtro inválido")
    active = {k: v for k, v in values.items() if v}
    ids = selection(db, *values.values()) if active else None
    return GetQuestionsUseCase(db, ids), active


@router.get("/", response_class=HTMLResponse)
def list_questions(
    request: Request,
    page: int = Query(1, ge=1),
    subject_id: Optional[int] = Query(None),
    topic: Optional[str] = Query(None),
    source: Optional[str] = Query(None),
    db: Session = Depends(get_db)
):
    uid = get_current_user_id(request, db)

    use_case, active = contest_filter(request, db)
    filter_options = use_case.get_filter_options(subject_id)
    result = use_case.execute(user_id=uid, page=page, limit=20, subject_id=subject_id, topic=topic, source=source)

    return templates.TemplateResponse("questions.html", {
        "request": request,
        "profiles": PROFILES, "filters": active, "suffix": urlencode(active),
        "questions": result["items"],
        "crops": crop_positions(db, [q.id for q in result["items"]]),
        "total": result["total"],
        "page": result["page"],
        "total_pages": result["total_pages"],
        "subjects": filter_options["subjects"],
        "sources": filter_options["sources"],
        "topics": filter_options["topics"],
        "current_subject_id": subject_id,
        "current_topic": topic,
        "current_source": source,
    })


@router.get("/{question_id}", response_class=HTMLResponse)
def question_detail(
    request: Request,
    question_id: int,
    subject_id: Optional[int] = Query(None),
    topic: Optional[str] = Query(None),
    source: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    """Exibe uma questão individualmente com gabarito imediato ao clicar."""
    uid = get_current_user_id(request, db)

    q_repo = SqliteQuestionRepository(db)
    if not training_only(db.query(QuestionModel.id)).filter_by(id=question_id).first():
        raise HTTPException(404, "Questão fora do treino auditado.")
    question = q_repo.get_by_id(question_id)
    if not question:
        raise HTTPException(status_code=404, detail="Questão não encontrada")

    # Busca IDs vizinhos (prev / next) dentro do mesmo filtro
    use_case, active = contest_filter(request, db)
    batches, _ = use_case.queue(uid, subject_id, topic, source)
    ids = [i for batch in batches for i in batch]

    idx = ids.index(question_id) if question_id in ids else -1
    prev_id = ids[idx - 1] if idx > 0 else None
    next_id = ids[idx + 1] if idx >= 0 and idx < len(ids) - 1 else (ids[0] if ids and ids[0] != question_id else None)

    active_filters = {k: v for k, v in {"subject_id": subject_id, "topic": topic, "source": source, **active}.items() if v is not None and v != ""}
    query_suffix = "?" + urlencode(active_filters) if active_filters else ""
    return templates.TemplateResponse("question_detail.html", {
        "request": request,
        "question": question,
        "crops": crop_positions(db, [question_id]),
        "prev_id": prev_id,
        "next_id": next_id,
        "subject_id": subject_id,
        "query_suffix": query_suffix,
        "total_in_filter": len(ids),
        "position": idx + 1 if idx >= 0 else 0,
    })


@router.get("/api/topics")
@router.get("/api/subjects/{subject_id}/topics")
def get_subject_topics(request: Request, subject_id: Optional[int] = None, db: Session = Depends(get_db)):
    if get_optional_user_id(request, db) is None:
        raise HTTPException(status_code=401, detail="Sessão expirada.")
    return {"topics": contest_filter(request, db)[0].list_topics(subject_id)}


class AnswerSubmit(BaseModel):
    selected_label: str

@router.post("/api/questions/{question_id}/check")
def check_question_answer(
    request: Request,
    question_id: int,
    payload: AnswerSubmit,
    db: Session = Depends(get_db)
):
    user_id = get_optional_user_id(request, db)
    if user_id is None:
        raise HTTPException(status_code=401, detail="Sessão expirada.")
    
    question = training_only(db.query(QuestionModel)).filter_by(id=question_id).first()
    if not question:
        raise HTTPException(status_code=404, detail="Questão não encontrada")
        
    if payload.selected_label not in {option.label for option in question.options}:
        raise HTTPException(status_code=422, detail="Alternativa inválida")
    decision = resolve(question)
    if not decision["correct_label"]:
        raise HTTPException(status_code=409, detail="Questão sem gabarito confiável.")
    is_correct = decision["correct_label"] == payload.selected_label
    schedule_review(db, user_id, question_id, is_correct)
    db.add(StudyAnswerModel(user_id=user_id, question_id=question_id, is_correct=is_correct))
    db.commit()
    return JSONResponse({**decision, "is_correct": is_correct})


class ExplanationRequest(BaseModel):
    requested: StrictBool = False
    attempt_id: Optional[int] = None
    selected_label: Optional[str] = None


@router.post("/api/questions/{question_id}/explanation")
def question_explanation(
    request: Request, question_id: int, payload: ExplanationRequest,
    db: Session = Depends(get_db),
):
    from app.core.infrastructure.ai_explanation import explain, ExplanationUnavailable
    from app.core.infrastructure.database.models import QuizAttemptModel, QuizAttemptQuestionModel

    uid = get_optional_user_id(request, db)
    if uid is None:
        raise HTTPException(401, "Sessão expirada.")
    if not payload.requested:
        raise HTTPException(403, "Usa o botão para pedir uma explicação à IA.")
    question = training_only(db.query(QuestionModel)).filter_by(id=question_id).first()
    if question is None:
        raise HTTPException(404, "Questão não encontrada.")
    decision = resolve(question)
    if not decision["correct_label"]:
        raise HTTPException(409, "Questão sem gabarito utilizável.")
    if payload.attempt_id is not None:
        attempt = db.get(QuizAttemptModel, payload.attempt_id)
        if (not attempt or attempt.user_id != uid or attempt.finished_at
                or attempt.mode not in {"custom", "subject", "review"}
                or not db.get(QuizAttemptQuestionModel, (attempt.id, question_id))):
            raise HTTPException(404, "Tentativa de estudo indisponível.")
        if payload.selected_label not in {o.label for o in question.options}:
            raise HTTPException(403, "Responde à questão antes de pedir a explicação.")
    else:
        last_answer = (db.query(StudyAnswerModel)
                       .filter_by(user_id=uid, question_id=question_id)
                       .order_by(StudyAnswerModel.id.desc()).first())
        if not last_answer:
            raise HTTPException(403, "Responde à questão antes de pedir a explicação.")
    try:
        return JSONResponse(explain(db, question, decision, uid),
                            headers={"Cache-Control": "private, no-store"})
    except ExplanationUnavailable as exc:
        raise HTTPException(exc.status, str(exc)) from None
