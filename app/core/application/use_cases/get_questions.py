from app.core.infrastructure.database.grading import active
from typing import Optional

from sqlalchemy.orm import Session, selectinload

from app.core.infrastructure.database.models import QuestionModel, SubjectModel


class GetQuestionsUseCase:
    def __init__(self, db: Session, ids=None):
        self.ids = ids
        self.db = db

    def filtered(self, query, subject_id=None, topic=None, source=None):
        if self.ids is not None:
            query = query.filter(QuestionModel.id.in_(self.ids))
        if subject_id is not None:
            query = query.filter(QuestionModel.subject_id == subject_id)
        if topic:
            query = query.filter(QuestionModel.topic == topic)
        if source:
            query = query.filter(QuestionModel.source == source)
        return active(query)

    def execute(
        self,
        page: int = 1,
        limit: int = 20,
        subject_id: Optional[int] = None,
        topic: Optional[str] = None,
        source: Optional[str] = None,
    ):
        query = self.filtered(self.db.query(QuestionModel), subject_id, topic, source)
        total = query.count()
        total_pages = (total + limit - 1) // limit
        page = min(page, total_pages or 1)
        questions = (
            query.options(selectinload(QuestionModel.options), selectinload(QuestionModel.subject))
            .order_by(QuestionModel.id)
            .offset((page - 1) * limit)
            .limit(limit)
            .all()
        )
        return {"items": questions, "total": total, "page": page, "limit": limit, "total_pages": total_pages}

    def list_topics(self, subject_id=None):
        topics = self.filtered(self.db.query(QuestionModel.topic), subject_id=subject_id)
        return [value for (value,) in topics.filter(QuestionModel.topic != "").distinct()
                .order_by(QuestionModel.topic).all() if value.strip()]

    def get_filter_options(self, subject_id=None):
        subjects = self.db.query(SubjectModel).order_by(SubjectModel.name).all()
        sources = self.db.query(QuestionModel.source).filter(QuestionModel.source != "").distinct()
        if self.ids is not None:
            subjects = self.db.query(SubjectModel).filter(SubjectModel.id.in_(
                self.filtered(self.db.query(QuestionModel.subject_id)))).order_by(SubjectModel.name).all()
            sources = self.filtered(sources)
        return {
            "subjects": subjects,
            "sources": [value for (value,) in sources.order_by(QuestionModel.source).all()],
            "topics": self.list_topics(subject_id),
        }

