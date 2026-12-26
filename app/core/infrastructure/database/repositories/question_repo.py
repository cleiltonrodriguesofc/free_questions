from app.core.infrastructure.database.grading import active, resolve
from typing import Optional
from sqlalchemy.orm import Session
from sqlalchemy import func, text

from app.core.domain.interfaces.repositories import (
    IQuestionRepository, ISubjectRepository, IUserRepository
)
from app.core.domain.entities.question import Question, Option, Subject, User
from app.core.infrastructure.database.models import (
    QuestionModel, OptionModel, SubjectModel, UserModel
)


def scorable_questions(query):
    valid_key = (OptionModel.__table__.select()
                 .with_only_columns(OptionModel.question_id)
                 .where(OptionModel.is_correct.is_(True))
                 .group_by(OptionModel.question_id)
                 .having(func.count() == 1))
    return active(query).filter(QuestionModel.id.in_(valid_key))


# ─── Question Repository ─────────────────────────────────────────────────────

class SqliteQuestionRepository(IQuestionRepository):
    def __init__(self, db: Session):
        self._db = db

    def _to_entity(self, m: QuestionModel) -> Question:
        decision = resolve(m)
        opts = [
            Option(id=o.id, question_id=o.question_id, label=o.label,
                   text=o.text, is_correct=o.label == decision["correct_label"])
            for o in sorted(m.options, key=lambda x: x.label)
        ]
        q = Question(
            id=m.id,
            subject_id=m.subject_id,
            statement=m.statement,
            explanation=decision["explanation"],
            difficulty=m.difficulty or "médio",
            source=m.source or "",
            year=m.year,
            topic=m.topic or "",
            created_at=m.created_at,
            options=opts,
        )
        if m.subject:
            q.subject = Subject(
                id=m.subject.id,
                name=m.subject.name,
                slug=m.subject.slug,
                phase=m.subject.phase,
                day=m.subject.day,
                description=m.subject.description or "",
            )
        return q

    def get_by_id(self, question_id: int) -> Optional[Question]:
        m = self._db.query(QuestionModel).filter_by(id=question_id).first()
        return self._to_entity(m) if m else None

    def list_by_subject(self, subject_id: int, limit: int = 100) -> list[Question]:
        rows = (
            active(self._db.query(QuestionModel))
            .filter_by(subject_id=subject_id)
            .limit(limit)
            .all()
        )
        return [self._to_entity(r) for r in rows]

    def list_random(self, limit: int, subject_id: Optional[int] = None, topic: Optional[str] = None) -> list[Question]:
        q = scorable_questions(self._db.query(QuestionModel))
        if subject_id:
            q = q.filter_by(subject_id=subject_id)
        if topic:
            q = q.filter(QuestionModel.topic == topic)
        rows = q.order_by(func.random()).limit(limit).all()
        return [self._to_entity(r) for r in rows]

    def general_round(self, user_id):
        from app.core.application.use_cases.get_questions import GetQuestionsUseCase
        batch = GetQuestionsUseCase(self._db).execute(user_id=user_id)
        return [self._to_entity(row) for row in batch["items"]]

    def list_random_multi(self, selections: dict[int, int]) -> list[Question]:
        """Busca N questões aleatórias de cada subject_id. selections = {subject_id: count}."""
        import random
        all_questions: list[Question] = []
        for subject_id, count in selections.items():
            if count <= 0:
                continue
            rows = (
                scorable_questions(self._db.query(QuestionModel))
                .filter_by(subject_id=subject_id)
                .order_by(func.random())
                .limit(count)
                .all()
            )
            all_questions.extend(self._to_entity(r) for r in rows)
        random.shuffle(all_questions)
        return all_questions

    def count_by_subject(self, subject_id: int) -> int:
        return scorable_questions(self._db.query(func.count(QuestionModel.id))).filter_by(subject_id=subject_id).scalar() or 0

    def list_topics_by_subject(self, subject_id: int) -> list[dict]:
        """Retorna tópicos distintos de uma disciplina com contagem de questões."""
        rows = (
            scorable_questions(self._db.query(
                QuestionModel.topic,
                func.count(QuestionModel.id).label("count")
            ))
            .filter(
                QuestionModel.subject_id == subject_id,
                QuestionModel.topic.isnot(None),
                QuestionModel.topic != "",
            )
            .group_by(QuestionModel.topic)
            .order_by(func.count(QuestionModel.id).desc())
            .all()
        )
        return [{"topic": r.topic, "count": r.count} for r in rows]

    def save(self, data: dict) -> Question:
        opts_data = data.pop("options", [])
        m = QuestionModel(**data)
        self._db.add(m)
        self._db.flush()
        for o in opts_data:
            self._db.add(OptionModel(question_id=m.id, **o))
        self._db.commit()
        self._db.refresh(m)
        return self._to_entity(m)


# ─── Subject Repository ───────────────────────────────────────────────────────

class SqliteSubjectRepository(ISubjectRepository):
    def __init__(self, db: Session):
        self._db = db

    def _to_entity(self, m: SubjectModel) -> Subject:
        count = active(self._db.query(func.count(QuestionModel.id))).filter_by(subject_id=m.id).scalar() or 0
        return Subject(
            id=m.id, name=m.name, slug=m.slug,
            phase=m.phase, day=m.day,
            description=m.description or "",
            question_count=count,
        )

    def list_all(self) -> list[Subject]:
        rows = self._db.query(SubjectModel).order_by(SubjectModel.phase, SubjectModel.day).all()
        return [self._to_entity(r) for r in rows]

    def get_by_id(self, subject_id: int) -> Optional[Subject]:
        m = self._db.query(SubjectModel).filter_by(id=subject_id).first()
        return self._to_entity(m) if m else None

    def get_by_slug(self, slug: str) -> Optional[Subject]:
        m = self._db.query(SubjectModel).filter_by(slug=slug).first()
        return self._to_entity(m) if m else None


# ─── User Repository ──────────────────────────────────────────────────────────

class SqliteUserRepository(IUserRepository):
    def __init__(self, db: Session):
        self._db = db

    def _to_entity(self, m: UserModel) -> User:
        return User(id=m.id, username=m.username, hashed_password=m.hashed_password, created_at=m.created_at)

    def get_by_username(self, username: str) -> Optional[User]:
        m = self._db.query(UserModel).filter_by(username=username).first()
        return self._to_entity(m) if m else None

    def get_by_id(self, user_id: int) -> Optional[User]:
        m = self._db.query(UserModel).filter_by(id=user_id).first()
        return self._to_entity(m) if m else None

    def create(self, username: str, hashed_password: str) -> User:
        m = UserModel(username=username, hashed_password=hashed_password)
        self._db.add(m)
        self._db.commit()
        self._db.refresh(m)
        return self._to_entity(m)

