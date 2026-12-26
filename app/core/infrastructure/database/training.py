"""Reconcile the training allowlist from audit/question-bank ac9b9ee.
Report 26/12/2026 sections 5–9. No question, option or attempt is deleted.
"""
import hashlib
import json
from pathlib import Path

from sqlalchemy import select, text
from sqlalchemy.orm import Session, selectinload

from .models import AnswerReview, ImportedQuestion, QuestionModel

SOURCE = "Auditoria FreeQuestions · 26/12/2026 · ac9b9ee"


def digest(fingerprint, statement, options):
    data = [fingerprint, statement, sorted(options)]
    return hashlib.sha256(json.dumps(data, ensure_ascii=False).encode()).hexdigest()


def apply_audit(engine):
    allowed = set(Path(__file__).with_name("training.sha256").read_text().splitlines())
    if len(allowed) != 1342:
        raise ValueError("Lista de treino incompleta")
    with Session(engine) as db, db.begin():
        if engine.dialect.name == "postgresql":
            db.execute(text("SELECT pg_advisory_xact_lock(26261226)"))
        rows = db.execute(select(QuestionModel, ImportedQuestion.fingerprint)
                          .outerjoin(ImportedQuestion, ImportedQuestion.question_id == QuestionModel.id)
                          .options(selectinload(QuestionModel.options))).all()
        count = 0
        for question, fingerprint in rows:
            review = question.review_key
            if review and (review.status not in ("unverified", "audited")
                           or review.source not in (None, "", SOURCE)
                           or (review.official and review.status != "audited")):
                continue
            opts = [(o.label, o.text, bool(o.is_correct)) for o in question.options]
            keys = [label for label, _, correct in opts if correct]
            if (len(keys) == 1 and digest(fingerprint, question.statement, opts) in allowed
                    and (not review or not review.technical or review.technical == keys[0])):
                if not review:
                    review = AnswerReview(question_id=question.id)
                    db.add(review)
                review.status, review.official, review.source = "audited", keys[0], SOURCE
                count += 1
            elif review and review.status == "audited" and review.source == SOURCE:
                review.status, review.official, review.source = "unverified", None, None
        if any(fp for _, fp in rows) and not count:
            raise ValueError("Nenhuma correspondência com o acervo auditado. Carga revertida.")
        return count
