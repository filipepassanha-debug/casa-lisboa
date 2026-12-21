"""Leilosoc: leiloeira com leilões online e negociações particulares (penhoras, insolvências, bancos).
Lemos a lista de imóveis (dados __NEXT_DATA__ da página) e ficamos só com apartamentos no concelho de Lisboa."""
from __future__ import annotations

import html as htmlmod
import json
import re

from ..models import Listing
from .. import textinfo

NAME = "leilosoc"
BASE = "https://leilosoc.com"
LIST_URL = BASE + "/pt-PT/category/5-imoveis/"
APARTAMENTO = 1          # batchSubCategoryId
MAX_PAGES = 40


def _lots(text: str) -> dict:
    m = re.search(r'id="__NEXT_DATA__"[^>]*>(.*?)</script>', text, re.S)
    if not m:
        raise ValueError("Leilosoc: dados da página não encontrados (o site mudou?)")
    return json.loads(m.group(1))["props"]["pageProps"]["lots"]


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", textinfo.norm(s)).strip("-")


def to_listing(it: dict) -> Listing | None:
    if it.get("batchSubCategoryId") != APARTAMENTO:
        return None
    if textinfo.norm(it.get("addressLocation") or "") != "lisboa":
        return None
    base, opening = it.get("valueBase"), it.get("valueOpen") or it.get("valueMinimum")
    price = base or opening
    if not price:
        return None
    cf = it.get("customFieldsValues") or {}
    t = (cf.get("flat_type") or "").lower()
    m = re.fullmatch(r"t(\d)", t) or re.search(r"\bT(\d)\b", it.get("title") or "")
    title = it.get("title") or ""
    parish = title.split("·")[-1].split(",")[0].strip() if "·" in title else ""
    co = it.get("coordinates") or {}
    tipo = "Negociação particular" if it.get("auctionTypeCode") == "negociacao_particular" else "Leilão online"
    desc = textinfo.clean(htmlmod.unescape(re.sub(r"<[^>]+>", " ", it.get("description") or "")))
    extra = [f"{tipo} na Leilosoc (processo {it.get('processReference') or '?'})."]
    if base:
        extra.append(f"Valor base: {int(base):,} €".replace(",", " ") + ".")
    if opening:
        extra.append(f"Valor de abertura: {int(opening):,} €".replace(",", " ") + ".")
    if it.get("visitsInformation"):
        extra.append(f"Visitas: {it['visitsInformation']}.")
    pics = [p if p.startswith("http") else "https://i-auctions.devscope.net/l" + p for p in it.get("pictures") or []]
    return Listing(
        source=NAME, source_id=str(it["batchId"]),
        url=f"{BASE}/pt-PT/lot/{it['auctionId']}/{it['batchId']}-{_slug(title)}/",
        title=title, price=int(price),
        area=float(cf["flat_area"]) if cf.get("flat_area") else None,
        rooms=int(m.group(1)) if m else None,
        bathrooms=cf.get("flat_wc_number"),
        lift=cf.get("flat_elevator"), garage=cf.get("flat_garage"),
        year=cf.get("flat_construction_year"),
        lat=co.get("latitude") or it.get("addressLatitude"), lon=co.get("longitude") or it.get("addressLongitude"),
        location_precise=bool(co.get("latitude")),
        parish=parish, address=it.get("address") or "",
        seller_type="agencia", agency="Leilosoc (leiloeira)",
        description=" ".join(extra) + "\n\n" + desc, photos=pics[:30],
        published_at=it.get("auctionStartDate") or "",
        venda="leilao", leilao_fim=it.get("auctionEndDateExtended") or it.get("auctionEndDate") or "",
        leilao_abertura=int(opening) if opening else None,
        has_details=True,
    )


def search(fetcher, cfg) -> list[Listing]:
    out, page, pages = [], 1, 1
    while page <= min(pages, MAX_PAGES):
        r = fetcher.get(LIST_URL, params={"slug": "5-imoveis", "page": page})
        r.raise_for_status()
        lots = _lots(r.text)
        pages = int(lots.get("totalPages") or 1)
        for it in lots.get("items", []):
            l = to_listing(it)
            if l and l.lat and l.lon:
                out.append(l)
        page += 1
    return out


def details(fetcher, l: Listing) -> Listing | None:
    return l
