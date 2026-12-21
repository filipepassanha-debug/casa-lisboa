"""Imovirtual: lê os dados JSON que a própria página traz (__NEXT_DATA__)."""
from __future__ import annotations

import json
import re
from urllib.parse import urlencode

from ..models import Listing
from .. import textinfo

DETAILS_PAGE = True   # a pesquisa só traz parte dos dados: a ficha de cada anúncio é relida de vez em quando
NAME = "imovirtual"
BASE = "https://www.imovirtual.com"
FLOORS = {"GROUND": 0, "FIRST": 1, "SECOND": 2, "THIRD": 3, "FOURTH": 4, "FIFTH": 5, "SIXTH": 6,
          "SEVENTH": 7, "EIGHTH": 8, "NINTH": 9, "TENTH": 10, "ABOVE_TENTH": 11, "CELLAR": -1, "GARRET": 99}
# No Imovirtual, roomsNumber conta divisões (T2 = 3).
ROOMS = {2: "THREE", 3: "FOUR", 4: "FIVE"}


def _next_data(html: str) -> dict:
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if not m:
        raise ValueError("Imovirtual: __NEXT_DATA__ não encontrado (o site mudou?)")
    return json.loads(m.group(1))


def _tipologia(title: str, rooms_num) -> int | None:
    m = re.search(r"\bT(\d)\b", title or "", re.I)
    if m:
        return int(m.group(1))
    try:
        return int(rooms_num) - 1
    except (TypeError, ValueError):
        return None


FAKE_ID_MIN = 9_000_000_000


def is_real_ad(it: dict) -> bool:
    """O Imovirtual mistura nos resultados frações de empreendimentos com números a partir de 9000000000.
    Repetem-se na mesma página com preços diferentes e apontam para outro anúncio, que já recolhemos."""
    try:
        return int(it["id"]) < FAKE_ID_MIN
    except (TypeError, ValueError, KeyError):
        return False


def search(fetcher, cfg) -> list[Listing]:
    s = cfg["pesquisa"]
    max_price = int(s["preco_max"] * (1 + s["margem_negociacao"]))
    rooms = [ROOMS[n] for n in range(s["quartos_min"], s["quartos_max"] + 1) if n in ROOMS]
    out, page = [], 1
    while True:
        q = {"limit": 72, "priceMax": max_price, "roomsNumber": "[" + ",".join(rooms) + "]", "page": page}
        r = fetcher.get(f"{BASE}/pt/resultados/comprar/apartamento/lisboa/lisboa?{urlencode(q)}")
        r.raise_for_status()
        data = _next_data(r.text)["props"]["pageProps"]["data"]["searchAds"]
        for it in data["items"]:
            if it.get("hidePrice") or not it.get("totalPrice") or not is_real_ad(it):
                continue
            locs = (it.get("location") or {}).get("reverseGeocoding", {}).get("locations", [])
            parish = next((l["name"] for l in locs if l["locationLevel"] == "parish"), "")
            out.append(Listing(
                source=NAME, source_id=str(it["id"]),
                url=f"{BASE}/pt/anuncio/{it['slug']}",
                title=it.get("title", ""),
                price=int(it["totalPrice"]["value"]),
                area=it.get("areaInSquareMeters"),
                rooms=_tipologia(it.get("title"), {"THREE": 3, "FOUR": 4, "FIVE": 5}.get(it.get("roomsNumber"))),
                floor=FLOORS.get(it.get("floorNumber") or ""),
                parish=parish,
                seller_type="particular" if it.get("isPrivateOwner") else "agencia",
                agency=(it.get("agency") or {}).get("name", ""),
                photos=[i["url"] for i in it.get("images", [])][:3],
                published_at=it.get("createdAtFirst") or it.get("dateCreated") or "",
            ))
        pg = data["pagination"]
        if page >= pg["totalPages"]:
            break
        page += 1
    return out


DETAILS_VERSION = 2  # 1: garagem, arrecadação, ano, certificado, rua; 2: plantas


def details(fetcher, l: Listing) -> Listing | None:
    """Abre a ficha do anúncio. Devolve None se o anúncio já não existe."""
    r = fetcher.get(l.url)
    if r.status_code in (404, 410):
        return None
    r.raise_for_status()
    ad = _next_data(r.text)["props"]["pageProps"].get("ad")
    if not ad or ad.get("status") not in (None, "active"):
        return None
    chars = {c["key"]: c["value"] for c in ad.get("characteristics", [])}
    info = {i["label"]: i["values"] for i in ad.get("additionalInformation", [])}
    coords = (ad.get("location") or {}).get("coordinates") or {}
    radius = ((ad.get("location") or {}).get("mapDetails") or {}).get("radius") or 0
    l.description = textinfo.clean(ad.get("description", ""))
    if chars.get("price"):
        l.price = int(float(chars["price"]))
    if chars.get("m"):
        l.area = float(chars["m"])
    fl = chars.get("floor_no", "")
    m = re.match(r"floor_(\d+)", fl)
    if m:
        l.floor = int(m.group(1))
    elif fl in ("ground_floor", "floor_0"):
        l.floor = 0
    elif fl == "cellar":
        l.floor = -1
    baths = info.get("bathrooms_num") or []
    if baths and baths[0].isdigit():
        l.bathrooms = int(baths[0])
    lift = info.get("lift")
    extras = " ".join(info.get("extras_types", []))
    if lift == ["::y"] or "lift" in extras:
        l.lift = True
    elif lift == ["::n"]:
        l.lift = False
    if "garage" in extras or "parking" in extras:
        l.garage = True
    if "basement" in extras or "storage" in extras:
        l.storage = True
    by = (info.get("build_year") or [""])[0]
    if by.isdigit():
        l.year = int(by)
    if chars.get("energy_certificate"):
        l.energy = chars["energy_certificate"].upper().replace("_", "").replace("MINUS", "-").replace("PLUS", "+")
    street = ((((ad.get("location") or {}).get("address") or {}).get("street")) or {})
    if street.get("name") and textinfo.looks_like_street(street["name"]):
        l.address = street["name"].strip() + (f", {street['number']}" if street.get("number") else "")
    l.lat, l.lon = coords.get("latitude"), coords.get("longitude")
    l.location_precise = radius <= 300
    imgs = ad.get("images") or []
    l.photos = [i.get("large") or i.get("medium") or i.get("url") for i in imgs if isinstance(i, dict)][:30]
    plans = [i.get("large") or i.get("medium") or i.get("url") for i in imgs if isinstance(i, dict) and i.get("isFloorPlan")]
    plans += [u for u in (ad.get("floorPlans") or []) if isinstance(u, str)]
    l.plans = list(dict.fromkeys(u for u in plans if u))[:10]
    l.floor_plan = bool(l.plans) or any(isinstance(i, dict) and i.get("isFloorPlan") for i in imgs) or bool(ad.get("floorPlans"))
    l.seller_type = "particular" if ad.get("advertiserType") == "private" else "agencia"
    l.has_details = True
    return l
