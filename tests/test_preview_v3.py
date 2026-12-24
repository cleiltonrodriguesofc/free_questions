import unittest
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch


@unittest.skipUnless(find_spec("pymupdf"),"Prévia opcional requer PyMuPDF")
class PreviewTest(unittest.TestCase):
    def test_columns(self):
        from extract_v3 import keys
        self.assertEqual(keys([(0,10,30,"1."),(0,10,220,"2."),(0,11,60,"CORRETA"),
                               (0,11,250,"LETRA E")]),{1:[("C",True)],2:[("E",False)]})

    def test_cache(self):
        from extract_v3 import run
        with TemporaryDirectory() as temp, patch("extract_v3.preview",return_value=[]) as parse:
            p = Path(temp)
            a,b = p/"a.pdf", p/"b.pdf"
            a.write_bytes(b"test")
            b.write_bytes(a.read_bytes())
            with patch("builtins.print"):
                run([a,b],p/"out")
                run([a],p/"out")
            parse.assert_called_once()

    def test_identity(self):
        from extract_v3 import identity, fingerprint
        for raw, expected in [
            ("1. CEBRASPE / DPE-DF / 2022", ("CEBRASPE","DPE-DF",2022)),
            ("1. (CEBRASPE / PC-GO / 2016)", ("CEBRASPE","PC-GO",2016)),
            ("(CESPE / BANRISUL – 2022)", ("CESPE","BANRISUL",2022)),
            ("(FGV – BANCO DO BRASIL – 2023)", ("FGV","BANCO DO BRASIL",2023)),
            ("(CESPE – 2009 – INMETRO – Analista de Sistema)", ("CESPE","INMETRO",2009)),
        ]:
            self.assertEqual(identity(raw)[:3], expected)
        q = "(FGV / BB / 2023) Qual o resultado desta operação?"
        self.assertEqual(fingerprint(identity("1. "+q)), fingerprint(identity("35. "+q)))
        self.assertNotEqual(fingerprint(identity(q)), fingerprint(identity(q+" Outra operação.")))

    def test_repeated_number_needs_confirmation(self):
        from extract_v3 import preview, fitz
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for confirmed in (False,True):
                path = root / f"{confirmed}.pdf"
                with fitz.open() as doc:
                    page = doc.new_page()
                    first = "1. (FGV / BB / 2023) Primeira afirmação para o teste."
                    other = "1. (FGV / BB / 2023) Segunda afirmação para o teste."
                    text = [first, "Comentários:", "Questão incorreta."]
                    if confirmed:
                        text += [other,"Comentários:","Questão correta."]
                    text += ["LISTA DE QUESTÕES - TESTE",first,other,"GABARITO","1. INCORRETA 2. CORRETA"]
                    for i,line in enumerate(text):
                        page.insert_text((60,90+i*24),line)
                    doc.save(path)
                result = preview(path,root)
                self.assertEqual([q["answer"] for q in result],["E","C" if confirmed else None])
                self.assertEqual(result[1]["position"],2)
                self.assertEqual(result[1]["number"],1)
