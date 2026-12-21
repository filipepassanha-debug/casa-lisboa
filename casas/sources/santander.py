"""Santander Imóveis: casas que pertencem ao banco (muitas vieram de créditos não pagos).
Só apartamentos no concelho de Lisboa. O site não dá coordenadas: usamos o centro da freguesia."""
from __future__ import annotations

import html as htmlmod
import re

from ..models import Listing
from .. import freguesias, textinfo

DETAILS_PAGE = True   # a pesquisa só traz parte dos dados: a ficha de cada anúncio é relida de vez em quando
NAME = "santander"
BASE = "https://imoveis.santander.pt"
# /imoveis/<página>/<ordem>/.../<distrito>/.../<preço máx>/... (69 = distrito de Lisboa)
SEARCH = BASE + "/imoveis/{page}/0/-1/-1/-1/69/-1/-1/-1/{pmax}/-1/-1/-/-1/-1/"


def _text(s: str) -> str:
    return " ".join(htmlmod.unescape(re.sub(r"<[^>]+>", " ", s)).split())


def parse(html: str) -> list[Listing]:
    out = []
    for card in re.split(r'<div class="prop">', html)[1:]:
        tag = re.search(r'<div class="prop-tag">(.*?)</div>', card, re.S)
        kind = _text(tag.group(1)).split("|")[0].strip() if tag else ""
        if textinfo.norm(kind) != "apartamento":
            continue
        link = re.search(r'href="(/detalhe/(\d+)[^"]*)"', card)
        if not link:
            continue
        price = re.search(r'prop-tag-sub">(.*?)</div>', card, re.S)
        digits = re.sub(r"\D", "", _text(price.group(1))) if price else ""
        first = re.search(r'prop-titleFirst">(.*?)</span>', card, re.S)
        second = re.search(r'prop-titleSecond">(.*?)</span>', card, re.S)
        concelho = _text(first.group(1)) if first else ""
        if textinfo.norm(concelho) != "lisboa":
            continue
        parish = _text(second.group(1)) if second else ""
        where = freguesias.centro(parish)
        if not where or not digits:
            continue
        txt = _text(card)
        rooms = re.search(r"(\d+) quarto", txt)
        wc = re.search(r"(\d+) wc", txt)
        area = re.search(r"Área bruta:\s*([\d.,]+)", txt)
        morada = re.search(r"Morada:\s*(.*?)\s*Propriet", txt)
        img = re.search(r"url\('([^']+)'\)", card)
        ref = re.search(r"Ref\S*\s*(\d+)", txt)
        out.append(Listing(
            source=NAME, source_id=link.group(2), url=BASE + link.group(1).replace("&amp;", "&"),
            title=f"Apartamento do Santander em {parish}" + (f" (ref. {ref.group(1)})" if ref else ""),
            price=int(digits), area=float(area.group(1).replace(",", ".")) if area else None,
            rooms=int(rooms.group(1)) if rooms else None, bathrooms=int(wc.group(1)) if wc and int(wc.group(1)) else None,
            lat=where[1], lon=where[2], location_precise=False, parish=where[0],
            address=morada.group(1) if morada else "", seller_type="agencia", agency="Santander (imóvel do banco)",
            description=txt, photos=[img.group(1)] if img else [], venda="banco", has_details=False,
        ))
    return out


def search(fetcher, cfg) -> list[Listing]:
    s = cfg["pesquisa"]
    pmax = int(s["preco_max"] * (1 + s["margem_negociacao"]))
    out, page = [], 1
    while page <= 20:
        r = fetcher.get(SEARCH.format(page=page, pmax=pmax))
        r.raise_for_status()
        out += parse(r.text)
        m = re.search(r"Página\s*\d+\s*de\s*(\d+)", _text(r.text))
        if not m or page >= int(m.group(1)):
            break
        page += 1
    return out


def details(fetcher, l: Listing) -> Listing | None:
    """Abre a ficha para ter todas as fotos e a descrição completa."""
    r = fetcher.get(l.url)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    pics = list(dict.fromkeys(re.findall(r"https://cdn\.proppy\.app/propertyfiles/[^\"')\s]+\.(?:jpg|jpeg|png)", r.text)))
    if pics:
        l.photos = pics[:30]
    m = re.search(r'class="[^"]*description[^"]*"[^>]*>(.*?)</div>', r.text, re.S)
    if m and len(_text(m.group(1))) > len(l.description) / 2:
        l.description = textinfo.clean(_text(m.group(1)))
    l.has_details = True
    return l
