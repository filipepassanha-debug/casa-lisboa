"""Preços reais de venda (INE): valor mediano das vendas por m² nos últimos 12 meses.

Corre na recolha automática (o INE não está acessível de todo o lado), uma vez por mês, e guarda data/ine.json.
Guarda o concelho de Lisboa (por tipologia, quando existe) e as freguesias de Lisboa, se o indicador as tiver.
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timedelta, timezone

import httpx

from . import geo, textinfo

PATH = geo.DATA / "ine.json"
API = "https://www.ine.pt/ine/json_indicador/pindica.jsp?op=2&varcd={}&lang=PT"
# 0012241: concelhos por tipologia (metodologia 2022). Os outros são tentativas para o nível de freguesia.
CODES = ["0012241", "0012057", "0012240", "0012242", "0011853"]


def _period_key(p: str) -> tuple:
    m = re.search(r"(\d{4}).*?(\d)", p)
    return (int(m.group(1)), int(m.group(2))) if m else (0, 0)


def refresh(max_age_days: int = 25) -> None:
    if PATH.exists():
        age = datetime.now(timezone.utc) - datetime.fromisoformat(json.loads(PATH.read_text())["gerado_em"])
        if age < timedelta(days=max_age_days):
            return
    out = {"gerado_em": datetime.now(timezone.utc).isoformat(), "concelho": {}, "freguesias": {}, "periodo": "", "fonte": []}
    for code in CODES:
        try:
            r = httpx.get(API.format(code), timeout=120, headers={"User-Agent": "Mozilla/5.0"})
            r.raise_for_status()
            js = r.json()
            ind = js[0] if isinstance(js, list) else js
            dados = ind.get("Dados") or {}
            if not dados:
                print(f"  INE {code}: sem dados ({str(js)[:200]})", file=sys.stderr)
                continue
            per = max(dados, key=_period_key)
            rows = dados[per]
            n = 0
            for row in rows:
                geo_c, nome = str(row.get("geocod", "")), row.get("geodsg", "")
                tip = row.get("dim_3_t") or row.get("dim_3") or "Total"
                try:
                    val = float(str(row.get("valor", "")).replace(",", "."))
                except ValueError:
                    continue
                if geo_c == "1106" or (nome == "Lisboa" and len(geo_c) in (3, 4, 7)):
                    out["concelho"].setdefault(str(tip), round(val))
                    n += 1
                elif geo_c.startswith("1106") and len(geo_c) > 4 or geo_c.startswith("11106"):
                    if str(tip).lower() in ("total", "t"):
                        out["freguesias"][textinfo.norm(nome)] = {"nome": nome, "valor": round(val)}
                        n += 1
            out["periodo"] = out["periodo"] or per
            out["fonte"].append(f"{code}: {ind.get('IndicadorDsg', '')[:150]} ({per}, {n} valores de Lisboa)")
            print(f"  INE {code}: {per}, {n} valores de Lisboa")
        except Exception as e:
            print(f"  aviso: INE {code}: {e}", file=sys.stderr)
    if out["concelho"] or out["freguesias"]:
        PATH.write_text(json.dumps(out, ensure_ascii=False, indent=1))


def lookup(parish: str, rooms) -> dict | None:
    if not PATH.exists():
        return None
    d = json.loads(PATH.read_text())
    f = d["freguesias"].get(textinfo.norm(parish or ""))
    if f:
        return {"valor": f["valor"], "onde": f["nome"], "periodo": d["periodo"]}
    c = d["concelho"]
    if not c:
        return None
    key = next((k for k in c if rooms and re.search(rf"\bT{rooms}\b", k)), None) \
        or next((k for k in c if rooms and rooms >= 3 and re.search(r"T3|mais", k)), None) \
        or next((k for k in c if k.lower().startswith("total") or k in ("T", "Total")), None) or next(iter(c))
    return {"valor": c[key], "onde": "concelho de Lisboa" + ("" if key.lower().startswith("total") else f", {key}"), "periodo": d["periodo"]}
