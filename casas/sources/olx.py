"""OLX: só anúncios de particulares (os de agências já vêm do Imovirtual, que é do mesmo grupo)."""
from __future__ import annotations

import json
import re
from urllib.parse import urlencode

from ..models import Listing
from .. import textinfo

NAME = "olx"
BASE = "https://www.olx.pt/imoveis/apartamento-casa-a-venda/apartamentos-venda/lisboa/"


def _state(html: str) -> dict:
    m = re.search(r"window\.__PRERENDERED_STATE__\s*=\s*(\".*?\");\s*\n", html, re.S)
    if not m:
        raise ValueError("OLX: estado da página não encontrado (o site mudou?)")
    return json.loads(json.loads(m.group(1)))


def _param(ad, key):
    for p in ad.get("params", []):
        if p["key"] == key:
            return p.get("normalizedValue") or p.get("value")
    return None


def _to_listing(ad) -> Listing | None:
    price = ((ad.get("price") or {}).get("regularPrice") or {}).get("value")
    if not price:
        return None
    tip = _param(ad, "tipologia") or ""
    m = re.search(r"\d", tip)
    area = _param(ad, "area_util") or _param(ad, "area_bruta")
    wc = _param(ad, "casas_de_banho")
    mp = ad.get("map") or {}
    desc = textinfo.clean(ad.get("description", ""))
    return Listing(
        source=NAME, source_id=str(ad["id"]), url=ad["url"], title=ad.get("title", ""),
        price=int(price), area=float(area) if area else None,
        rooms=int(m.group(0)) if m else None,
        bathrooms=int(wc) if wc and str(wc).isdigit() else None,
        lat=mp.get("lat"), lon=mp.get("lon"),
        location_precise=(mp.get("radius") or 0) == 0 and bool(mp.get("show_detailed")),
        parish=((ad.get("location") or {}).get("cityName") or ""),
        seller_type="agencia" if ad.get("isBusiness") else "particular",
        description=desc, photos=[p.split(";")[0] for p in ad.get("photos", [])][:30],
        published_at=ad.get("createdTime", ""), has_details=True,
    )


def search(fetcher, cfg) -> list[Listing]:
    s = cfg["pesquisa"]
    max_price = int(s["preco_max"] * (1 + s["margem_negociacao"]))
    q = {"search[filter_float_price:to]": max_price, "search[private_business]": "private"}
    for i, n in enumerate(range(s["quartos_min"], min(s["quartos_max"], 5) + 1)):
        q[f"search[filter_enum_tipologia][{i}]"] = f"t{n}"
    out, page = [], 1
    while True:
        r = fetcher.get(BASE + "?" + urlencode({**q, "page": page}))
        r.raise_for_status()
        L = _state(r.text)["listing"]["listing"]
        for ad in L["ads"]:
            l = _to_listing(ad)
            if l:
                out.append(l)
        if page >= (L.get("totalPages") or 1):
            break
        page += 1
    return out


def details(fetcher, l: Listing) -> Listing | None:
    # A página de resultados já traz descrição, fotos e coordenadas. Só verificamos se ainda existe.
    return l
