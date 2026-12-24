"""Casa Sapo (inclui anúncios SuperCasa): lê o JSON-LD de cada anúncio na página de resultados."""
from __future__ import annotations

import html as htmlmod
import json
import re
import time

from ..models import Listing
from .. import textinfo

DETAILS_PAGE = True   # a pesquisa só traz parte dos dados: a ficha de cada anúncio é relida de vez em quando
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
        url = f"{BASE}/comprar-apartamentos/{tips}/lisboa/?gp={max_price}&pn={page}"
        r = fetcher.get(url)
        for espera in (60, 120):   # o site trava ao fim de 3-4 páginas: esperar mais e continuar em vez de desistir
            if r.status_code != 429 or not out:
                break
            time.sleep(espera)
            r = fetcher.get(url)
        if r.status_code == 429 and out:
            LAST_INCOMPLETE = True
            break
        r.raise_for_status()
        h = r.text
        urls = {m.group(2): BASE + m.group(1) for m in re.finditer(
            r"(/comprar-[^\"?&\s<>]*?-([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\.html)", h)}
        cards = _cards(h)
        fotos = _card_photos(h)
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
            c = cards.get(uid)
            if c:   # a ficha do anúncio não abre a partir do GitHub: usar o que o cartão da pesquisa mostra
                l = out[-1]
                l.area = l.area or c["area"]
                if len(c["desc"]) > len(l.description):
                    l.description = c["desc"]
            if len(fotos.get(uid, [])) > len(out[-1].photos):
                out[-1].photos = fotos[uid]
        if new == 0:
            break
        page += 1
    return out


def _card_photos(h: str) -> dict:
    """Fotos de cada cartão da pesquisa (o carrossel do cartão tem até 5). A ficha completa não abre a partir do GitHub."""
    per: dict = {}
    for sl in h.split('class="swiper-slide"')[1:]:
        u = re.search(r"setLastSearch\('([0-9a-f-]{36})'\)", sl)
        im = re.search(r'https://media\.casasapo\.pt/Z\d+x\d+/([^"\s]+?\.(?:jpg|jpeg|png))', sl)
        if u and im:
            url = "https://media.casasapo.pt/Z720x540/" + im.group(1)
            lst = per.setdefault(u.group(1), [])
            if url not in lst:
                lst.append(url)
    return per


def _cards(h: str) -> dict:
    """Área e descrição de cada cartão da página de resultados (o JSON-LD às vezes não as traz)."""
    out = {}
    parts = re.split(r'class="property-info"', h)
    for part in parts[1:]:
        m = re.search(r"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})", part[:200]) or \
            re.search(r"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})", part)
        if not m:
            continue
        feat = re.search(r'property-features-text">(.*?)</div>', part, re.S)
        area = re.search(r"([\d.,]+)\s*m²", htmlmod.unescape(feat.group(1))) if feat else None
        desc = re.search(r'property-description">(.*?)</div>', part, re.S)
        a = None
        if area:
            v = area.group(1).replace(".", "").replace(",", ".")
            try:
                a = float(v)
            except ValueError:
                a = None
        out[m.group(1)] = {"area": a, "desc": textinfo.clean(htmlmod.unescape(
            re.sub(r"<br\s*/?>", "\n", desc.group(1)))) if desc else ""}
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
