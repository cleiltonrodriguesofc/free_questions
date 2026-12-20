from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.core.infrastructure.database.models import SpacedReviewModel


def schedule_review(db: Session, user_id: int, question_id: int, is_correct: bool) -> None:
    now = datetime.utcnow()
    review = (db.query(SpacedReviewModel)
              .filter_by(user_id=user_id, question_id=question_id)
              .order_by(SpacedReviewModel.id).first())
    if review is None:
        if not is_correct:
            db.add(SpacedReviewModel(user_id=user_id, question_id=question_id, interval_days=1,
                                     next_review_date=now + timedelta(days=1)))
        return

    if is_correct:
        if review.next_review_date > now:
            return
        intervals = (1, 3, 7, 15, 30)
        interval = next((days for days in intervals if days > review.interval_days), 30)
    else:
        interval = 1
    review.interval_days = interval
    review.next_review_date = now + timedelta(days=interval)
