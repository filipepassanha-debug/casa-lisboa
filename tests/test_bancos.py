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
