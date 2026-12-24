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
