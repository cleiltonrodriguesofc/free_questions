"""Curadoria local. Nenhum texto extraído vira gabarito oficial automaticamente."""
import argparse
import json
from pathlib import Path
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.infrastructure.database.grading import signature, resolve, STATUSES
from app.core.infrastructure.database.models import AnswerReview, ImportedQuestion, QuestionModel

FIELDS = ("status", "official", "source", "technical", "rationale", "teacher_comment", "comment_source")


def catalog(db, candidates, ids, include_all=False):
    by_key = {r["fingerprint"]: r for r in candidates}
    query = select(QuestionModel, ImportedQuestion).outerjoin(ImportedQuestion).options(
        selectinload(QuestionModel.options))
    if ids:
        query = query.where(QuestionModel.id.in_(ids))
    query = query.order_by(QuestionModel.id)
    result = []
    for q, origin in db.execute(query):
        candidate = by_key.get(origin.fingerprint) if origin else None
        if not candidate and not ids and not include_all:
            continue
        fields = {name: getattr(q.review_key, name, None) for name in FIELDS}
        fields["status"] = fields["status"] or "unverified"
        notes = []
        if candidate:
            documents = {s["document"].split("-")[-1] for s in origin.origins}
            notes = [c for c in candidate["comments"] if c["document"].split("-")[-1] in documents]
        result.append(dict(id=q.id, signature=signature(q), statement=q.statement,
                           options={o.label: o.text for o in q.options}, current=resolve(q),
                           year=q.year, source=q.source, topic=q.topic,
                           fingerprint=origin.fingerprint if origin else None,
                           origins=origin.origins if origin else [],
                           candidates=notes, flagged=bool(candidate and candidate["flagged"]),
                           approved=False, review=fields))
    return result


def apply_reviews(db, records):
    seen = set()
    for item in records:
        if item.get("approved") is not True:
            continue
        q = db.get(QuestionModel, item["id"], with_for_update=True)
        if not q or q.id in seen or signature(q) != item["signature"] or item["current"] != resolve(q):
            raise ValueError(f"Questão ausente, repetida ou alterada · {item['id']}")
        seen.add(q.id)
        fields = {k: (item["review"][k] or "").strip() or None for k in FIELDS}
        options = {o.label for o in q.options}
        status = fields["status"]
        if status not in STATUSES:
            raise ValueError("Situação inválida")
        if status in ("final", "changed", "void") and not fields["source"]:
            raise ValueError("Falta a fonte oficial")
        if status in ("final", "changed"):
            if fields["official"] not in options:
                raise ValueError("Alternativa oficial inválida")
        elif fields["official"]:
            raise ValueError("Somente gabaritos definitivos ou alterados recebem letra oficial")
        if fields["technical"] and (fields["technical"] not in options or not fields["rationale"]):
            raise ValueError("Confira a alternativa técnica e sua justificativa")
        if fields["teacher_comment"] and not fields["comment_source"]:
            raise ValueError("Informe apostila e página")
        if not q.review_key:
            q.review_key = AnswerReview()
        for name, value in fields.items():
            setattr(q.review_key, name, value)
    db.flush()
    return len(seen)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--comments", type=Path)
    parser.add_argument("--ids", type=int, nargs="+")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    from dotenv import load_dotenv
    load_dotenv()
    from app.core.infrastructure.database.session import SessionLocal
    with SessionLocal() as db:
        if args.comments or args.ids or args.all:
            if args.apply:
                parser.error("Exporte antes de aplicar")
            candidates = json.loads(args.comments.read_text(encoding="utf8")) if args.comments else []
            rows = catalog(db, candidates, args.ids, include_all=args.all)
            with args.file.open("x", encoding="utf8") as out:
                json.dump(rows, out, indent=2, ensure_ascii=False)
            print("Para conferência", len(rows))
        else:
            count = apply_reviews(db, json.loads(args.file.read_text(encoding="utf8")))
            if args.apply:
                db.commit()
            else:
                db.rollback()
            print("Gravadas" if args.apply else "Simulação revertida", count)


if __name__ == "__main__":
    main()
