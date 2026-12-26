"""O gabarito importado permanece intacto, inclusive quando a banca o contradiz."""
import hashlib
import json
import unicodedata
from .models import AnswerReview

STATUSES = {"audited": "Gabarito conferido na auditoria", "unverified": "Sem confirmação oficial", "final": "Definitivo",
            "changed": "Alterado pela banca", "void": "Anulada", "pending": "Em revisão"}
BLOCKED = ("void", "pending")


def signature(question):
    def clean(s):
        return " ".join(unicodedata.normalize("NFC", s).split())
    values = [clean(question.statement), sorted((o.label, clean(o.text)) for o in question.options)]
    return hashlib.sha256(json.dumps(values, ensure_ascii=False).encode()).hexdigest()


# Caderno 566_SEED_030_01, questão 12. Identidade integral, independente do ID local.
SEED = "7402977f91cea2ef88d0bcc75c5fed6a4a3d96a64d5c9c3d10985f8734f7c6a4"
SEED_URL = "https://cdn.cebraspe.org.br/concursos/seed_pr_20_professor/arquivos/GAB_DEFINITIVO_566_SEED_030_01.PDF"


def resolve(question):
    review = question.review_key or AnswerReview(status="unverified")
    imported = [o.label for o in question.options if o.is_correct]
    original = imported[0] if len(imported) == 1 else None
    labels = {o.label for o in question.options}
    status, official, source = review.status, review.official, review.source
    technical, rationale = review.technical, review.rationale
    if status == "unverified" and question.year == 2021 and signature(question) == SEED:
        status, official, source = "final", "A", "Cebraspe · 566_SEED_030_01 · questão 12 · " + SEED_URL
        if not technical:
            technical, rationale = "A", "Pilha segue LIFO. O último elemento inserido é o primeiro retirado."
    if status == "audited" and original == official and source:
        key = original
    elif status in ("final", "changed") and official in labels and source:
        key = official
    elif status == "unverified":
        key = original
    else:
        key = None
    lines = [STATUSES.get(status, "Em revisão")]
    if official and source and status in ("final", "changed"):
        lines.append(f"Gabarito oficial · {official}")
    if original and (original != official or not official):
        lines.append(f"Gabarito importado · {original}")
    if source:
        lines.append(f"Fonte · {source}")
    if technical:
        lines.append(f"Resposta técnica · {technical}")
        if official and technical != official:
            lines.append("Divergência técnica. Vale a resposta oficial para a pontuação.")
    if rationale:
        lines.append(rationale)
    if review.teacher_comment:
        lines.append("Comentário do professor · " + (review.comment_source or "Apostila"))
        lines.append(review.teacher_comment)
    if question.explanation:
        lines.append(question.explanation)
    return {"correct_label": key, "explanation": "\n".join(lines),
            "status": status, "official": official, "technical": technical, "source": source}


def active(query):
    from .models import QuestionModel
    from .models import OptionModel
    from .training import SOURCE
    from .fgv import KEY_URL, mapping
    from sqlalchemy import select, func
    verified = (select(AnswerReview.question_id)
                .join(OptionModel, OptionModel.question_id == AnswerReview.question_id)
                .where(((AnswerReview.status == "audited") & (AnswerReview.source == SOURCE)) |
                       ((AnswerReview.status == "final") & (AnswerReview.source == KEY_URL) &
                        AnswerReview.question_id.in_(set(mapping(0)) | set(mapping(1)))),
                       OptionModel.is_correct.is_(True),
                       (AnswerReview.technical.is_(None) | (AnswerReview.technical == AnswerReview.official)))
                .group_by(AnswerReview.question_id, AnswerReview.official)
                .having(func.count() == 1, func.min(OptionModel.label) == AnswerReview.official))
    return query.filter(QuestionModel.id.in_(verified))
