import unittest
from datetime import datetime, timezone

from casas import freguesias, textinfo
from casas.sources import eleiloes, leilosoc


class Bancos(unittest.TestCase):
    def test_anunciante_banco(self):
        self.assertTrue(textinfo.bank_owned("Hipoges", ""))
        self.assertFalse(textinfo.bank_owned("Coldwell Banker City", ""))
        self.assertTrue(textinfo.bank_owned("x", "Apartamento da banca, ótima oportunidade"))

    def test_freguesia(self):
        self.assertEqual(freguesias.centro("Santa Maria dos Olivais")[0], "Olivais")
        self.assertEqual(freguesias.centro("São Domingos de Benfica")[0], "São Domingos de Benfica")

    def test_leilosoc(self):
        it = {"batchId": 1, "auctionId": 2, "batchSubCategoryId": 1, "addressLocation": "Lisboa",
              "valueBase": 280000, "valueOpen": 195000, "title": "Apartamento T3 · Santa Maria dos Olivais, Lisboa",
              "coordinates": {"latitude": 38.77, "longitude": -9.12}, "customFieldsValues": {"flat_area": 61},
              "auctionEndDate": "2027-01-08T17:59:59Z", "auctionTypeCode": "leilao_online"}
        l = leilosoc.to_listing(it)
        self.assertEqual((l.price, l.rooms, l.venda, l.leilao_abertura), (280000, 3, "leilao", 195000))
        it["addressLocation"] = "Sintra"
        self.assertIsNone(leilosoc.to_listing(it))

    def test_eleiloes(self):
        it = {"referencia": "LO1", "subtipoId": 1, "tipologiaId": 4, "moradaConcelho": "Lisboa",
              "moradaFreguesia": "Arroios", "valorBase": 250000, "valorMinimo": 212500, "dataFim": "2099-01-01T10:00:00"}
        l = eleiloes.to_listing(it, datetime.now(timezone.utc))
        self.assertEqual((l.rooms, l.parish, l.location_precise), (2, "Arroios", False))
        it["dataFim"] = "2000-01-01T10:00:00"
        self.assertIsNone(eleiloes.to_listing(it, datetime.now(timezone.utc)))


if __name__ == "__main__":
    unittest.main()


class Juntar(unittest.TestCase):
    def test_sem_encadear(self):
        from casas import analysis
        def l(src, lat, price):
            return {"source": src, "lat": lat, "lon": -9.14, "rooms": 2, "floor": None, "area": 64.0,
                    "price": price, "location_precise": False}
        # A~B e B~C mas A e C são do mesmo site: não podem ficar os três juntos
        xs = [l("imovirtual", 38.7200, 350000), l("casasapo", 38.7230, 350000), l("imovirtual", 38.7260, 350000)]
        self.assertTrue(all(len(g) <= 2 for g in analysis.group(xs)))
