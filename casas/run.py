"""Execução completa: recolhe, guarda, analisa e gera a página.

Uso:  python -m casas.run [--fontes imovirtual,olx] [--sem-detalhes] [--so-pagina]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import traceback
from pathlib import Path

import yaml

from . import analysis, site
from .db import DB, now
from .http import Fetcher
from .models import Listing
from .sources import ALL

ROOT = Path(__file__).resolve().parent.parent


def _age_days(a: str, b: str) -> float:
    from datetime import datetime as _d
    try:
        return (_d.fromisoformat(b) - _d.fromisoformat(a)).total_seconds() / 86400
    except ValueError:
        return 999.0


def collect(db: DB, name: str, mod, cfg: dict, fetch_details: bool, ts: str) -> dict:
    rc = cfg["recolha"]
    f = Fetcher(rc["pausa_segundos"])
    found = mod.search(f, cfg)
    stats = {"encontrados": len(found), "novos": 0, "precos": 0, "retirados": 0, "detalhes": 0}
    budget = rc["detalhes_por_execucao"]
    releituras = budget // 2   # reler fichas antigas nunca gasta mais de metade: as casas novas vêm primeiro
    seen = set()
    fails = 0
    dups, seen_urls = 0, set()
    for l in found:
        if l.source_id in seen or (l.url and l.url in seen_urls):   # o mesmo anúncio duas vezes: fica o primeiro
            dups += 1
            continue
        seen.add(l.source_id)
        seen_urls.add(l.url)
        row = db.get(l.source, l.source_id)
        if row is not None:
            old = Listing(**json.loads(row["data"]))
            # Se a pesquisa só traz dados parciais, ficamos com a ficha já lida (e atualizamos preço e link).
            # Se a pesquisa traz tudo (OLX, leilões, bancos), usamos sempre os dados novos: o anúncio pode ter mudado.
            if old.has_details and not l.has_details:
                old.price, old.url = l.price or old.price, l.url or old.url
                l = old
        old_v = l.has_details and l.details_v < getattr(mod, "DETAILS_VERSION", 0) and l.source == "imovirtual"
        # reler a ficha de vez em quando, para apanhar fotos, texto e dados que o anunciante mudou
        dias = rc.get("reler_fichas_dias", 7)
        velha = bool(row is not None and l.has_details and hasattr(mod, "details") and getattr(mod, "DETAILS_PAGE", False)
                     and (not l.details_at or (_age_days(l.details_at, ts) > dias)))
        if velha and not old_v:
            if releituras <= 0:
                velha = False
            else:
                releituras -= 1
        stale = old_v or velha
        if (not l.has_details or stale) and fetch_details and budget > 0:
            budget -= 1
            try:
                full = mod.details(f, l)
            except Exception as e:  # um anúncio estranho não pode parar a recolha
                print(f"  aviso: detalhes de {l.url}: {e}", file=sys.stderr)
                full = l
                fails += 1
                if fails >= 3 or "429" in str(e):   # o site está a travar-nos: fica para a próxima recolha
                    print(f"  {name}: site a limitar pedidos, paro de abrir fichas nesta recolha", file=sys.stderr)
                    budget = 0
            else:
                fails = 0
                if full is not None:
                    full.details_v = getattr(mod, "DETAILS_VERSION", 0)
                    full.details_at = ts
            if full is None:
                if row is not None:
                    db.set_removed(l.source, l.source_id, ts)
                continue
            l = full
            stats["detalhes"] += 1
        change = db.upsert(l, ts)
        stats["novos"] += change == "novo"
        stats["precos"] += change == "preco"
    if dups:
        print(f"  {name}: {dups} anúncios repetidos ignorados", file=sys.stderr)
    if not getattr(mod, "PARTIAL", False) and not getattr(mod, "LAST_INCOMPLETE", False) and found:
        stats["retirados"] = db.mark_missing(name, seen, ts, rc["faltas_para_retirado"])
    db.commit()
    return stats


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--fontes", help="lista separada por vírgulas (por omissão: as ativas no config)")
    ap.add_argument("--sem-detalhes", action="store_true", help="não abrir as fichas dos anúncios")
    ap.add_argument("--max-detalhes", type=int, help="limite de fichas abertas por site nesta execução")
    ap.add_argument("--so-pagina", action="store_true", help="não recolher; só refazer a página")
    ap.add_argument("--db", default=str(ROOT / "data" / "casas.sqlite"))
    args = ap.parse_args(argv)

    cfg = yaml.safe_load((ROOT / "config.yaml").read_text())
    if args.max_detalhes is not None:
        cfg["recolha"]["detalhes_por_execucao"] = args.max_detalhes
    db = DB(args.db)
    ts = now()
    names = args.fontes.split(",") if args.fontes else [n for n, on in cfg["fontes"].items() if on]
    report = {}
    if not args.so_pagina:
        for name in names:
            print(f"== {name}")
            try:
                st = collect(db, name, ALL[name], cfg, not args.sem_detalhes, ts)
                db.log_run(ts, name, True, st["encontrados"], st["novos"])
                report[name] = {"ok": True, **st}
                print("  ", st)
            except Exception as e:
                traceback.print_exc()
                db.log_run(ts, name, False, 0, 0, str(e)[:500])
                report[name] = {"ok": False, "erro": str(e)[:300]}
        db.commit()
        try:
            from . import poi
            poi.refresh(cfg["pesquisa"]["bbox"])
        except Exception as e:
            print(f"  aviso: pontos de interesse: {e}", file=sys.stderr)
        try:
            from . import ruas
            ruas.refresh()
        except Exception as e:
            print(f"  aviso: ruas de Lisboa: {e}", file=sys.stderr)
        try:
            from . import ine
            ine.refresh()
        except Exception as e:
            print(f"  aviso: INE: {e}", file=sys.stderr)

    from datetime import datetime as _dt, timedelta as _td, timezone as _tz
    since = (_dt.now(_tz.utc) - _td(days=45)).replace(microsecond=0).isoformat()
    props = analysis.build(db.all(), db.history(), cfg, db.events(since))
    out = site.build(props, report, cfg, ts, ROOT / "site")
    print(f"Página gerada: {out}  ({len(props)} imóveis, {sum(not p['rejeitado'] and p['status']=='ativo' for p in props)} aprovados)")
    failed = [n for n, r in report.items() if not r["ok"]]
    if failed and os.environ.get("CI"):
        print("Fontes com erro:", failed, file=sys.stderr)


if __name__ == "__main__":
    main()
