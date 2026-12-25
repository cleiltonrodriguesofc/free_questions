from types import SimpleNamespace

from app.core.infrastructure.database.grading import resolve

def question():
    return SimpleNamespace(
        statement="(Ministério da Economia – Análise de processo de negócio - 2020) Com relação à notação BPMN,\njulgue os itens subsequentes.\nDentro de um fluxograma, uma decisão é representada por um losango com duas setas — uma\nrepresenta verdadeiro para a decisão, e a outra, falso.",
        year=2020, review_key=None, explanation="",
        options=[SimpleNamespace(label="C", text="Certo", is_correct=False),
                 SimpleNamespace(label="E", text="Errado", is_correct=True)],
    )

def test_bpmn_official_overrides_imported():
    q = question()
    result = resolve(q)
    assert result["status"] == "final"
    assert result["correct_label"] == "C"
    assert "item 74" in result["source"]
    assert q.options[1].is_correct is True

def test_no_match_for_modified_statement():
    q = question()
    q.statement += " Sempre."
    assert resolve(q)["status"] == "unverified"
    assert resolve(q)["correct_label"] == "E"

def test_no_match_for_modified_year():
    q = question()
    q.year = 2021
    assert resolve(q)["status"] == "unverified"
