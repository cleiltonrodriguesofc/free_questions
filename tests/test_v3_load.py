from importlib.util import find_spec
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from sqlalchemy import create_engine

from migrate_v3 import prepare, migrate


class LoadTests(unittest.TestCase):
    def test_never_target_sqlite(self):
        with self.assertRaises(ValueError):
            migrate(create_engine("sqlite://"), [], True)

    @unittest.skipUnless(find_spec("pymupdf"),"Requer PyMuPDF")
    def test_missing_section_heading(self):
        from extract_v3 import inferred, keys, split
        rows = [(1,i*20,0,f"{i}. (FGV / BB / 2023) Teste da questão {i}") for i in range(1,6)]
        rows += [(2,i*20,0,f"{i}. B") for i in range(1,6)]
        section, = inferred(rows)
        starts, pos = split(section)
        self.assertEqual(len(starts), 5)
        self.assertEqual(len(keys(section[pos:])),5)
        self.assertFalse(list(inferred(rows[:-1])))

    def test_alert_overlap(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, data in {
                "index":[{"id":"b"*64}],
                "alertas":[{"id":"b"*64}],
                "relatorio":{"summary":{"treino":1,"alertas":1},"documents":{}}
            }.items():
                (root/(name+".json")).write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError, "alertas"):
                prepare(root)


class DestinationTest(unittest.TestCase):
    def test_explicit_postgres(self):
        from migrate_v3 import target_url
        config = dict(DATABASE_URL="sqlite:///study.db",
                      PROD_DATABASE_URL="postgresql://user:test@localhost:6543/postgres")
        with self.assertRaises(ValueError):
            target_url(config)
        self.assertEqual(target_url(config,"PROD_DATABASE_URL").port,6543)
        with self.assertRaises(ValueError):
            target_url({}, "PROD_DATABASE_URL")
        self.assertEqual(target_url({"DATABASE_URL":"postgres://localhost/test"}).host,"localhost")
