import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.infrastructure import ai_explanation as ai
from app.core.infrastructure.database.grading import resolve
from app.core.infrastructure.database.models import (
    Base, AIExplanationModel, AIQuotaModel, QuestionModel, OptionModel,
    AnswerReview, UserModel, SubjectModel, StudyAnswerModel, QuizAttemptModel,
    QuizAttemptQuestionModel,
)


@pytest.fixture
def engine():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add_all([UserModel(id=1, username="test", hashed_password="unused"),
                    UserModel(id=2, username="other", hashed_password="unused"),
                    SubjectModel(id=1, name="TI", slug="ti", phase="1", day=1)])
        db.add(QuestionModel(id=1, subject_id=1, statement="Um gateway exclusivo escolhe um caminho.",
                             options=[OptionModel(label="A", text="Certo", is_correct=True),
                                      OptionModel(label="B", text="Errado", is_correct=False)]))
        db.commit()
    yield engine
    engine.dispose()


@pytest.fixture
def db(engine, monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    with Session(engine) as db:
        yield db


def test_cache_and_changed_key(db, monkeypatch):
    calls = []
    def generate(data, api_key):
        calls.append(data)
        return "Explicação", "test/model:free"
    monkeypatch.setattr(ai, "generate", generate)
    q = db.get(QuestionModel, 1)
    assert not ai.explain(db, q, resolve(q), 1)["cached"]
    assert ai.explain(db, q, resolve(q), 2)["cached"]
    assert len(calls) == 1
    assert calls[0]["status_do_gabarito"] == "unverified"
    assert calls[0]["gabarito_usado_na_correcao"] == "A"
    q.review_key = AnswerReview(status="changed", official="B", source="Documento oficial")
    db.commit()
    assert not ai.explain(db, q, resolve(q), 1)["cached"]
    assert len(calls) == 2
    assert resolve(q)["correct_label"] == "B"
    assert q.options[0].is_correct
    assert db.query(AIExplanationModel).count() == 2


def test_quota_and_failure(db, monkeypatch):
    q = db.get(QuestionModel, 1)
    def fail(*args):
        raise ai.ExplanationUnavailable(503, "no answer")
    monkeypatch.setattr(ai, "generate", fail)
    with pytest.raises(ai.ExplanationUnavailable):
        ai.explain(db, q, resolve(q), 1)
    assert db.query(AIExplanationModel).count() == 0
    assert db.query(AIQuotaModel).filter_by(bucket="global:day:" + ai.now_utc().strftime("%Y-%m-%d")).one().count == 1
    bucket = db.query(AIQuotaModel).filter(AIQuotaModel.bucket.like("global:day:%")).one()
    bucket.count = 40
    db.commit()
    with pytest.raises(ai.ExplanationUnavailable) as exc:
        ai.explain(db, q, resolve(q), 1)
    assert exc.value.status == 429
    assert db.query(AIExplanationModel).count() == 0


def test_pending_reservation(db, monkeypatch):
    q = db.get(QuestionModel, 1)
    key = ai.cache_key(ai.question_data(q, resolve(q)))
    from datetime import timedelta
    db.add(AIExplanationModel(cache_key=key, lease="existing", lease_until=ai.now_utc() + timedelta(minutes=2)))
    db.commit()
    with pytest.raises(ai.ExplanationUnavailable) as exc:
        ai.explain(db, q, resolve(q), 1)
    assert exc.value.status == 409
    assert db.query(AIQuotaModel).count() == 0


@pytest.mark.parametrize("choice,model,cost", [
    ({"finish_reason": "length", "message": {"content": None, "reasoning": "private"}}, "test/model:free", 0),
    ({"finish_reason": "stop", "message": {"content": ""}}, "test/model:free", 0),
    ({"finish_reason": "stop", "message": {"content": "answer"}}, "test/paid", 0),
    ({"finish_reason": "stop", "message": {"content": "answer"}}, "test/model:free", 0.01),
])
def test_reject_invalid_response(monkeypatch, choice, model, cost):
    monkeypatch.setattr(ai.httpx, "post", lambda *a, **kw: httpx.Response(200, json={
        "choices": [choice], "model": model, "usage": {"cost": cost}}))
    with pytest.raises(ai.ExplanationUnavailable):
        ai.generate({}, "test-key")


def test_free_request(monkeypatch):
    def post(url, **kwargs):
        assert url == ai.URL
        assert kwargs["headers"]["Authorization"] == "Bearer test-key"
        assert kwargs["json"]["model"] == "openrouter/free"
        assert "models" not in kwargs["json"]
        assert not kwargs["follow_redirects"]
        return httpx.Response(200, json={"choices": [{"finish_reason": "stop", "message": {
            "content": "Texto", "reasoning": "not returned"}}], "model": "test/model:free", "usage": {"cost": 0}})
    monkeypatch.setattr(ai.httpx, "post", post)
    assert ai.generate({"enunciado": "teste"}, "test-key") == ("Texto", "test/model:free")


def test_endpoint_permissions(engine, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.presentation.web.routers import questions
    from app.core.infrastructure.database.session import get_db
    from app.core.infrastructure.auth import create_session_cookie, SESSION_COOKIE

    app = FastAPI()
    app.include_router(questions.router)
    def local():
        with Session(engine) as db:
            yield db
    app.dependency_overrides[get_db] = local
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    monkeypatch.setattr(ai, "generate", lambda *args: ("Texto", "test/model:free"))
    path = "/questions/api/questions/1/explanation"
    with TestClient(app) as client:
        assert client.post(path, json={}).status_code == 401
        client.cookies.set(SESSION_COOKIE, create_session_cookie(1))
        assert client.post(path, json={}).status_code == 403
        assert client.post(path, json={"requested": True}).status_code == 403
        with Session(engine) as db:
            db.add(StudyAnswerModel(user_id=1, question_id=1, is_correct=False))
            db.add(QuizAttemptModel(id=1, user_id=1, mode="full_exam", total_questions=1))
            db.add(QuizAttemptModel(id=2, user_id=2, mode="subject", total_questions=1))
            db.add(QuizAttemptModel(id=3, user_id=1, mode="subject", total_questions=1))
            db.add_all([QuizAttemptQuestionModel(attempt_id=i, question_id=1) for i in (1, 2, 3)])
            db.commit()
        assert client.post(path, json={"attempt_id": 1, "selected_label": "B", "requested": True}).status_code == 404
        assert client.post(path, json={"attempt_id": 2, "selected_label": "B", "requested": True}).status_code == 404
        assert client.post(path, json={"attempt_id": 3, "selected_label": "A"}).status_code == 403
        assert client.post(path, json={"attempt_id": 3, "selected_label": "B"}).status_code == 403
        assert client.post(path, json={}).status_code == 403
        assert client.post(path, json={"requested": False}).status_code == 403
        assert client.post(path, json={"attempt_id": 3, "selected_label": "B", "requested": True}).status_code == 200
        response = client.post(path, json={"requested": True})
        assert response.status_code == 200 and response.json()["cached"]

        assert client.post(path, json={"attempt_id": 3, "selected_label": "A", "requested": True}).status_code == 200
        assert client.post(path, json={"attempt_id": 1, "selected_label": "A", "requested": True}).status_code == 404
        with Session(engine) as db:
            db.add(StudyAnswerModel(user_id=1, question_id=1, is_correct=True))
            db.commit()
        assert client.post(path, json={}).status_code == 403
        assert client.post(path, json={"requested": "false"}).status_code == 422
        assert client.post(path, json={"requested": True}).status_code == 200
