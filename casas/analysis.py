"""Junta anúncios repetidos num só imóvel, aplica exclusões e calcula a pontuação."""
from __future__ import annotations

import functools
import json
import re
import statistics
from datetime import datetime, timezone
from pathlib import Path

import yaml

from . import geo, ine, poi, textinfo

DATA = Path(__file__).resolve().parent.parent / "data"


def _clamp(x, lo=0.0, hi=1.0):
    return max(lo, min(hi, x))


def _lin(x, good, bad):
    """1 quando x <= good, 0 quando x >= bad (ou ao contrário se good > bad)."""
    if good == bad:
        return 1.0
    return _clamp((bad - x) / (bad - good))


# ---------- junção de repetidos ----------

def _floor_of(l: dict):
    if l.get("floor") is not None:
        return l["floor"]
    if "_floor_txt" not in l:
        l["_floor_txt"] = textinfo.floor((l.get("title") or "") + "\n" + (l.get("description") or ""))
    return l["_floor_txt"]


def _same_property(a: dict, b: dict) -> bool:
    if a["source"] == b["source"]:
        return False
    if None in (a["lat"], b["lat"]):
        return False
    if a["rooms"] is not None and b["rooms"] is not None and a["rooms"] != b["rooms"]:
        return False
    fa, fb = _floor_of(a), _floor_of(b)   # andar do anúncio ou, se faltar, o que o texto diz
    if fa is not None and fb is not None and fa != fb:
        return False
    tol = 150 if (a["location_precise"] and b["location_precise"]) else 600
    if geo.haversine_m(a["lat"], a["lon"], b["lat"], b["lon"]) > tol:
        return False
    if not (a["area"] and b["area"]):
        return False
    if abs(a["area"] - b["area"]) / max(a["area"], b["area"]) > 0.06:
        return False
    # com localização aproximada só juntamos preços quase iguais (prédios com várias frações parecidas à venda)
    maxdiff = 0.12 if (a["location_precise"] and b["location_precise"]) else 0.05
    if a["price"] and b["price"] and abs(a["price"] - b["price"]) / max(a["price"], b["price"]) > maxdiff:
        return False
    return True


def group(listings: list[dict]) -> list[list[dict]]:
    """Junta anúncios da mesma casa. Só junta dois grupos se TODOS os pares entre eles forem a mesma casa
    (senão anúncios parecidos encadeiam-se e uma "casa" acaba com dezenas de anúncios de casas diferentes).
    Como _same_property nunca junta o mesmo site, cada grupo tem no máximo um anúncio por site."""
    n = len(listings)
    pairs = []
    for i in range(n):
        for j in range(i + 1, n):
            if _same_property(listings[i], listings[j]):
                a, b = listings[i], listings[j]
                pairs.append((geo.haversine_m(a["lat"], a["lon"], b["lat"], b["lon"]), i, j))
    pairs.sort()   # os pares mais próximos primeiro
    ok = {(i, j) for _, i, j in pairs}
    member = list(range(n))
    clusters = {i: [i] for i in range(n)}
    for _, i, j in pairs:
        ci, cj = member[i], member[j]
        if ci == cj:
            continue
        if all((min(x, y), max(x, y)) in ok for x in clusters[ci] for y in clusters[cj]):
            for x in clusters[cj]:
                member[x] = ci
            clusters[ci] += clusters.pop(cj)
    return [[listings[i] for i in c] for c in clusters.values()]


# ---------- fusão e pontuação ----------

def _first(values):
    return next((v for v in values if v is not None and v != ""), None)


