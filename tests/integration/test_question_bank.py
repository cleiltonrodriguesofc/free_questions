import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.infrastructure.auth import SESSION_COOKIE, create_session_cookie
from app.core.infrastructure.database.models import (
    Base, OptionModel, QuestionModel, SpacedReviewModel, SubjectModel, UserModel,
)
from app.core.infrastructure.database.session import get_db
from main import app


@pytest.fixture
def bank():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add(UserModel(id=1, username="teste", hashed_password="não utilizado"))
        db.add_all([
            SubjectModel(id=1, name="Português", slug="portugues", phase="1", day=1),
            SubjectModel(id=2, name="Banco de Dados", slug="banco", phase="1", day=2),
        ])
        for question_id, subject_id, topic, source, keyed in [
            (1, 1, "Pronomes", "FGV", True),
            (2, 2, "SQL", "Cesgranrio", True),
            (3, 2, "SQL avançado", "Cesgranrio", True),
            (4, 2, "SQL", "Cesgranrio", False),
            (5, 2, "SQL", "FGV", True),
            (6, 2, "SQL & BI", "FGV", True),
        ]:
            db.add(QuestionModel(id=question_id, subject_id=subject_id, topic=topic,
                                 source=source, statement=f"Enunciado de teste {question_id}.",
                                 options=[OptionModel(label="A", text="A", is_correct=keyed),
                                          OptionModel(label="B", text="B", is_correct=False)]))
        db.commit()

    def get_test_db():
        with Session(engine) as db:
            yield db

    app.dependency_overrides[get_db] = get_test_db
    client = TestClient(app, cookies={SESSION_COOKIE: create_session_cookie(1)})
    try:
        yield client, engine
    finally:
        client.close()
        app.dependency_overrides.pop(get_db)
        engine.dispose()


def test_filtered_question_bank_and_topic_reset(bank):
    client, _ = bank
    response = client.get("/questions/", params={"subject_id": 2, "topic": "SQL",
                                                "source": "Cesgranrio", "page": 100})
    assert response.status_code == 200
    assert 'value="Pronomes"' not in response.text
    assert 'id="qcard-2"' in response.text and 'id="qcard-4"' in response.text
    assert 'id="qcard-3"' not in response.text and 'id="qcard-5"' not in response.text
    assert client.get("/questions/api/subjects/2/topics").json() == {
        "topics": ["SQL", "SQL & BI", "SQL avançado"]}
    assert "Pronomes" in client.get("/questions/api/topics").json()["topics"]
    detail = client.get("/questions/2", params={"subject_id": 2, "topic": "SQL", "source": "Cesgranrio"})
    assert '/questions/4?subject_id=2&amp;topic=SQL&amp;source=Cesgranrio' in detail.text


def test_answer_checks_and_keeps_review_clean(bank):
    client, engine = bank
    url = "/questions/api/questions/{}/check"
    assert client.post(url.format(4), json={"selected_label": "A"}).status_code == 409
    assert client.post(url.format(2), json={"selected_label": "X"}).status_code == 422
    with Session(engine) as db:
        assert db.query(SpacedReviewModel).count() == 0
    response = client.post(url.format(2), json={"selected_label": "B"})
    assert response.json()["is_correct"] is False
    with Session(engine) as db:
        assert db.query(SpacedReviewModel).count() == 1
    assert client.post(url.format(2), json={"selected_label": "A"}).json()["is_correct"] is True
    client.cookies.clear()
    assert client.post(url.format(2), json={"selected_label": "B"}).status_code == 401
    assert client.get("/questions/api/topics").status_code == 401


def test_register_login_full_quiz_and_repeat_submission(bank):
    import json
    import re
    from sqlalchemy import select
    from app.core.infrastructure.database.models import AttemptAnswerModel, QuizAttemptQuestionModel

    client, engine = bank
    client.cookies.clear()
    assert client.post("/register", data={"username": "   ", "password": "senha"}).status_code == 400
    signup = {"username": "aluno", "password": "senha-de-teste"}
    assert client.post("/register", data=signup, follow_redirects=False).status_code == 302
    assert client.post("/login", data=signup).status_code == 200
    assert "Fazer simulado geral" in client.get("/").text
    quiz = client.get("/quiz/subject/2", params={"topic": "SQL"})
    assert quiz.status_code == 200
    action = re.search(r'action="(/quiz/submit/(\d+))"', quiz.text)
    assert action
    with Session(engine) as db:
        question_ids = db.scalars(select(QuizAttemptQuestionModel.question_id).where(
            QuizAttemptQuestionModel.attempt_id == int(action[2])
        )).all()
        assert question_ids == [2, 5]
    body = {"answers_json": json.dumps({2: "A", 5: "B"}), "elapsed_s": 20}
    result = client.post(action[1], data=body)
    assert result.status_code == 200
    assert result.url.path == "/result/" + action[2]
    assert "50" in result.text
    assert client.post(action[1], data=body).status_code == 200
    assert client.get("/stats").status_code == 200
    with Session(engine) as db:
        assert db.query(AttemptAnswerModel).count() == 2
        assert db.query(SpacedReviewModel).filter_by(question_id=5).count() == 1


def test_daily_goal_and_progress_use_bank_answers(bank):
    client, _ = bank
    assert client.post("/study-goal", data={"daily_target": 3}).status_code == 200
    for answer in ("A", "B"):
        assert client.post("/questions/api/questions/2/check", json={"selected_label": answer}).status_code == 200
    home = client.get("/")
    assert "Falta 1 para a meta de hoje" in home.text
    assert "2 respostas registradas" in home.text
    stats = client.get("/stats")
    assert "50%" in stats.text
    assert "1/2 acertos" in stats.text
    assert "2 respostas neste período" in stats.text
