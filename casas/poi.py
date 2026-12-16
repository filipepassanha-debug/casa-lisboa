"""Escolas, supermercados, parques e farmácias de Lisboa (OpenStreetMap, via Overpass).

O ficheiro data/poi.json é descarregado uma vez por mês pela recolha automática.
"""
from __future__ import annotations

import json
import math
import sys
import time
from datetime import datetime, timezone, timedelta

import httpx

from . import geo

PATH = geo.DATA / "poi.json"
SERVERS = ["https://overpass-api.de/api/interpreter",
           "https://overpass.kumi.systems/api/interpreter",
           "https://overpass.private.coffee/api/interpreter"]
KINDS = {  # tipo: (filtros Overpass, nome em português)
    "escola": (['nwr["amenity"="school"]', 'nwr["amenity"="kindergarten"]'], "Escola"),
    "supermercado": (['nwr["shop"="supermarket"]'], "Supermercado"),
    "parque": (['nwr["leisure"="park"]["name"]', 'nwr["leisure"="garden"]["name"]["access"!="private"]'], "Parque"),
    "farmacia": (['nwr["amenity"="pharmacy"]'], "Farmácia"),
    "ginasio": (['nwr["leisure"="fitness_centre"]'], "Ginásio"),
}


def refresh(bbox: dict, max_age_days: int = 30) -> None:
    if PATH.exists():
        age = datetime.now(timezone.utc) - datetime.fromisoformat(json.loads(PATH.read_text())["gerado_em"])
        if age < timedelta(days=max_age_days):
            return
    b = f'({bbox["lat_min"]},{bbox["lon_min"]},{bbox["lat_max"]},{bbox["lon_max"]})'
    parts = "".join(f"{f}{b};" for fs, _ in KINDS.values() for f in fs)
    q = f"[out:json][timeout:120];({parts});out center tags;"
    for url in SERVERS:
        try:
            r = httpx.post(url, data={"data": q}, timeout=180, headers={"User-Agent": "tilo-casas/1.0"})
            r.raise_for_status()
            els = r.json()["elements"]
            break
        except Exception as e:  # tenta o próximo servidor
            print(f"  aviso: pontos de interesse em {url}: {e}", file=sys.stderr)
            time.sleep(5)
    else:
        return
    out = []
    for e in els:
        t = e.get("tags", {})
        lat, lon = (e.get("lat"), e.get("lon")) if "lat" in e else ((e.get("center") or {}).get("lat"), (e.get("center") or {}).get("lon"))
        if lat is None:
            continue
        kind = ("escola" if t.get("amenity") in ("school", "kindergarten") else
                "supermercado" if t.get("shop") == "supermarket" else
                "farmacia" if t.get("amenity") == "pharmacy" else
                "ginasio" if t.get("leisure") == "fitness_centre" else "parque")
        out.append([kind, round(lat, 5), round(lon, 5), t.get("name") or t.get("brand") or ""])
    PATH.write_text(json.dumps({"gerado_em": datetime.now(timezone.utc).isoformat(), "pontos": out}, ensure_ascii=False))
    print(f"  pontos de interesse: {len(out)}")


_cache = None


def nearby(lat: float, lon: float, cfg: dict, max_min: float = 10) -> dict:
    """Por tipo: quantos a menos de max_min minutos a pé e o mais perto (nome, minutos)."""
    global _cache
    if _cache is None:
        _cache = json.loads(PATH.read_text())["pontos"] if PATH.exists() else []
    if not _cache:
        return {}
    res = {}
    dlat = 0.012
    dlon = dlat / math.cos(math.radians(lat))
    for kind, la, lo, name in _cache:
        if abs(la - lat) > dlat or abs(lo - lon) > dlon:
            continue
        m = geo.walk_minutes(geo.haversine_m(lat, lon, la, lo), cfg)
        if m > max_min:
            continue
        r = res.setdefault(kind, {"n": 0, "perto": None, "min": 99})
        r["n"] += 1
        if m < r["min"]:
            r["min"], r["perto"] = round(m), name
    return res
