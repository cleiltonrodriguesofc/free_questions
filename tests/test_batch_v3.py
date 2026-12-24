import unittest
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory


@unittest.skipUnless(find_spec("pymupdf"),"Requer PyMuPDF")
class BatchTest(unittest.TestCase):
    def test_files(self):
        from batch_v3 import ROOTS, scan
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            for folder in ROOTS.values():
                target = base/folder
                target.mkdir()
                (target/"Apostila_grifada.pdf").write_bytes(b"one")
                (target/"Aula 05 - SQL.pdf").write_bytes(b"two")
                (target/"Aula 01_Resumo.pdf").write_bytes(b"three")
            groups = scan(base,ROOTS,[])
            self.assertEqual(len(groups),2)
            self.assertEqual([len(g) for g in groups.values()],[3,3])

    def test_duplicates_and_alerts(self):
        from batch_v3 import classify
        def item(body,answer="C",reason=None):
            return dict(statement="(FGV / BB / 2023) "+body,options=["Certo","Errado"],
                        answer=answer,images=["1.png"],page=1,position=1,section=1,
                        number=1,topic="Dados",board="FGV",organization="BB",year=2023,
                        fingerprint="test",reasons=[reason] if reason else [])
        s="Uma instrução SQL pode conter uma cláusula WHERE."
        clean,alerts=classify([("a",[item(s)]),("b",[item(s.replace("SQL","SQL  "))])])
        self.assertEqual(len(clean),1)
        self.assertEqual(len(clean[0]["sources"]),2)
        self.assertFalse(alerts)
        clean,alerts=classify([("a",[item(s)]),("b",[item(s,"E"),item("Segunda questão independente.",reason="Conferir")])])
        self.assertFalse(clean)
        self.assertEqual(len(alerts),2)
        self.assertTrue(all(q["review"] for q in alerts))
        self.assertIn("Gabaritos divergentes",alerts[0]["reasons"])
        clean,alerts=classify([("a",[item(s)]),("b",[item(s,None)])])
        self.assertFalse(clean)
        self.assertIn("Gabarito ausente em parte das fontes",alerts[0]["reasons"])
        self.assertNotIn("Gabaritos divergentes",alerts[0]["reasons"])
