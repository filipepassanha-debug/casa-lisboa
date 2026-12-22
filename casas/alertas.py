"""Alertas: escreve um resumo das novidades importantes desde o último alerta (casas novas com nota alta,
descidas de preço em favoritas ou boas casas). A recolha automática publica-o como uma issue no GitHub,
e o GitHub envia-o por email ao dono do repositório. Custo: 0 €.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import httpx
import yaml

ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "data" / "alertas.json"
SRC = {"imovirtual": "Imovirtual", "casasapo": "Casa Sapo", "olx": "OLX", "idealista": "Idealista"}


def eur(n):
    return f"{n:,.0f} €".replace(",", " ")


def main(out: str, owner: str = "") -> None:
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text()).get("alertas", {})
    if not cfg.get("ativo"):
        return
    data = json.loads((ROOT / "site" / "dados.json").read_text())
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    last = state.get("ultimo")
    STATE.write_text(json.dumps({"ultimo": now}))
    if not last:   # primeira vez: só marca o ponto de partida
        return
    app = cfg.get("url_app", "").rstrip("/")
    favs = set()
    try:
        favs = set(httpx.get(app + "/api/favoritas", timeout=30).json())
    except Exception as e:
        print(f"  aviso: favoritas partilhadas: {e}", file=sys.stderr)
    smin = cfg.get("pontuacao_min", 70)
    novas, descidas = [], []
    for p in data["imoveis"]:
        fav = p["id"] in favs
        if p["status"] != "ativo" or (p["rejeitado"] and not fav):
            continue
        for ts, src, kind, d in p.get("novidades", []):
            if ts <= last:
                continue
            antigo = False   # anúncio que já estava à venda há mais de 30 dias: não é casa nova
            try:
                pub = datetime.fromisoformat((p.get("published_at") or "")[:19])
                antigo = (datetime.fromisoformat(ts[:19]) - pub).days > 30
            except ValueError:
                pass
            try:   # a mesma casa a aparecer noutro site não é casa nova
                ja_conhecida = (datetime.fromisoformat(ts[:19]) - datetime.fromisoformat(p["first_seen"][:19])).days >= 1
            except ValueError:
                ja_conhecida = False
            if kind == "novo" and p["score"] >= smin and not antigo and not ja_conhecida:
                novas.append(p)
            elif kind == "preco" and d and d[1] < d[0] and (fav or p["score"] >= smin - 10
                                                             or d[0] > data.get("orcamento", 10**9) >= d[1]):
                descidas.append((p, d, fav))
    if not novas and not descidas:
        return
    seen = set()
    line = lambda p: (f"[{p.get('address') or p.get('address_hint') or p.get('parish') or 'Lisboa'}]({app}/#casa={p['id']}) · "
                      f"{eur(p['price'])} · T{p.get('rooms') or '?'} · {round(p.get('area') or 0)} m² · {round(p['score'])} pontos")
    body = []
    if descidas:
        body.append("### Baixaram de preço")
        for p, (a, b), fav in descidas:
            if p["id"] in seen:
                continue
            seen.add(p["id"])
            entrou = a > data.get("orcamento", 10**9) >= b
            body.append(f"- {'**Favorita** · ' if fav else ''}{'**Entrou no orçamento** · ' if entrou else ''}{line(p)} · baixou {eur(a - b)} ({round(100 * (a - b) / a)}%)")
    if novas:
        body.append("### Casas novas com nota alta")
        for p in sorted(novas, key=lambda p: -p["score"]):
            if p["id"] not in seen:
                seen.add(p["id"])
                body.append(f"- {line(p)}")
    n = len(seen)
    title = f"Tilo: {n} {'novidade' if n == 1 else 'novidades'}"
    if owner:
        body.append(f"\n@{owner}")
    body.append(f"\n[Abrir a Tilo]({app}) · Para deixar de receber, muda `alertas: ativo` para `false` em config.yaml.")
    Path(out).write_text(json.dumps({"title": title, "body": "\n".join(body)}, ensure_ascii=False))
    print(f"  alerta: {title}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "")
