import unittest
from extract_exam import extract, KEY, read_key
from extract_bank_it import convert
from import_bank_it import parse, import_rows


class ExtractionTest(unittest.TestCase):
    def test_ce(self):
        q = dict(statement="Uma afirmação para teste.", options=[
            dict(label="C", text="Certo", is_correct=False),
            dict(label="E", text="Errado", is_correct=True)])
        from pathlib import Path
        row = convert(q, "BNB", Path("SQL/aula.pdf"))
        self.assertEqual(parse(row)[-1]["E"], "Errado")
        q["options"][0]["is_correct"] = True
        with self.assertRaises(ValueError):
            convert(q, "BNB", Path("SQL/aula.pdf"))

    def test_exam(self):
        self.assertEqual(len(KEY), 70)
        self.assertEqual([i for i, a in enumerate(KEY, 51) if a == "X"], [87,104,117,120])
        key = read_key("1 A 2 X")
        rows = extract([(2, "1\nQual é a primeira letra?\n(A) A\n(B) B\n(C) C\n(D) D\n(E) E\n2 Anulada")],
                       key, "BB", 2023, "Teste", False)
        self.assertEqual(len(rows), 1)
        with self.assertRaises(ValueError):
            import_rows(None, rows)
        with self.assertRaises(ValueError):
            read_key("1 A 1 B")
