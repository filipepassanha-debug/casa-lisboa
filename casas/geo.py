from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"


def haversine_m(lat1, lon1, lat2, lon2) -> float:
    r = 6371000
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


@lru_cache
def stations() -> list[dict]:
    return json.loads((DATA / "metro_stations.json").read_text())["stations"]


def nearest_train(lat, lon):
    best, best_d = None, None
    for s in json.loads((DATA / "train_stations.json").read_text())["stations"]:
        d = haversine_m(lat, lon, s["lat"], s["lon"])
        if best_d is None or d < best_d:
            best, best_d = s, d
    return best, best_d


def nearest_station(lat, lon, include_planned: bool) -> tuple[dict, float] | tuple[None, None]:
    best, best_d = None, None
    for s in stations():
        if s["planned"] and not include_planned:
            continue
        d = haversine_m(lat, lon, s["lat"], s["lon"])
        if best_d is None or d < best_d:
            best, best_d = s, d
    return best, best_d


def walk_minutes(dist_m: float, cfg: dict) -> float:
    ref = cfg["referencias"]
    return dist_m * ref["fator_desvio_ruas"] / ref["velocidade_a_pe_m_por_min"]


def in_bbox(lat, lon, bbox: dict) -> bool:
    return (lat is not None and lon is not None
            and bbox["lat_min"] <= lat <= bbox["lat_max"]
            and bbox["lon_min"] <= lon <= bbox["lon_max"])
