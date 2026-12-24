"""Extrai apostilas e gera um lote local para conferência antes da importação."""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

from app.core.infrastructure.seeds.pdf_extractor_v2 import extract_questions_from_pdf
from import_bank_it import BANKS, parse


def convert(q, bank, path):
    opts = q["options"]
    answer, = [o["label"] for o in opts if o["is_correct"]]
    source = q.get("source") or path.stem
    topic = q.get("topic")
    if not topic or topic == "Geral":
        topic = path.parent.name or path.stem
    row = dict(bank=bank, kind="apostila", reference=source[:90],
               topic=topic[:120], statement=q["statement"], year=q.get("year"),
               options=[o["text"] for o in opts], answer=answer,
               explanation=q.get("explanation", ""), file=str(path))
    from audit_questions import flags
    reasons = flags(row["statement"], row["options"])
    if reasons:
        row.update(review=True, reasons=reasons)
    choices = parse(row)[-1]
    if list(choices) != [o["label"] for o in opts]:
        raise ValueError("alternativas incompletas ou fora de ordem")
    return row


def collect(root, bank, pattern=None):
    seen, items, conflicts = set(), {}, set()
    for pdf in sorted(root.rglob("*")):
        if pdf.suffix.lower() != ".pdf" or pdf.is_symlink() or not pdf.is_file():
            continue
        rel = pdf.relative_to(root)
        if (any(p.lower() in ("prova", "provas", "gabaritos") for p in rel.parts)
                or re.search(r"\b(prova|gabarito)\b", pdf.stem, re.I)):
            print("Prova/gabarito separado:", rel)
            continue
        if pattern and not re.search(pattern, str(rel), re.I):
            continue
        try:
            digest = hashlib.sha256(pdf.read_bytes()).digest()
            if digest in seen:
                continue
            seen.add(digest)
            questions = extract_questions_from_pdf(pdf, source_label=pdf.stem)
        except Exception as exc:
            print("Falha na leitura:", rel, exc, file=sys.stderr)
            continue
        accepted = 0
        for q in questions:
            try:
                row = convert(q, bank, rel)
            except (ValueError, KeyError, TypeError, AttributeError):
                continue
            key = " ".join(row["statement"].casefold().split())
            old = items.get(key)
            if old and (old["options"], old["answer"]) != (row["options"], row["answer"]):
                conflicts.add(key)
            elif not old or (not old["explanation"] and row["explanation"]):
                items[key] = row
            accepted += 1
        print(rel, f"{accepted}/{len(questions)} com gabarito válido")
    print("Conflitos excluídos:", len(conflicts))
    return [v for k, v in items.items() if k not in conflicts]


def save(rows, path):
    if not rows:
        sys.exit("Nenhuma questão válida. Confira texto selecionável, filtros e gabarito.")
    print("Pendentes de revisão:", sum(bool(row.get("review")) for row in rows))
    with path.open("x", encoding="utf8") as out:
        json.dump(rows, out, ensure_ascii=False, indent=2)
    print(len(rows), "questões para revisar em", path)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("bank", choices=BANKS)
    cli.add_argument("root", type=Path)
    cli.add_argument("output", type=Path)
    cli.add_argument("--filter", help="Expressão regular sobre o caminho relativo")
    args = cli.parse_args()
    if not args.root.is_dir():
        cli.error("Pasta de materiais não encontrada")
    save(collect(args.root, args.bank, args.filter), args.output)
