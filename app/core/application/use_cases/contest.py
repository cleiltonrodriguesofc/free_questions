"""BNB, edital 1/2022, item 14.2. Triagem temática por disciplina e tópico."""
import re
import unicodedata

PROFILES = {"bnb-dev": "BNB · Desenvolvimento de Sistemas",
            "bnb-infra": "BNB · Infraestrutura e Segurança da Informação"}
COMMON = {"portugues", "lingua portuguesa", "raciocinio logico e quantitativo", "raciocinio logico"}
AREAS = {
    "bnb-dev": {"logica de programacao", "arquitetura de software", "engenharia de software",
                "linguagens e tecnologias de programacao", "desenvolvimento de sistemas"},
    "bnb-infra": {"arquitetura de computadores", "seguranca da informacao", "sistemas operacionais",
                  "redes de computadores", "armazenamento de dados", "gestao de ti", "devops",
                  "containers de aplicacao", "infraestrutura e seguranca da informacao"},
}
SHARED = {"banco de dados", "bancos de dados", "computacao em nuvem", "devops e arquitetura"}


def normalize(value):
    return " ".join(unicodedata.normalize("NFKD", value or "").encode("ascii", "ignore").decode().lower().split())


def matches(profile, subject, topic):
    name, topic = normalize(subject), normalize(topic)
    if name in COMMON | SHARED | AREAS[profile]:
        return True
    if name == "estatistica":
        return bool(re.search(r"probabilidade|combinatoria|contagem", topic))
    if name == "raciocinio logico e matematica":
        return bool(re.search(r"logic|proposi|conjunt|probabil|contagem|combinatoria|matriz|matrizes|geometr|aritmet|argument|equivalencia", topic))
    if name == "bancos de dados e bi":
        return not re.search(r"\bbi\b|business intelligence|olap|data warehouse|minera[c]ao de dados", topic)
    return False


def education(header, year):
    """Somente indicações explícitas no cabeçalho ou prova exclusiva de TI do BNB."""
    line = header.splitlines()[0] if header else ""
    if ")" in line:
        line = line.split(")", 1)[0]
    line = normalize(line)
    if not re.search(r"[/–-]|\b(?:cespe|cebraspe|fgv|fcc|cesgranrio)\b", line):
        return "unknown"
    if re.search(r"nivel (medio|fundamental)|ensino (medio|fundamental)", line):
        return "lower"
    if re.search(r"nivel superior|ensino superior|pos-graduacao|\bmestrado\b|\bdoutorado\b", line):
        return "higher"
    if year == 2022 and re.search(r"\bbnb\b|banco do nordeste", line):
        return "higher"
    return "unknown"


def band(n, hits):
    if n < 5:
        return "unknown"
    return "hard" if hits * 2 < n else "medium" if hits * 5 < n * 4 else "easy"


def performance(db):
    from sqlalchemy import select, union_all, func, Integer, cast
    from app.core.infrastructure.database.models import (
        StudyAnswerModel as A, QuizAttemptModel as Q, AttemptAnswerModel as R,
    )
    answers = union_all(
        select(A.user_id.label("uid"), A.question_id.label("qid"), A.answered_at.label("stamp"),
               A.is_correct.label("hit"), A.id.label("seq")),
        select(Q.user_id, R.question_id, Q.finished_at, R.is_correct, R.id)
        .join(Q, Q.id == R.attempt_id).where(Q.finished_at.is_not(None)),
    ).subquery()
    c = answers.c
    first = select(c.qid, c.hit, func.row_number().over(
        partition_by=(c.uid, c.qid), order_by=(c.stamp, c.seq, c.hit)).label("rn")).subquery()
    return {qid: band(n, hits) for qid, n, hits in db.execute(
        select(first.c.qid, func.count(), func.sum(cast(first.c.hit, Integer)))
        .where(first.c.rn == 1).group_by(first.c.qid))}


def selection(db, profile, schooling, difficulty):
    from sqlalchemy import func
    from app.core.infrastructure.database.models import QuestionModel as Q, SubjectModel as S
    rates = performance(db) if difficulty else {}
    rows = db.query(Q.id, S.name, Q.topic, func.substr(Q.statement, 1, 180), Q.year).join(S, S.id == Q.subject_id)
    ids = []
    for qid, name, topic, header, year in rows:
        if profile and not matches(profile, name, topic):
            continue
        if schooling and education(header, year) != schooling:
            continue
        level = rates.get(qid, "unknown")
        if difficulty == "medium" and level not in ("medium", "hard"):
            continue
        if difficulty and difficulty != "medium" and level != difficulty:
            continue
        ids.append(qid)
    return ids
