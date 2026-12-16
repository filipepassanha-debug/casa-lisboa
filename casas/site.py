"""Gera a página web (um único ficheiro HTML com os dados lá dentro) e o ficheiro de alertas."""
from __future__ import annotations

import json
import shutil
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parent / "template.html"
STATIC = Path(__file__).resolve().parent / "static"


def build(props: list[dict], report: dict, cfg: dict, ts: str, outdir: Path) -> Path:
    outdir.mkdir(parents=True, exist_ok=True)
    slim = []
    for p in props:
        q = {k: v for k, v in p.items() if k != "description"}
        q["descricao"] = p["description"][:1500]
        slim.append(q)
    from . import geo
    lines = json.loads((geo.DATA / "metro_lines.json").read_text())["lines"]
    payload = {"gerado_em": ts, "metro": geo.stations(), "linhas": lines, "relatorio": report, "orcamento": cfg["pesquisa"]["preco_max"],
               "imoveis": slim}
    data = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    html = TEMPLATE.read_text().replace("/*__DADOS__*/null", data)
    shutil.copytree(STATIC, outdir, dirs_exist_ok=True)
    out = outdir / "index.html"
    out.write_text(html)
    (outdir / "dados.json").write_text(json.dumps(payload, ensure_ascii=False))
    return out