def merge(group: list[dict]) -> dict:
    act = [l for l in group if l["status"] == "ativo"] or group
    act.sort(key=lambda l: (not l["has_details"], l["price"] or 10**9))
    precise = [l for l in act if l["location_precise"] and l["lat"]] or act
    desc = max((l["description"] for l in act), key=len, default="")
    p = {
        "id": min(f"{l['source']}:{l['source_id']}" for l in group),
        "title": act[0]["title"],
        "price": min((l["price"] for l in act if l["price"]), default=None),
        "area": _first(l["area"] for l in act),
        "rooms": _first(l["rooms"] for l in act),
        "bathrooms": _first(l["bathrooms"] for l in act),
        "floor": _first(l["floor"] for l in act),
        "lift": _first(l["lift"] for l in act),
        "lat": precise[0]["lat"], "lon": precise[0]["lon"],
        "location_precise": precise[0]["location_precise"],
        "location_unknown": all(l.get("location_unknown") for l in act),
        "parish": _first(l["parish"] for l in act) or "",
        "seller_type": "particular" if any(l["seller_type"] == "particular" for l in act) else
                       _first(l["seller_type"] for l in act) or "",
        "agency": _first(l["agency"] for l in act) or "",
        "description": desc,
        # fotos do anúncio com mais fotos; guardamos de onde vêm para o botão abrir esse mesmo anúncio
        "photos": max(act, key=lambda l: len(l["photos"]))["photos"],
        "fotos_de": {"source": max(act, key=lambda l: len(l["photos"]))["source"],
                     "url": max(act, key=lambda l: len(l["photos"]))["url"]},
        "floor_plan": any(l["floor_plan"] for l in act),
        "address": _first(l.get("address") for l in act) or "",
        "novidades": sorted((e for l in group for e in l.get("events", [])), key=lambda e: e[0], reverse=True),
        "plans": next((l.get("plans") for l in act if l.get("plans")), []),
        "garage": _first(l.get("garage") for l in act),
        "storage": _first(l.get("storage") for l in act),
        "year": _first(l.get("year") for l in act),
        "energy": _first(l.get("energy") for l in act) or "",
        "venda": _first(l.get("venda") for l in act) or "",
        "leilao_fim": _first(l.get("leilao_fim") for l in act) or "",
        "leilao_abertura": _first(l.get("leilao_abertura") for l in act),
        "status": "ativo" if any(l["status"] == "ativo" for l in group) else "retirado",
        "removed_at": max((l["removed_at"] or "" for l in group), default="") or None,
        "first_seen": min(l["first_seen"] for l in group),
        "published_at": min((l["published_at"] for l in group if l["published_at"]), default=""),
        "anuncios": [{"source": l["source"], "url": l["url"], "price": l["price"], "status": l["status"],
                      "history": l["history"]} for l in sorted(group, key=lambda x: x["source"])],
    }
    text = p["title"] + "\n" + desc
    if p["bathrooms"] is None:
        p["bathrooms"] = textinfo.bathrooms(text)
    if p["lift"] is None:
        p["lift"] = textinfo.lift(text)
    if p["floor"] is None:
        p["floor"] = textinfo.floor(text)
    if p["garage"] is None:
        p["garage"] = textinfo.garage(text)
    if p["storage"] is None:
        p["storage"] = textinfo.storage(text)
    p["address_hint"] = "" if p["address"] else textinfo.street_from_text(text)
    p["outdoor"] = textinfo.outdoor(text)
    if not p["venda"] and textinfo.bank_owned(p["agency"], text):
        p["venda"] = "banco"
    p["estado_obras"] = textinfo.condition(text)
    p["precisa_obras"] = p["estado_obras"] in ("bruto", "obras")
    p["luz_ruido"] = textinfo.light_noise(text, p["address"] or p.get("address_hint", ""), p["floor"])
    p["orientation"] = textinfo.orientation(text)
    p["condo_fee"] = textinfo.condo_fee(text)
    p["suite"] = textinfo.has_suite(text)
    p["space_for_bathroom"] = textinfo.space_for_bathroom(text)
    p["interior_warning"] = textinfo.interior_room_warning(text)
    p["language"] = textinfo.language(desc) if desc else "pt"
    # descidas de preço (em qualquer site)
    drops, max_price = 0, None
    for a in p["anuncios"]:
        prices = [pr for _, pr in a["history"] if pr]
        if prices:
            max_price = max(max_price or 0, max(prices))
            drops += sum(1 for x, y in zip(prices, prices[1:]) if y < x)
    p["price_drops"] = drops
    p["price_max_seen"] = max_price
    return p


@functools.lru_cache(maxsize=1)
def _bairros():
    return yaml.safe_load((DATA / "bairros.yaml").read_text())


def bairro(p: dict) -> tuple[float, str]:
    """Nota do bairro (0 a 1) e de onde vem: primeiro um bairro marcado no mapa, depois a freguesia."""
    b = _bairros()
    if not p.get("location_unknown"):
        for z in b["pontos"]:
            if geo.haversine_m(p["lat"], p["lon"], z["lat"], z["lon"]) <= z["raio_m"]:
                return z["nivel"], z["nome"]
    fr = (p.get("parish") or "").strip()
    norm = lambda s: textinfo.norm(s)
    for k, v in b["freguesias"].items():
        if fr and norm(k) == norm(fr):
            return v, k
    return (b["outros"], fr) if fr else (b["desconhecido"], "")


