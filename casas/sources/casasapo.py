"""Casa Sapo (inclui anúncios SuperCasa): lê o JSON-LD de cada anúncio na página de resultados."""
from __future__ import annotations

import html as htmlmod
import json
import re

from ..models import Listing
from .. import textinfo

NAME = "casasapo"
BASE = "https://casa.sapo.pt"
MIN_PAUSE = 8.0          # o Casa Sapo responde 429 se formos rápidos
LAST_INCOMPLETE = False  # True se a última pesquisa parou a meio (não marcar anúncios como retirados)


def _price(v) -> int | None:
    if isinstance(v, list):
        v = v[0] if v else None
    if v is None:
        return None
    digits = re.sub(r"[^\d]", "", str(v))
    return int(digits) if digits else None


def search(fetcher, cfg) -> list[Listing]:
    s = cfg["pesquisa"]
    max_price = int(s["preco_max"] * (1 + s["margem_negociacao"]))
    tips = ",".join(f"t{n}" for n in range(s["quartos_min"], s["quartos_max"] + 1))
    global LAST_INCOMPLETE
    LAST_INCOMPLETE = False
    fetcher.pause = max(fetcher.pause, MIN_PAUSE)
    out, seen, page = [], set(), 1
    while page <= 60:
        r = fetcher.get(f"{BASE}/comprar-apartamentos/{tips}/lisboa/?gp={max_price}&pn={page}")
        if r.status_code == 429 and out:
            LAST_INCOMPLETE = True
            break
        r.raise_for_status()
        h = r.text
        urls = {m.group(2): BASE + m.group(1) for m in re.finditer(
            r"(/comprar-[^\"?&\s<>]*?-([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\.html)", h)}
        new = 0
        for block in re.findall(r'<script type="application/ld(?:&#x2B;|\+)json">(.*?)</script>', h, re.S):
            try:
                d = json.loads(block)
            except json.JSONDecodeError:
                continue
            if d.get("@type") != "RealEstateListing":
                continue
            me, offer = d.get("mainEntity", {}), d.get("offers", {})
            uid = me.get("identifier")
            if not uid or uid in seen:
                continue
            seen.add(uid)
            new += 1
            name = htmlmod.unescape(me.get("name", ""))
            tm = re.search(r"\bT(\d)\b", name)
            geo = (me.get("availableAtOrFrom") or {}).get("geo") or {}
            addr = (me.get("availableAtOrFrom") or {}).get("address") or {}
            out.append(Listing(
                source=NAME, source_id=uid,
                url=urls.get(uid, f"{BASE}/pesquisar/?fs={uid}"),
                title=name,
                price=_price(offer.get("price")),
                area=((me.get("floorSize") or {}).get("value")),
                rooms=int(tm.group(1)) if tm else None,
                lat=geo.get("latitude"), lon=geo.get("longitude"),
                location_precise=False,
                parish=htmlmod.unescape(addr.get("addressRegion", "")),
                agency=htmlmod.unescape(((offer.get("seller") or {}).get("name")) or ""),
                seller_type="agencia" if (offer.get("seller") or {}).get("@type") == "RealEstateAgent" else "",
                description=textinfo.clean(me.get("description", "")),
                photos=[me["image"]] if me.get("image") else [],
                published_at=d.get("datePosted", ""),
            ))
        if new == 0:
            break
        page += 1
    return out


def _field(text: str, label: str) -> str | None:
    m = re.search(label + r"\s*:?\s*\n\s*([^\n]+)", text)
    return m.group(1).strip() if m else None


def details(fetcher, l: Listing) -> Listing | None:
    if "/pesquisar/" in l.url:
        return l
    r = fetcher.get(l.url)
    if r.status_code in (404, 410) or "/comprar-" not in str(r.url):
        return None
    r.raise_for_status()
    h = r.text
    t = re.sub(r"<script.*?</script>|<style.*?</style>", "", h, flags=re.S)
    t = htmlmod.unescape(re.sub(r"<[^>]+>", "\n", t))
    t = re.sub(r"\n\s*\n+", "\n", t)
    wc = _field(t, r"Casa\(s\) de Banho")
    if wc and wc.isdigit():
        l.bathrooms = int(wc)
    piso = _field(t, r"Piso")
    if piso:
        if re.match(r"(?i)r/?c|r[eé]s", piso):
            l.floor = 0
        elif re.match(r"-?\d+", piso):
            l.floor = int(re.match(r"-?\d+", piso).group(0))
    if re.search(r"\nElevador", t):
        l.lift = True
    area = _field(t, r"Área útil") or _field(t, r"Área bruta privativa") or _field(t, r"Área bruta")
    if area:
        m = re.search(r"[\d.,]+", area)
        if m:
            try:
                l.area = float(m.group(0).replace(".", "").replace(",", ".")) if "," in m.group(0) else float(m.group(0))
            except ValueError:
                pass
    m = re.search(r'<div class="detail-description[^"]*"[^>]*>(.*?)</div>', h, re.S)
    if m:
        l.description = textinfo.clean(m.group(1))
    else:
        i = t.find("comprar\n")
        if i > 0:
            l.description = t[i:i + 4000]
    photos = re.findall(r"https://media\.casasapo\.pt/Z1440x1080/[^\s\"']+?\.jpg", h)
    if photos:
        l.photos = list(dict.fromkeys(photos))[:30]
    l.floor_plan = "\nPlanta\n" in t
    l.has_details = True
    return l
