"""Idealista via API oficial (gratuita, com acesso mediante pedido em developers.idealista.com).

O site bloqueia leitura direta das páginas. A API oficial tem um limite baixo de pedidos por mês,
por isso pedimos 50 anúncios por página, ordenados pelos mais recentes, e paramos cedo.
Precisa das variáveis de ambiente IDEALISTA_API_KEY e IDEALISTA_API_SECRET.
NOTA: ainda não testado com credenciais reais.
"""
from __future__ import annotations

import base64
import os
import re

from ..models import Listing
from .. import textinfo

NAME = "idealista"
API = "https://api.idealista.com"
MAX_PAGES = 4   # ~200 anúncios mais recentes por execução, para poupar a quota


def _token(fetcher) -> str:
    key, secret = os.environ["IDEALISTA_API_KEY"], os.environ["IDEALISTA_API_SECRET"]
    auth = base64.b64encode(f"{key}:{secret}".encode()).decode()
    r = fetcher.post(f"{API}/oauth/token", data={"grant_type": "client_credentials", "scope": "read"},
                     headers={"Authorization": f"Basic {auth}"})
    r.raise_for_status()
    return r.json()["access_token"]


def _floor(v) -> int | None:
    if v is None:
        return None
    v = str(v).lower()
    if v in ("bj", "en", "ss", "st"):
        return 0
    m = re.match(r"-?\d+", v)
    return int(m.group(0)) if m else None


def search(fetcher, cfg) -> list[Listing]:
    if not os.environ.get("IDEALISTA_API_KEY"):
        raise RuntimeError("Idealista: faltam IDEALISTA_API_KEY / IDEALISTA_API_SECRET")
    s, ref = cfg["pesquisa"], cfg["referencias"]["marques"]
    tok = _token(fetcher)
    out = []
    for page in range(1, MAX_PAGES + 1):
        r = fetcher.post(f"{API}/3.5/pt/search", headers={"Authorization": f"Bearer {tok}"}, data={
            "operation": "sale", "propertyType": "homes", "locale": "pt",
            "center": f"{ref['lat']},{ref['lon']}", "distance": 6000,
            "maxPrice": int(s["preco_max"] * (1 + s["margem_negociacao"])),
            "bedrooms": ",".join(str(n) for n in range(s["quartos_min"], s["quartos_max"] + 1)),
            "maxItems": 50, "numPage": page, "order": "publicationDate", "sort": "desc",
        })
        r.raise_for_status()
        d = r.json()
        for e in d.get("elementList", []):
            desc = textinfo.clean(e.get("description", ""))
            out.append(Listing(
                source=NAME, source_id=str(e["propertyCode"]), url=e.get("url", ""),
                title=f"T{e.get('rooms')} {e.get('address', '')}",
                price=int(e["price"]), area=e.get("size"), rooms=e.get("rooms"),
                bathrooms=e.get("bathrooms"), floor=_floor(e.get("floor")), lift=e.get("hasLift"),
                lat=e.get("latitude"), lon=e.get("longitude"), location_precise=bool(e.get("showAddress")),
                parish=e.get("district") or e.get("neighborhood") or "",
                seller_type="agencia" if e.get("contactInfo", {}).get("userType") == "professional" else "",
                description=desc, photos=[e["thumbnail"]] if e.get("thumbnail") else [],
                floor_plan=bool(e.get("hasPlan")), has_details=True,
            ))
        if page >= d.get("totalPages", 1):
            break
    return out


def details(fetcher, l: Listing) -> Listing | None:
    return l


# A API devolve só os mais recentes: não podemos concluir que um anúncio foi retirado só por não aparecer.
PARTIAL = True