def _zones():
    return yaml.safe_load((DATA / "zonas.yaml").read_text())["zonas"]


def score(p: dict, cfg: dict) -> dict:
    ex, w, ref = cfg["exclusoes"], cfg["pesos"], cfg["referencias"]
    reasons, warnings, parts = [], [], {}

    # Metro
    st, d = geo.nearest_station(p["lat"], p["lon"], include_planned=ex["estacoes_planeadas_contam"])
    stp, dp = geo.nearest_station(p["lat"], p["lon"], include_planned=True)
    metro_min = geo.walk_minutes(d, cfg)
    p["metro"] = {"estacao": st["name"], "minutos": round(metro_min, 1)}
    if stp and stp["name"] != st["name"] and geo.walk_minutes(dp, cfg) < metro_min:
        p["metro_futuro"] = {"estacao": stp["name"], "minutos": round(geo.walk_minutes(dp, cfg), 1)}
    dm = geo.haversine_m(p["lat"], p["lon"], ref["marques"]["lat"], ref["marques"]["lon"]) / 1000
    p["marques_km"] = round(dm, 2)
    p["ine"] = ine.lookup(p["parish"], p["rooms"])
    p["perto"] = poi.nearby(p["lat"], p["lon"], cfg) if not p["location_unknown"] else {}

    if p["location_unknown"]:
        warnings.append("Localização desconhecida (anunciante não indicou): confirmar morada")
        metro_min, dm = 8.0, 3.0   # valores neutros para não ganhar nem perder pontos por engano
        p["metro"]["minutos"], p["marques_km"] = None, None
    alt = None
    if metro_min > ex["metro_max_min"] and not p["location_unknown"]:
        tr, td = geo.nearest_train(p["lat"], p["lon"])
        tmin = geo.walk_minutes(td, cfg)
        if tmin <= ex.get("comboio_max_min", 0):
            alt = f"Comboio {tr['name']} a {tmin:.0f} min a pé"
            p["comboio"] = {"estacao": tr["name"], "minutos": round(tmin, 1)}
        else:
            for z in ex.get("zonas_bons_acessos", []):
                if geo.haversine_m(p["lat"], p["lon"], z["lat"], z["lon"]) <= z["raio_km"] * 1000:
                    alt = z["nome"]
                    break
    p["acesso_alternativo"] = alt
    if metro_min > ex["metro_max_min"]:
        if dm > ex["zona_central_km"] and alt:
            warnings.append(f"Sem metro a 10 min ({metro_min:.0f} min). Outra opção: {alt}")
        elif dm > ex["zona_central_km"]:
            reasons.append(f"{metro_min:.0f} min a pé do metro e a {dm:.1f} km do Marquês")
        else:
            warnings.append(f"Metro a {metro_min:.0f} min, mas muito central (exceção: confirmar Carris)")
    fora = textinfo.outside_lisbon(p["title"], p["description"])
    if fora:
        reasons.append(f"Anúncio indica {fora} (fora de Lisboa)")
    if not p["location_precise"]:
        warnings.append("Localização aproximada: confirmar morada")
    if p.get("venda") == "leilao":
        warnings.append("Leilão: é preciso dinheiro rápido (caução e pagamento em poucos dias), o crédito é mais difícil, "
                        "a casa pode estar ocupada e as visitas são limitadas. Ler bem o anúncio e falar com o encarregado da venda")
    elif p.get("venda") == "banco":
        warnings.append("Imóvel de banco: costuma ser vendido no estado em que está; pedir certidões e confirmar se está livre")

    # Tipologia
    if p["rooms"] is not None and p["rooms"] < cfg["pesquisa"]["quartos_min"]:
        reasons.append(f"T{p['rooms']}")
    if p["interior_warning"]:   # Filipe 2026-12-20: tira pontos (penalizacao_quarto_interior)
        warnings.append(f"Texto sugere quarto interior/sem janela: ver planta (menos {cfg.get('penalizacao_quarto_interior', 0)} pontos)")
    if not p["floor_plan"]:
        warnings.append("Sem planta no anúncio")

    # Elevador
    fl, lift = p["floor"], p["lift"]
    if fl is not None and fl > ex["andar_excecao_sem_elevador"] and lift is False:
        reasons.append(f"{fl}.º andar sem elevador")
    elif fl is not None and fl == ex["andar_excecao_sem_elevador"] and lift is False:
        warnings.append("2.º andar sem elevador: só se for mesmo excecional")

    # Preço
    pmax = cfg["pesquisa"]["preco_max"]
    if p["price"] and p["price"] < 50000:
        reasons.append("Preço muito baixo: provavelmente é arrendamento, não venda")
    if p["price"] and p["price"] > pmax * (1 + cfg["pesquisa"]["margem_negociacao"]):
        reasons.append("acima do orçamento")
    elif p["price"] and p["price"] > pmax:
        warnings.append(f"Acima de {pmax // 1000} mil € (precisa de negociação)")

    # Zona
    for z in _zones():
        if geo.haversine_m(p["lat"], p["lon"], z["lat"], z["lon"]) <= z["raio_m"]:
            (reasons if z["nivel"] == "evitar" else warnings).append(f"Zona: {z['nome']}")

    # ---- pontuação ----
    parts["metro"] = _lin(metro_min, 3, 15)
    if p.get("comboio"):   # o comboio vale metade do metro
        parts["metro"] = max(parts["metro"], 0.5 * _lin(p["comboio"]["minutos"], 3, 15))
    elif p.get("acesso_alternativo"):   # zona com bons acessos de elétrico/autocarro: metade do metro
        parts["metro"] = max(parts["metro"], 0.5)
    parts["marques"] = _lin(dm, 1.0, 6.0)
    nv, onde = bairro(p)
    parts["bairro"] = nv
    p["bairro"] = {"nivel": nv, "onde": onde,
                   "nome": {1.0: "Muito bom", 0.75: "Bom", 0.5: "Médio"}.get(nv, "Fraco")}
    b = p["bathrooms"]
    if b is not None and b >= 2:
        parts["casas_de_banho"] = 1.0 if p["suite"] else 0.85
    elif b == 1:
        parts["casas_de_banho"] = 0.5 if p["space_for_bathroom"] else 0.2
        warnings.append("Só 1 casa de banho" + (" (anúncio fala em espaço para 2.ª)" if p["space_for_bathroom"] else ""))
    else:   # sem informação: conta como o pior caso (1 WC) até o anúncio dizer
        parts["casas_de_banho"] = 0.6 if p["suite"] else 0.2
    # elevador: no rés-do-chão não interessa; quanto mais alto, mais conta
    # sem informação conta como o pior caso: elevador desconhecido = sem elevador; andar desconhecido = 2.º sem elevador
    penal = 0
    pen = cfg.get("penalizacao_sem_elevador") or {}
    pen_of = lambda f: pen.get(f) or pen.get(str(f)) or (max(pen.values()) if pen and f > 2 else 0)
    if lift or (fl is not None and fl <= 0):
        parts["elevador_andar"] = 1.0
    elif fl is None:
        parts["elevador_andar"] = 0.0
        penal = pen_of(2)
    else:
        parts["elevador_andar"] = {1: 0.6, 2: 0.1}.get(fl, 0.0)
        penal = pen_of(fl)
    if penal and (lift is not False or fl is None):
        warnings.append(f"{'Andar' if lift is False else 'Andar e elevador' if fl is None else 'Elevador'} sem informação: conta como sem elevador ({'2.º andar' if fl is None else str(fl) + '.º andar'}), menos {penal} pontos até o anúncio dizer")
    if penal and lift is False and fl is not None:
        msg = f"Sem elevador no {fl}.º andar: menos {penal} pontos"
        warnings[:] = [msg + " (só se for mesmo excecional)" if w.startswith("2.º andar sem elevador") else w for w in warnings]
        if msg not in " ".join(warnings) and fl < 3:
            warnings.append(msg)
    ppm2 = p["price"] / p["area"] if p["price"] and p["area"] else None
    p["preco_m2"] = round(ppm2) if ppm2 else None
    med = p.pop("_median", None)
    p["mediana_zona_m2"] = round(med) if med else None
    parts["preco_m2"] = _lin(ppm2 / med, 0.75, 1.25) if ppm2 and med else 0.0   # sem área ou sem referência: pior caso
    opp = 0.0
    if p["seller_type"] == "particular":
        opp += 0.35
    if p["language"] == "en":
        opp += 0.2
    if p["price_drops"] and p["price_max_seen"] and p["price"]:
        opp += min(0.3, 0.1 + 2 * (p["price_max_seen"] - p["price"]) / p["price_max_seen"])
    words = textinfo.opportunity_words(p["title"] + " " + p["description"], cfg["oportunidade"]["palavras"])
    if words:
        opp += 0.15
    p["palavras_oportunidade"] = words
    start = p["published_at"] or p["first_seen"]
    try:
        days = (datetime.now(timezone.utc) - datetime.fromisoformat(start.replace("Z", "+00:00"))).days
    except ValueError:
        days = None
    p["dias_a_venda"] = days
    if days and days > 120:
        opp += 0.1
    parts["oportunidade"] = _clamp(opp)

    total = sum(w[k] * parts[k] for k in w)
    if p["rooms"] and p["rooms"] >= 3:
        total += 3
    total -= penal
    if p["interior_warning"]:
        total -= cfg.get("penalizacao_quarto_interior", 0)
    # andar: caves e r/c perdem pontos; andares altos com elevador ganham (mais luz, menos ruído)
    ap = cfg.get("andar_pontos") or {}
    p["pts_andar"] = 0
    if fl is not None:
        if fl < 0:
            p["pts_andar"] = ap.get("cave", 0)
        elif fl == 0:
            p["pts_andar"] = ap.get("rc", 0)
        elif fl == 1:
            p["pts_andar"] = ap.get("1", 0)
        elif lift:
            p["pts_andar"] = ap.get(str(fl), ap.get("4+", 0)) if fl < 4 else ap.get("4+", 0)
        total += p["pts_andar"]
        if p["pts_andar"] < 0:
            warnings.append(f"{'Cave' if fl < 0 else 'Rés-do-chão'}: menos {-p['pts_andar']} pontos")
    # casa em bruto ou a precisar de obras: tira pontos, menos se o preço/m² já estiver bem abaixo da zona
    est = p.get("estado_obras")
    p["pen_obras"] = 0
    if est:
        pen_o = (cfg.get("penalizacao_obras") or {}).get(est, 0)
        if ppm2 and med and ppm2 <= 0.8 * med:
            pen_o = round(pen_o / 2)
        if pen_o:
            total -= pen_o
            p["pen_obras"] = pen_o
            warnings.append({"bruto": "Casa em bruto ou para obra total", "obras": "Precisa de obras",
                             "desconhecido": "O anúncio não diz se a casa está remodelada ou em bom estado (conta como pior caso)"}[est] + f": menos {pen_o} pontos")
    p["score"] = round(max(0, min(100, total)), 1)
    p["score_parts"] = {k: round(w[k] * v, 1) for k, v in parts.items()}
    p["rejeitado"] = bool(reasons)
    p["motivos_rejeicao"] = reasons
    p["avisos"] = warnings
    return p


