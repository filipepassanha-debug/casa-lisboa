"""Verificações contra mudanças de preço falsas. Correr com: python -m unittest discover tests"""
import os
import sqlite3
import tempfile
import unittest

from casas.db import DB
from casas.models import Listing
from casas.sources.imovirtual import is_real_ad


class Imovirtual(unittest.TestCase):
    def test_numero_falso_ignorado(self):
        self.assertFalse(is_real_ad({"id": 9000062417, "slug": "apartamento-para-venda-em-lisboa-ID1gIr8"}))
        self.assertTrue(is_real_ad({"id": 18760402, "slug": "apartamento-para-venda-em-lisboa-ID1gIr8"}))


class MesmaRecolha(unittest.TestCase):
    def test_segunda_linha_nao_cria_mudanca(self):
        with tempfile.TemporaryDirectory() as d:
            db = DB(os.path.join(d, "t.sqlite"))
            mk = lambda p: Listing(source="imovirtual", source_id="1", url="u", title="t", price=p)
            ts = "2026-12-18T10:00:00+00:00"
            self.assertEqual(db.upsert(mk(300000), ts), "novo")
            self.assertEqual(db.upsert(mk(410000), ts), "igual")
            db.commit()
            n = sqlite3.connect(os.path.join(d, "t.sqlite")).execute(
                "select count(*) from events where kind='preco'").fetchone()[0]
            self.assertEqual(n, 0)


class BaseDeDados(unittest.TestCase):
    def test_sem_rajadas_de_precos(self):
        """Nenhum anúncio pode ter duas mudanças de preço na mesma recolha."""
        path = os.path.join(os.path.dirname(__file__), "..", "data", "casas.sqlite")
        if not os.path.exists(path):
            self.skipTest("sem base de dados")
        bad = sqlite3.connect(path).execute(
            "select source, source_id, ts, count(*) from events where kind='preco' "
            "group by source, source_id, ts having count(*) > 1").fetchall()
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
