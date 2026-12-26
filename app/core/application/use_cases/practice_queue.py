"""Fila de treino por conta. O histórico é a única fonte de estado."""
from collections import defaultdict
from hashlib import blake2b

from sqlalchemy import select, literal, union_all
from app.core.infrastructure.database.models import (
    StudyAnswerModel as Study, AttemptAnswerModel as Answer, QuizAttemptModel as Attempt,
)


def history(db, user_id):
    events = union_all(
        select(Study.question_id, Study.is_correct, Study.answered_at, literal(0), Study.id)
        .where(Study.user_id == user_id),
        select(Answer.question_id, Answer.is_correct, Attempt.finished_at, literal(1), Answer.id)
        .join(Attempt, Attempt.id == Answer.attempt_id)
        .where(Attempt.user_id == user_id, Attempt.finished_at.isnot(None),
               Answer.selected_label != "")
    ).subquery()
    cols = list(events.c)
    return db.execute(select(*cols[:2]).order_by(*(c.desc() for c in cols[2:])))


def rounds(candidates, answers, user_id, general, limit=20):
    # Mais recente primeiro. Conta apenas as respostas desta conta.
    last = {}
    for age, (qid, correct) in enumerate(answers):
        last.setdefault(qid, (age, correct))
    groups = defaultdict(list)
    for qid, subject in candidates:
        if qid in last:
            age, correct = last[qid]
            if not correct and age < 20:
                continue
            rank = (2 if correct else 0, -age)
        else:
            rank = (1, 0)
        groups[subject if general else 0].append((rank, qid))

    # O sorteio é estável entre acessos e não depende da ordem do SQL.
    size = 5 if general else limit
    batches = []

    def order(item):
        rank, qid = item
        return rank, blake2b(f"fq:{user_id}:{qid}".encode(), digest_size=8).digest()

    for items in groups.values():
        items.sort(key=order)
        for i, item in enumerate(items):
            if i // size == len(batches):
                batches.append([])
            batches[i // size].append(item)
    for batch in batches:
        batch.sort(key=order)
    return [[qid for _, qid in batch] for batch in batches]