def build(rows, history, cfg, events=None) -> list[dict]:
    listings = []
    for r in rows:
        d = json.loads(r["data"])
        d.update(status=r["status"], removed_at=r["removed_at"], first_seen=r["first_seen"],
                 price=r["price"] or d.get("price"), history=history.get((r["source"], r["source_id"]), []),
                 events=(events or {}).get((r["source"], r["source_id"]), []))
        if not geo.in_bbox(d["lat"], d["lon"], cfg["pesquisa"]["bbox"]):
            continue
        listings.append(d)
    # coordenadas partilhadas por vários anúncios = centro de zona genérico, não a morada
    from collections import Counter
    spots = Counter((round(l["lat"], 4), round(l["lon"], 4)) for l in listings)
    for l in listings:
        if spots[(round(l["lat"], 4), round(l["lon"], 4))] >= 3:
            l["location_precise"] = False
        # alguns anunciantes deixam o ponto por omissão "Lisboa" (em cima do Marquês)
        l["location_unknown"] = (geo.haversine_m(l["lat"], l["lon"], 38.7253, -9.1500) < 80
                                 and not re.search(r"marqu|santo ant|avenidas novas|rodrigo da fonseca|castilho|liberdade",
                                                   textinfo.norm(l["title"])))
    props = [merge(g) for g in group(listings)]
    # mediana do preço/m² dos imóveis ativos num raio de 800 m (mínimo 8), senão de toda a cidade
    pts = [(p["lat"], p["lon"], p["price"] / p["area"]) for p in props
           if p["status"] == "ativo" and p["price"] and p["area"] and p["area"] > 20]
    city = statistics.median([x[2] for x in pts]) if pts else None
    for p in props:
        near = [v for la, lo, v in pts if abs(la - p["lat"]) < 0.008 and abs(lo - p["lon"]) < 0.01
                and geo.haversine_m(la, lo, p["lat"], p["lon"]) <= 800]
        p["_median"] = statistics.median(near) if len(near) >= 8 else city
    return sorted((score(p, cfg) for p in props), key=lambda p: -p["score"])
