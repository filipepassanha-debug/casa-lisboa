import tempfile
import types
import unittest
from pathlib import Path

from casas.db import DB
from casas.models import Listing
from casas.run import collect

CFG = {"recolha": {"pausa_segundos": 0, "detalhes_por_execucao": 10, "faltas_para_retirado": 2, "reler_fichas_dias": 7}}


def mod(name, found, full_page=False, details=None):
    m = types.SimpleNamespace(NAME=name, search=lambda f, cfg: [Listing(**vars(x)) for x in found])
    if full_page:
        m.DETAILS_PAGE = True
        m.details = details
    else:
        m.details = lambda f, l: l
    return m


class Recolha(unittest.TestCase):
    def setUp(self):
        self.db = DB(str(Path(tempfile.mkdtemp()) / "t.sqlite"))

    def test_pesquisa_completa_atualiza_dados(self):
        a = Listing(source="olx", source_id="1", url="u", title="velho", price=300000, has_details=True, photos=["a"])
        collect(self.db, "olx", mod("olx", [a]), CFG, True, "2026-12-01T10:00:00+00:00")
        b = Listing(source="olx", source_id="1", url="u", title="novo", price=300000, has_details=True, photos=["a", "b"])
        collect(self.db, "olx", mod("olx", [b]), CFG, True, "2026-12-02T10:00:00+00:00")
        import json
        d = json.loads(self.db.get("olx", "1")["data"])
        self.assertEqual((d["title"], len(d["photos"])), ("novo", 2))

    def test_ficha_relida_passados_7_dias(self):
        calls = []

        def details(f, l):
            calls.append(l.source_id)
            l.has_details = True
            l.photos = ["x"] * len(calls)
            return l
        part = Listing(source="imovirtual", source_id="9", url="u", price=300000)
        m = mod("imovirtual", [part], True, details)
        collect(self.db, "imovirtual", m, CFG, True, "2026-12-01T10:00:00+00:00")
        collect(self.db, "imovirtual", m, CFG, True, "2026-12-03T10:00:00+00:00")
        self.assertEqual(len(calls), 1)          # ficha lida há 2 dias: não reabre
        collect(self.db, "imovirtual", m, CFG, True, "2026-12-10T10:00:00+00:00")
        self.assertEqual(len(calls), 2)          # passados 7 dias: reabre


if __name__ == "__main__":
    unittest.main()
