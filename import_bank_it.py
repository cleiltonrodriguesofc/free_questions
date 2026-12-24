"""Importa um lote local autorizado. Sem --apply, apenas simula."""
import argparse
import json
from pathlib import Path

BANKS = ("BNB", "BASA", "BB", "Caixa")


def parse(row):
    bank = row["bank"]
    if bank not in BANKS:
        raise ValueError("Instituição inválida")
    year = row.get("year")
    if row["kind"] == "prova":
        if type(year) is not int or not 1900 <= year <= 2100 or not row["reference"].strip():
            raise ValueError("Informe ano e referência da prova")
        origin = f"Prova {year} · {row['reference'].strip()}"
    elif row["kind"] == "apostila" and row["reference"].strip():
        origin = "Apostila · " + row["reference"].strip()
    elif row["kind"] == "autoral" and year is None:
        origin = "Autoral"
    else:
        raise ValueError("Origem ou ano inválido")
    source = f"TI · {bank} · {origin}"
    topic = row["topic"].strip()
    statement = row["statement"].strip()
    choices = [s.strip() for s in row["options"]] if isinstance(row["options"], list) else []
    labels = "CE" if choices == ["Certo", "Errado"] else "ABCDE"[:len(choices)]
    if (not topic or not statement or max(len(source), len(topic)) > 120
            or not 2 <= len(choices) <= 5 or not all(choices)
            or len(set(choices)) != len(choices) or row["answer"] not in list(labels)):
        raise ValueError("Confira assunto, enunciado, alternativas e gabarito")
    return source, topic, statement, year, dict(zip(labels, choices))


def import_rows(db, rows):
    from app.core.infrastructure.database.models import SubjectModel, QuestionModel, OptionModel
    count = 0
    for i, row in enumerate(rows, 1):
        if row.get("review") is not None and row["review"] is not False:
            raise ValueError(f"Questão {i} aguarda revisão")
        try:
            source, topic, statement, year, choices = parse(row)
        except (KeyError, TypeError, ValueError, AttributeError) as exc:
            raise ValueError(f"Questão {i} inválida: {exc}") from exc
        slug = "ti-bancaria-" + row["bank"].lower()
        subject = db.query(SubjectModel).filter_by(slug=slug).one_or_none()
        if subject is None:
            subject = SubjectModel(slug=slug, name="TI bancária · " + row["bank"],
                                   phase="TI bancária", day=BANKS.index(row["bank"]) % 3 + 1)
            db.add(subject)
            db.flush()
        existing = db.query(QuestionModel).filter_by(subject_id=subject.id, source=source,
                                                     statement=statement).first()
        options = {(k, v, k == row["answer"]) for k, v in choices.items()}
        if existing:
            if options != {(o.label, o.text, o.is_correct) for o in existing.options}:
                raise ValueError(f"Questão {i} conflita com o cadastro")
            continue
        db.add(QuestionModel(subject_id=subject.id, source=source, topic=topic,
                             statement=statement, year=year, explanation=row.get("explanation", ""),
                             options=[OptionModel(label=k, text=v, is_correct=correct)
                                      for k, v, correct in sorted(options)]))
        db.flush()
        count += 1
    return count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    rows = json.loads(args.file.read_text(encoding="utf-8"))
    if not isinstance(rows, list) or not rows:
        parser.error("Informe uma lista JSON não vazia")
    from dotenv import load_dotenv
    load_dotenv()
    from app.core.infrastructure.database.session import SessionLocal, init_db
    if args.apply:
        init_db()
    with SessionLocal() as db:
        count = import_rows(db, rows)
        if args.apply:
            db.commit()
        else:
            db.rollback()
        print("Importadas" if args.apply else "Simulação, novas questões", count)
