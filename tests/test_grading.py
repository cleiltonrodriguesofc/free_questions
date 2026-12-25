from datetime import datetime, timedelta
from collections import defaultdict

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from app.core.infrastructure.database.models import (
    Base, UserModel, QuestionModel, OptionModel, AnswerReview, SubjectModel, SpacedReviewModel,
)
from app.core.infrastructure.database.grading import resolve
from app.core.infrastructure.database.repositories.question_repo import SqliteQuestionRepository
from app.core.infrastructure.database.repositories.attempt_repo import SqliteAttemptRepository
from app.core.infrastructure.database.study_progress import get_progress
from app.core.application.use_cases.submit_quiz import SubmitQuizUseCase
from app.core.application.use_cases.get_questions import GetQuestionsUseCase
from review_keys import catalog, apply_reviews


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(UserModel(id=1, username="Teste", hashed_password="unused"))
        session.add(SubjectModel(id=1, name="TI", slug="ti", phase="1", day=1))
        session.add(QuestionModel(id=22, subject_id=1, year=2021, statement=(
            "(CESPE/CEBRASPE – 2021 – SEED-PR) Em determinada estrutura de dados, os valores seguem a regra\n"
            "segundo a qual o último a entrar é o primeiro a sair.\nEssa estrutura é do tipo"),
            options=[OptionModel(label=k, text=t + ".", is_correct=k == "B") for k,t in zip(
                "ABCDE", ("pilha", "fila", "lista encadeada", "lista duplamente encadeada", "matriz"))]))
        session.commit()
        yield session


def test_seed_identity(db):
    q = db.get(QuestionModel, 22)
    assert resolve(q)["correct_label"] == "A"
    assert "importado · B" in resolve(q)["explanation"]
    q.options[0].text = "outra"
    assert resolve(q)["correct_label"] == "B"
    assert resolve(q)["official"] is None


def test_scoring_and_history(db):
    q = db.get(QuestionModel, 22)
    q.review_key = AnswerReview(status="changed", official="C", technical="A",
                                rationale="Teste", source="Retificação", teacher_comment="Comentário")
    attempts = SqliteAttemptRepository(db)
    questions = SqliteQuestionRepository(db)
    a = attempts.create_attempt(1, "subject", 1, 1, 90, [22])
    SubmitQuizUseCase(questions, attempts).execute(a.id, 1, {22:"C"}, 4)
    q.review_key.official = "D"
    db.commit()
    result = attempts.get_attempt(a.id)
    assert result.score_pct == 100
    assert result.answers[0].correct_label == "C"
    assert "Divergência técnica" in result.answers[0].explanation
    assert "Comentário" in result.answers[0].explanation


@pytest.mark.parametrize("status", ["void", "pending"])
def test_excluded(db, status):
    db.get(QuestionModel,22).review_key = AnswerReview(status=status, source="Teste")
    db.add(SpacedReviewModel(user_id=1, question_id=22, next_review_date=datetime.utcnow()-timedelta(days=1)))
    db.commit()
    assert not SqliteQuestionRepository(db).list_random(10)
    assert not SqliteAttemptRepository(db).get_wrong_questions(1, 1)
    assert not GetQuestionsUseCase(db).execute()["total"]
    assert not get_progress(db,1)["due"]


def test_approval_and_source(db):
    rows = catalog(db, [], [22])
    assert apply_reviews(db,rows) == 0
    rows[0]["approved"] = True
    rows[0]["review"].update(status="final", official="B")
    with pytest.raises(ValueError):
        apply_reviews(db,rows)
    rows[0]["review"].update(source="Documento de teste")
    assert apply_reviews(db, rows) == 1
    db.rollback()
    assert resolve(db.get(QuestionModel,22))["correct_label"] == "A"


def test_notes_by_content():
    pytest.importorskip("pymupdf")
    from extract_v3 import commented, fingerprint, identity
    first = "1. (FGV / BB / 2023) Esta é a primeira questão."
    second = "1. (FGV / BB / 2023) Outra questão com o mesmo número."
    notes = defaultdict(list)
    commented([(1,10,5,t) for t in [first, "Comentários: cabe recurso.", "LISTA DE QUESTÕES - A",
                                    second, "Resolução: sem problemas."]], notes)
    assert notes[fingerprint(identity(first))][0]["flagged"]
    assert not notes[fingerprint(identity(second))][0]["flagged"]


def test_controversy_is_not_the_answer_label():
    pytest.importorskip("pymupdf")
    from extract_v3 import controversial
    assert not controversial("Gabarito: alternativa B.")
    assert not controversial("Gabarito: Errado")
    assert not controversial("O recurso do sistema é limitado.")
    assert controversial("Discordo do gabarito da banca.")
    assert controversial("O gabarito foi alterado.")
    assert controversial("Questão anulada.")


def test_official_hidden_before_answer():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from app.presentation.web.routers import questions, quiz, results
    from app.core.infrastructure.database.session import get_db
    from app.core.infrastructure.auth import create_session_cookie, SESSION_COOKIE
    from sqlalchemy.pool import StaticPool
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(UserModel(id=1, username="teste", hashed_password="unused"))
        session.add(SubjectModel(id=1,name="TI",slug="ti",phase="1",day=1))
        session.add(QuestionModel(id=1,subject_id=1,statement="Teste de correção",
            options=[OptionModel(label=x,text=x,is_correct=x=="B") for x in "ABCD"],
            review_key=AnswerReview(status="final",official="A",technical="B",
                teacher_comment="<script>teste</script>",source="documento teste")))
        session.commit()
    app = FastAPI()
    for router in (questions.router, quiz.router, results.router):
        app.include_router(router)

    def local():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_db] = local
    with TestClient(app) as client:
        client.cookies.set(SESSION_COOKIE, create_session_cookie(1))
        for path in ("/questions/","/questions/1","/quiz/subject/1"):
            page = client.get(path)
            assert page.status_code == 200 and "documento teste" not in page.text
        result = client.post("/questions/api/questions/1/check",json={"selected_label":"A"}).json()
        assert result["is_correct"] and result["technical"] == "B"
        assert client.post("/quiz/feedback/1/1?selected=B").json()["correct_label"] == "A"
        html = client.post("/quiz/submit/1",data={"answers_json":'{"1":"A"}'}).text
        assert "&lt;script&gt;teste" in html and "Divergência técnica" in html
