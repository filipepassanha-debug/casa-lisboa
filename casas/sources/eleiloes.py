"""e-leilões (Ordem dos Solicitadores e Agentes de Execução): penhoras, insolvências e vendas judiciais.
O site não responde aos servidores do GitHub, por isso pedimos a lista através do servidor da app
(Cloudflare, rota /api/leiloes, que só faz esta pesquisa). Só apartamentos no concelho de Lisboa."""
from __future__ import annotations

import sys
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from ..models import Listing
from .. import freguesias, textinfo

NAME = "eleiloes"
APARTAMENTO = 1                                    # subtipoId
TIPOLOGIA = {2: 0, 3: 1, 4: 2, 5: 3, 6: 4, 7: 5, 8: 6}   # tipologiaId -> quartos (2 = T0 ... 8 = T6+)
LISBOA = ZoneInfo("Europe/Lisbon")
_mostrei = False


def _num(x):
    try:
        return float(x) if x not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _first(it, *keys):
    for k in keys:
        if it.get(k) not in (None, ""):
            return it[k]
    return None


def to_listing(it: dict, now: datetime) -> Listing | None:
    global _mostrei
    if not _mostrei:   # no registo da recolha: os campos que o site devolve (para melhorar este leitor)
        print(f"  e-leilões: campos {sorted(it.keys())}", file=sys.stderr)
        _mostrei = True
    if it.get("subtipoId") != APARTAMENTO or it.get("cancelado") or it.get("terminado"):
        return None
    if textinfo.norm(it.get("moradaConcelho") or "") != "lisboa":
        return None
    fim = it.get("dataFim") or ""
    try:
        end = datetime.fromisoformat(fim.replace("Z", "+00:00"))
        if end.tzinfo is None:
            end = end.replace(tzinfo=LISBOA)
        if end <= now:
            return None
        fim = end.isoformat()
    except ValueError:
        pass
    base = _num(_first(it, "valorBase"))
    minimo = _num(_first(it, "valorMinimo", "valorAbertura"))
    price = base or minimo
    if not price:
        return None
    lat = _num(_first(it, "latitude", "gpsLatitude", "lat", "moradaLatitude"))
    lon = _num(_first(it, "longitude", "gpsLongitude", "lng", "lon", "moradaLongitude"))
    parish = it.get("moradaFreguesia") or ""
    precise = bool(lat and lon)
    if not precise:
        where = freguesias.centro(parish)
        if not where:
            return None
        parish, lat, lon = where
    ref = it["referencia"]
    modalidade = "Negociação particular" if it.get("modalidadeId") == 2 else "Leilão eletrónico"
    extra = [f"{modalidade} no e-leilões (ref. {ref})."]
    if base:
        extra.append(f"Valor base: {int(base):,} €.".replace(",", " "))
    if minimo:
        extra.append(f"Valor mínimo aceite: {int(minimo):,} €.".replace(",", " "))
    desc = textinfo.clean(str(_first(it, "descricao", "observacoes") or ""))
    area = _num(_first(it, "areaPrivativa", "areaUtil", "areaBruta", "area"))
    foto = _first(it, "foto", "imagem", "fotoUrl", "imagemUrl")
    return Listing(
        source=NAME, source_id=str(ref), url=f"https://www.e-leiloes.pt/evento/{ref}",
        title=it.get("titulo") or f"Apartamento em {parish}",
        price=int(price), area=area, rooms=TIPOLOGIA.get(it.get("tipologiaId")),
        lat=lat, lon=lon, location_precise=precise, parish=parish,
        address=it.get("moradaRua") or it.get("morada") or "",
        seller_type="agencia", agency="e-leilões (venda judicial)",
        description=" ".join(extra) + ("\n\n" + desc if desc else ""),
        photos=[foto] if isinstance(foto, str) and foto.startswith("http") else [],
        published_at=it.get("dataInicio") or "", venda="leilao", leilao_fim=fim,
        leilao_abertura=int(minimo) if minimo else None, has_details=True,
    )


def search(fetcher, cfg) -> list[Listing]:
    app = cfg["alertas"]["url_app"].rstrip("/")
    now = datetime.now(timezone.utc)
    out, first = [], 0
    while first < 3000:
        r = fetcher.get(f"{app}/api/leiloes", params={"first": first})
        if r.status_code != 200:
            raise ValueError(f"e-leilões: resposta {r.status_code} {r.text[:200]}")
        data = r.json()
        items = data.get("list") or []
        total = int((data.get("pagination") or {}).get("total") or 0)
        out += [l for it in items if (l := to_listing(it, now))]
        first += len(items)
        if not items or first >= total:
            break
    return out


def details(fetcher, l: Listing) -> Listing | None:
    return l
