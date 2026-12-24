import json
from pathlib import Path
import unittest

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.infrastructure.database.models import Base, QuestionModel, SubjectModel
from app.core.application.use_cases.get_questions import GetQuestionsUseCase
from import_bank_it import import_rows


class BankTest(unittest.TestCase):
    def test_bank_filters_and_rollback(self):
        engine = create_engine("sqlite://")
        Base.metadata.create_all(engine)
        rows = json.loads((Path(__file__).resolve().parents[1] / "ti_bancaria.json").read_text("utf8"))
        with Session(engine, autoflush=False) as db:
            self.assertEqual(import_rows(db, rows), 12)
            db.commit()
            self.assertEqual(import_rows(db, rows), 0)
            self.assertEqual(db.query(SubjectModel).count(), 4)
            for subject in db.query(SubjectModel):
                result = GetQuestionsUseCase(db).execute(subject_id=subject.id)
                self.assertEqual(result["total"], 3)
                for item in result["items"]:
                    self.assertEqual(sum(o.is_correct for o in item.options), 1)
                    self.assertTrue(item.source.endswith("Autoral"))
            with self.assertRaises(ValueError):
                import_rows(db, [dict(rows[0], kind="prova", year=2024, reference="Teste"),
                                 dict(rows[0], answer="C")])
            db.rollback()
            self.assertEqual(db.query(QuestionModel).count(), 12)
