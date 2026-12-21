"""Millennium Imóveis: casas que pertencem ao Millennium bcp.
Só apartamentos no concelho de Lisboa. O site não dá coordenadas: usamos o centro da freguesia."""
from __future__ import annotations

import html as htmlmod
import re

from ..models import Listing
from .. import freguesias, textinfo

NAME = "millennium"
BASE = "https://millenniumimoveis.janeladigital.com"
SEARCH = BASE + "/Search.aspx"


def _text(s: str) -> str:
    return " ".join(htmlmod.unescape(re.sub(r"<[^>]+>", " ", s)).split())


def _field(card: str, label: str) -> str:
    m = re.search(r"<strong>\s*" + label + r"\s*</strong>\s*:\s*([^<]*)", card)
    return htmlmod.unescape(m.group(1)).strip() if m else ""


def parse(html: str) -> list[Listing]:
    out = []
    for card in re.split(r'<div class="searchResultProperty">', html)[1:]:
        link = re.search(r'id="[^"]*aContent[^"]*"[^>]*href="([^"]*UID=([\w-]+)[^"]*)"', card) or \
            re.search(r'href="([^"]*UID=([\w-]+)[^"]*)"[^>]*id="[^"]*aContent', card)
        if not link:
            continue
        nature = _text((re.search(r'propertyNature">(.*?)</span>', card, re.S) or [None, ""])[1])
        if not textinfo.norm(nature).startswith("apartamento"):
            continue
        if textinfo.norm(_field(card, "Concelho")) != "lisboa":
            continue
        parish = _field(card, "Freguesia")
        where = freguesias.centro(parish)
        digits = re.sub(r"\D", "", _text((re.search(r'propertyPrice">(.*?)</span>', card, re.S) or [None, ""])[1]))
        if not where or not digits:
            continue
        tip = re.search(r"T(\d)", _field(card, "Tipologia") + " " + nature)
        area = re.sub(r"[^\d,]", "", _field(card, "Área")).replace(",", ".")
        img = re.search(r'<img src="(https://images\.egorealestate\.com/[^"]+)"', card)
        uid = link.group(2)
        out.append(Listing(
            source=NAME, source_id=uid, url=f"{BASE}/Detail.aspx?UID={uid}",
            title=f"Apartamento do Millennium bcp em {where[0]}",
            price=int(digits), area=float(area) if area else None, rooms=int(tip.group(1)) if tip else None,
            lat=where[1], lon=where[2], location_precise=False, parish=where[0],
            seller_type="agencia", agency="Millennium bcp (imóvel do banco)", description=_text(card),
            photos=[re.sub(r"/Z\d+x\d+/", "/Z1280x960/", img.group(1))] if img else [],
            venda="banco", has_details=True,
        ))
    return out


def search(fetcher, cfg) -> list[Listing]:
    s = cfg["pesquisa"]
    pmax = int(s["preco_max"] * (1 + s["margem_negociacao"]))
    r = fetcher.get(SEARCH, params={"buf": 1, "sa": 11, "mca": 1, "gp": pmax})   # 11 = distrito de Lisboa, 1 = apartamentos
    r.raise_for_status()
    if "searchResultHeader" not in r.text:
        raise ValueError("Millennium: página de resultados não reconhecida (o site mudou?)")
    return parse(r.text)


def details(fetcher, l: Listing) -> Listing | None:
    return l
