from app.core.infrastructure.seeds.pdf_extractor_v2 import _topic_from_index


def test_index_keeps_words_and_ignores_preamble():
    text = ("Sumário\n1. Apresentação .......... 3\n"
            "2. Banco de Dados e BI .......... 5\n3. Questões comentadas .......... 20")
    assert _topic_from_index(text) == "Banco de Dados e BI"


def test_index_does_not_use_dates_or_text_outside_index():
    assert _topic_from_index("3. Banco de Dados e BI .......... 5") is None
    assert _topic_from_index("Índice\n10 de maio de 2024 ....... 5\nQuestões ........ 6") is None
