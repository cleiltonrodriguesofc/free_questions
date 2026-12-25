import json
import re

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.infrastructure import ai_explanations as ai
from app.core.infrastructure.auth import SESSION_COOKIE, create_session_cookie
from app.core.infrastructure.database.models import (
    Base, UserModel, QuestionModel, OptionModel, SubjectModel, AnswerReview, StudyAnswerModel,
)
from app.core.infrastructure.database.session import get_db
from app.presentation.web.routers import questions, results, quiz


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "fake")
    monkeypatch.setenv("FQ_AI_PER_USER", "2")
    monkeypatch.setenv("FQ_AI_DAILY", "3")
    engine = create_engine("sqlite://", connect_args={"check_same_thread":False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        for uid in [1, 2]:
            db.add(UserModel(id=uid, username=f"aluno{uid}@example.com", hashed_password="unused"))
        db.add(SubjectModel(id=1, name="TI", slug="ti", phase="1", day=1))
        db.add(QuestionModel(id=1, subject_id=1, statement="Qual estrutura segue LIFO?",
            options=[OptionModel(label=k, text=v, is_correct=k=="A") for k,v in
                     zip("ABCDE", ["pilha","fila","árvore","grafo","matriz"])]))
        db.commit()
    app = FastAPI()
    for r in (questions.router, quiz.router, results.router):
        app.include_router(r)

    def local():
        with Session(engine) as db:
            yield db
    app.dependency_overrides[get_db] = local
    calls = []

    def post(url, **kw):
        assert url == "https://api.openai.com/v1/responses"
        assert kw["json"]["store"] is False
        assert "example.com" not in json.dumps(kw["json"])
        calls.append(kw["json"])
        return httpx.Response(200, request=httpx.Request("POST",url), json={
            "status":"completed", "output":[{"type":"message","content":[
                {"type":"output_text","text":"Pilha segue LIFO. Fila segue FIFO."}]}]})
    monkeypatch.setattr(ai.httpx,"post",post)
    with TestClient(app) as client:
        client.cookies.set(SESSION_COOKIE, create_session_cookie(1))
        yield client, engine, calls
    engine.dispose()


def answer(c, label):
    return c.post("/questions/api/questions/1/check",json={"selected_label":label}).json()


def ask(c, token):
    return c.post("/questions/api/explain",json={"token":token})


def test_only_mistakes_cache_and_ownership(env):
    c, engine, calls = env
    assert not answer(c,"A")["ai_ticket"]
    tok = answer(c,"B")["ai_ticket"]
    assert ask(c,tok+"bad").status_code == 403
    assert "LIFO" in ask(c,tok).json()["text"]
    assert ask(c,tok).status_code == 200
    c.cookies.set(SESSION_COOKIE,create_session_cookie(2))
    assert ask(c,tok).status_code == 403
    assert ask(c,answer(c,"B")["ai_ticket"]).status_code == 200
    assert len(calls) == 1
    with Session(engine) as db:
        assert db.query(StudyAnswerModel).count() == 3


def test_existing_comment_or_disabled(env,monkeypatch):
    c, engine, calls = env
    tok = answer(c,"B")["ai_ticket"]
    with Session(engine) as db:
        db.add(AnswerReview(question_id=1,teacher_comment="Professor"))
        db.commit()
    assert not answer(c,"B")["ai_ticket"]
    assert ask(c,tok).status_code == 409
    monkeypatch.delenv("OPENAI_API_KEY")
    assert not ai.enabled() and not calls


def test_failure_quota_and_retry(env,monkeypatch):
    c, engine, calls = env
    tok = answer(c,"B")["ai_ticket"]
    with monkeypatch.context() as m:
        def fail(*args):
            raise httpx.ReadTimeout("private details")
        m.setattr(ai,"generate",fail)
        r = ask(c,tok)
        assert r.status_code == 503 and "private details" not in r.text
    assert ask(c,tok).status_code == 200
    assert ask(c,answer(c,"C")["ai_ticket"]).status_code == 429
    assert ask(c,tok).status_code == 200
    assert len(calls)==1


def test_study_and_result(env):
    c, _, calls = env
    assert "data-ai-ticket" not in c.get("/quiz/subject/1").text
    assert c.post("/quiz/feedback/1/1?selected=B").json()["ai_ticket"]
    result = c.post("/quiz/submit/1",data={"answers_json":'{"1":"B"}'})
    assert not calls
    tok = re.search(r'data-ai-ticket="([^"]+)"',result.text).group(1)
    assert ask(c,tok).status_code == 200
    assert len(calls)==1
