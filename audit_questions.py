"""Inspeção local, sem carregar .env e sem gravar no SQLite."""
import re
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path


def flags(statement, options):
    reasons = []
    text = statement or ""
    if not text.startswith("Texto de apoio:") and re.search(
            r"\b(?:no|do|ao|segundo o|com base no|de acordo com o|o)\s+texto\b|"
            r"\b(?:parágrafo|trecho destacado|texto (?:I|II|acima|anterior|base))\b",
            text, re.I):
        reasons.append("conferir texto de apoio")
    if re.search(r"\b(?:figura|gráfico|imagem|tabela a seguir|diagrama)\b", text, re.I):
        reasons.append("conferir figura ou tabela")
    full = "\n".join([text, *options])
    if re.search(r"(?im)^\s*(?:questão\s+\d+|\d{1,3}[.)]\s+\S|[a-e]\)\s+)|"
                 r"\bgabarito\s*:", full):
        reasons.append("possível questão emendada")
    if re.search(r"[A-Za-zÀ-ÖØ-öø-ÿ]{23,}", full):
        reasons.append("palavra longa ou sem espaços")
    if len(text.strip()) < 15:
        reasons.append("enunciado curto")
    return reasons


def audit():
    counts = Counter()
    examples = defaultdict(list)
    options = defaultdict(list)
    with sqlite3.connect(Path("study.db").resolve().as_uri() + "?mode=ro", uri=True) as db:
        for qid, label, text, correct in db.execute(
                "SELECT question_id,label,text,is_correct FROM options ORDER BY id"):
            options[qid].append((label, text or "", correct))
        total = flagged = 0
        for qid, stmt in db.execute("SELECT id,statement FROM questions ORDER BY id"):
            total += 1
            opts = options[qid]
            reasons = flags(stmt, [o[1] for o in opts])
            if sum(bool(o[2]) for o in opts) != 1:
                reasons.append("gabarito ausente ou múltiplo")
            if len(set(o[0] for o in opts)) != len(opts) or not 2 <= len(opts) <= 5:
                reasons.append("alternativas irregulares")
            flagged += bool(reasons)
            counts.update(reasons)
            for reason in reasons:
                if len(examples[reason]) < 5:
                    examples[reason].append(qid)
    print("Questões:", total, "Sinalizadas:", flagged)
    for reason, number in counts.most_common():
        print(reason, number, "IDs de exemplo:", examples[reason])


if __name__ == "__main__":
    audit()
