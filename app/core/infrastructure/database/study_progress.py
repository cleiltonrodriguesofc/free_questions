"""Indicadores a partir de respostas gravadas, não do tamanho dos simulados."""
import os
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select, union_all

from app.core.infrastructure.database.models import (
    AttemptAnswerModel as QuizAnswer, QuestionModel, QuizAttemptModel as Attempt,
    SpacedReviewModel, StudyAnswerModel as BankAnswer, StudyGoalModel, SubjectModel,
)

STUDY_TZ = ZoneInfo(os.getenv("STUDY_TIMEZONE", "America/Rio_Branco"))


def get_progress(db, user_id):
    answers = union_all(
        select(BankAnswer.question_id.label("qid"), BankAnswer.is_correct.label("correct"),
               BankAnswer.answered_at.label("answered_at")).where(BankAnswer.user_id == user_id),
        select(QuizAnswer.question_id, QuizAnswer.is_correct, Attempt.finished_at)
        .join(Attempt, Attempt.id == QuizAnswer.attempt_id)
        .where(Attempt.user_id == user_id, Attempt.finished_at.is_not(None)),
    ).subquery()
    rows = db.execute(select(answers.c.correct, answers.c.answered_at, SubjectModel.id,
                             SubjectModel.name, QuestionModel.topic)
                      .join(QuestionModel, QuestionModel.id == answers.c.qid)
                      .join(SubjectModel, SubjectModel.id == QuestionModel.subject_id))
    today = datetime.now(STUDY_TZ).date()
    by_day, by_subject, by_topic = Counter(), defaultdict(Counter), defaultdict(Counter)
    total = correct_total = 0
    for correct, stamp, sid, subject, topic in rows:
        day = stamp.replace(tzinfo=timezone.utc).astimezone(STUDY_TZ).date()
        by_day[day] += 1
        total += 1
        correct_total += int(correct)
        by_subject[sid, subject]["total"] += 1
        by_subject[sid, subject]["correct"] += int(correct)
        if topic and topic.strip():
            by_topic[sid, subject, topic]["total"] += 1
            by_topic[sid, subject, topic]["correct"] += int(correct)

    def pct(correct, count):
        return round(100 * correct / count) if count else None

    subjects = [dict(id=sid, name=name, **tally, pct=pct(tally["correct"], tally["total"]))
                for (sid, name), tally in by_subject.items()]
    subjects.sort(key=lambda row: (row["pct"], -row["total"], row["name"]))
    topics = [dict(id=sid, subject=name, name=topic, **tally, pct=pct(tally["correct"], tally["total"]))
              for (sid, name, topic), tally in by_topic.items()]
    topics.sort(key=lambda row: (row["pct"], -row["total"], row["name"]))
    week = []
    days = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]
    for i in range(6, -1, -1):
        day = today - timedelta(days=i)
        week.append({"label": days[day.weekday()], "date": day.strftime("%d/%m"),
                     "count": by_day[day], "today": day == today})
    peak = max(1, *(day["count"] for day in week))
    for day in week:
        day["height"] = 100 * day["count"] / peak
    goal = db.get(StudyGoalModel, user_id)
    target = goal.daily_target if goal else 20
    due = (db.query(SpacedReviewModel.question_id)
           .filter(SpacedReviewModel.user_id == user_id, SpacedReviewModel.next_review_date <= datetime.utcnow())
           .distinct().count())
    return {
        "total": total, "correct": correct_total, "pct": pct(correct_total, total),
        "today": by_day[today], "target": target, "remaining": max(0, target - by_day[today]),
        "week": week, "week_total": sum(day["count"] for day in week), "due": due, "subjects": subjects,
        "topics": topics, "focus": next((s for s in subjects if s["total"] >= 3), None),
    }
