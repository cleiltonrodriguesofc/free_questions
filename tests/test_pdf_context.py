import unittest
import tempfile
from pathlib import Path
from app.core.infrastructure.seeds import pdf_extractor_v2 as pdf
from unittest.mock import patch


def read(text):
    with patch.object(pdf, "_extract_pages", return_value=[text]), \
         patch.object(pdf, "extract_lesson_topic", return_value="Teste"):
        return pdf.extract_questions_from_pdf(__file__)


class Context(unittest.TestCase):
    def test_shared(self):
        passage = "Um texto com várias palavras para a leitura do candidato. " * 3
        result = read("Lista de questões\nTexto para as questões 1 a 2\n" +
                      passage + "\n1. Qual é o assunto do texto?\na) banco\nb) casa\n"
                      "Questão 2\nsegundo o texto, quem deve ler?\na) fiscal\nb) candidato\n"
                      "3. Qual é a função de cliente.id?\na) teste\nb) outro\n"
                      "GABARITO\n1 A 2 B 3 A")
        self.assertEqual(len(result), 3)
        for q in result[:2]:
            self.assertIn(passage.strip(), q["statement"])
        self.assertEqual(result[0]["options"][1]["text"], "casa")
        self.assertEqual(result[2]["statement"], "Qual é a função de cliente.id?")
        self.assertTrue(result[1]["options"][1]["is_correct"])

    def test_commented(self):
        rows = read("1. Quem pode consultar esta tabela?\na) Ana\nb) Rui\nGabarito: A\n"
                    "2 – quem possui acesso ao sistema?\na) Ana\nb) Rui\nGabarito: B")
        self.assertEqual(len(rows), 2)
        self.assertTrue(rows[1]["options"][1]["is_correct"])

    def test_bad_keys(self):
        self.assertFalse(pdf._extract_gabarito_table("GABARITO\n1 A 1 B"))
        self.assertFalse(pdf._extract_gabarito_table("1. A consulta SQL deve retornar dados"))

    def test_requires_review(self):
        from audit_questions import flags
        self.assertTrue(flags("Segundo o texto, qual é a resposta?", []))
        self.assertTrue(flags("O candidato deve escolher a opção.", ["opção\n2. Outra pergunta"]))
        self.assertTrue(flags("Estaspalavrasestãotodasemendadas", []))
        self.assertFalse(flags("Texto de apoio:\nUm exemplo.\n\nQuestão:\nSegundo o texto, quem lê?", []))
