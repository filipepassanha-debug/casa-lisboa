"""Desenho das ruas de Lisboa (dados OpenStreetMap) para o fundo do ecrã de arranque.
Corre na recolha do GitHub (o Overpass não responde a partir de outros sítios) e só se o desenho
ainda não existir ou tiver mais de 6 meses. Resultado: site/ruas.svg, linhas cinzento-claro."""
from __future__ import annotations

import math
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx

from .poi import SERVERS

OUT = Path(__file__).resolve().parent.parent / "site" / "ruas.svg"
MAIORES = {"motorway", "trunk", "primary", "secondary"}
QUERY = ('[out:json][timeout:170];area["boundary"="administrative"]["admin_level"="7"]["name"="Lisboa"]->.a;'
         'way(area.a)["highway"~"^(motorway|trunk|primary|secondary|tertiary|unclassified|residential|living_street|pedestrian)$"];'
         'out geom;')
LARGURA = 800


def _rdp(pts, eps):
    """Simplifica uma linha (Ramer-Douglas-Peucker), para o ficheiro ficar leve."""
    if len(pts) < 3:
        return pts
    (x1, y1), (x2, y2) = pts[0], pts[-1]
    dx, dy = x2 - x1, y2 - y1
    n = math.hypot(dx, dy) or 1e-9
    i, dmax = 0, 0.0
    for k in range(1, len(pts) - 1):
        d = abs(dy * pts[k][0] - dx * pts[k][1] + x2 * y1 - y2 * x1) / n
        if d > dmax:
            i, dmax = k, d
    if dmax <= eps:
        return [pts[0], pts[-1]]
    return _rdp(pts[:i + 1], eps)[:-1] + _rdp(pts[i:], eps)


def svg(ways: list[tuple[str, list[tuple[float, float]]]], eps: float = 1.0) -> str:
    lats = [la for _, g in ways for la, _ in g]
    lons = [lo for _, g in ways for _, lo in g]
    la0, la1, lo0, lo1 = min(lats), max(lats), min(lons), max(lons)
    k = LARGURA / ((lo1 - lo0) * math.cos(math.radians((la0 + la1) / 2)))
    altura = round((la1 - la0) * k)
    cosl = math.cos(math.radians((la0 + la1) / 2))
    paths = {True: [], False: []}
    for hw, g in ways:
        pts = [((lo - lo0) * cosl * k, (la1 - la) * k) for la, lo in g]
        pts = _rdp(pts, eps)
        if len(pts) < 2:
            continue
        x, y = round(pts[0][0]), round(pts[0][1])
        d = [f"M{x} {y}"]
        for px, py in pts[1:]:
            nx, ny = round(px), round(py)
            if (nx, ny) != (x, y):
                d.append(f"l{nx - x} {ny - y}")
                x, y = nx, ny
        if len(d) > 1:
            paths[hw in MAIORES].append("".join(d).replace(" -", "-"))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {LARGURA} {altura}" fill="none" stroke-linecap="round" stroke-linejoin="round">'
            f'<!-- Ruas de Lisboa: dados (c) OpenStreetMap contributors, ODbL -->'
            f'<path stroke="#e6e6e6" stroke-width="0.8" d="{"".join(paths[False])}"/>'
            f'<path stroke="#d6d6d6" stroke-width="1.8" d="{"".join(paths[True])}"/></svg>')


def refresh(max_age_days: int = 180) -> None:
    if OUT.exists() and datetime.now(timezone.utc) - datetime.fromtimestamp(OUT.stat().st_mtime, timezone.utc) < timedelta(days=max_age_days):
        return
    for url in SERVERS:
        try:
            r = httpx.post(url, data={"data": QUERY}, timeout=200, headers={"User-Agent": "tilo-casas/1.0"})
            r.raise_for_status()
            els = r.json()["elements"]
            break
        except Exception as e:
            print(f"  aviso: ruas em {url}: {e}", file=sys.stderr)
            time.sleep(5)
    else:
        return
    ways = [(e["tags"].get("highway", ""), [(p["lat"], p["lon"]) for p in e["geometry"]])
            for e in els if e.get("type") == "way" and e.get("geometry")]
    if len(ways) < 1000:
        print(f"  aviso: ruas: só {len(ways)} ruas, não guardo", file=sys.stderr)
        return
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(svg(ways))
    print(f"  ruas de Lisboa: {len(ways)} ruas, {OUT.stat().st_size // 1024} KB")
