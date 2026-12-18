"""Base de dados SQLite (um ficheiro, guardado no repositório a cada execução)."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone

from .models import Listing

SCHEMA = """
CREATE TABLE IF NOT EXISTS listings (
  source TEXT NOT NULL, source_id TEXT NOT NULL,
  url TEXT, data TEXT NOT NULL, price INTEGER,
  first_seen TEXT NOT NULL, last_seen TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'ativo', removed_at TEXT,
  missed INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY (source, source_id)
);
CREATE TABLE IF NOT EXISTS price_history (
  source TEXT NOT NULL, source_id TEXT NOT NULL, seen_at TEXT NOT NULL, price INTEGER,
  PRIMARY KEY (source, source_id, seen_at)
);
CREATE TABLE IF NOT EXISTS events (
  source TEXT NOT NULL, source_id TEXT NOT NULL, ts TEXT NOT NULL, kind TEXT NOT NULL, data TEXT
);
CREATE INDEX IF NOT EXISTS events_ts ON events (ts);
CREATE TABLE IF NOT EXISTS runs (
  started_at TEXT PRIMARY KEY, source TEXT, ok INTEGER, found INTEGER, new INTEGER, error TEXT
);
"""


def now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class DB:
    def __init__(self, path):
        self.con = sqlite3.connect(path)
        self.con.row_factory = sqlite3.Row
        self.con.executescript(SCHEMA)
        if not self.con.execute("SELECT 1 FROM events LIMIT 1").fetchone():
            self._backfill()

    def _backfill(self):
        """Primeira vez: reconstrói as novidades a partir do histórico que já existe."""
        first = self.con.execute("SELECT MIN(first_seen) FROM listings").fetchone()[0]
        if not first:
            return
        day0 = first[:10]
        for r in self.con.execute("SELECT * FROM listings WHERE substr(first_seen, 1, 10) > ?", (day0,)).fetchall():
            self.event(r["source"], r["source_id"], r["first_seen"], "novo", r["price"])
        for r in self.con.execute("SELECT * FROM listings WHERE status='retirado' AND removed_at IS NOT NULL").fetchall():
            self.event(r["source"], r["source_id"], r["removed_at"], "retirado")
        last = {}
        for r in self.con.execute("SELECT * FROM price_history ORDER BY seen_at").fetchall():
            k = (r["source"], r["source_id"])
            if k in last and r["price"] and last[k] and r["price"] != last[k]:
                self.event(r["source"], r["source_id"], r["seen_at"], "preco", [last[k], r["price"]])
            last[k] = r["price"] or last.get(k)
        self.con.commit()

    def get(self, source, sid):
        return self.con.execute("SELECT * FROM listings WHERE source=? AND source_id=?", (source, sid)).fetchone()

    def event(self, source, sid, ts, kind, data=None):
        self.con.execute("INSERT INTO events VALUES (?,?,?,?,?)",
                         (source, sid, ts, kind, json.dumps(data, ensure_ascii=False) if data is not None else None))

    FIELDS = ("floor", "lift", "bathrooms", "area", "garage", "storage", "address", "year", "energy")

    def _diff(self, old: dict, l: Listing, ts: str):
        """Regista o que o anúncio ganhou desde a última vez (fotos, plantas, dados)."""
        new_photos = len(set(l.photos) - set(old.get("photos") or []))
        if old.get("has_details") and l.has_details and new_photos and len(l.photos) > len(old.get("photos") or []):
            self.event(l.source, l.source_id, ts, "fotos", new_photos)
        if l.plans and not old.get("plans") and old.get("details_v", 0) >= 2:
            self.event(l.source, l.source_id, ts, "plantas", len(l.plans))
        if old.get("details_v", 0) >= 1:   # antes disso estes campos nem eram lidos: não é novidade
            got = {k: getattr(l, k) for k in self.FIELDS if old.get(k) in (None, "") and getattr(l, k) not in (None, "")}
            changed = {k: [old.get(k), getattr(l, k)] for k in ("floor", "lift", "bathrooms", "area")
                       if old.get(k) not in (None, "") and getattr(l, k) not in (None, "") and old.get(k) != getattr(l, k)}
            if got or changed:
                self.event(l.source, l.source_id, ts, "dados", {"novos": got, "mudou": changed})

    def upsert(self, l: Listing, ts: str) -> str:
        """Grava o anúncio. Devolve 'novo', 'preco', 'reativado' ou 'igual'."""
        row = self.get(l.source, l.source_id)
        data = json.dumps(l.to_dict(), ensure_ascii=False)
        if row is None:
            self.event(l.source, l.source_id, ts, "novo", l.price)
            self.con.execute("INSERT INTO listings (source, source_id, url, data, price, first_seen, last_seen) "
                             "VALUES (?,?,?,?,?,?,?)", (l.source, l.source_id, l.url, data, l.price, ts, ts))
            self._price(l, ts)
            return "novo"
        if row["last_seen"] == ts:   # já gravado nesta recolha: uma segunda linha não pode criar mudanças de preço
            return "igual"
        change = "igual"
        if row["status"] != "ativo":
            change = "reativado"
            self.event(l.source, l.source_id, ts, "reativado", l.price)
        if l.price and row["price"] and l.price != row["price"]:
            self._price(l, ts)
            self.event(l.source, l.source_id, ts, "preco", [row["price"], l.price])
            change = "preco"
        try:
            self._diff(json.loads(row["data"]), l, ts)
        except Exception:
            pass
        self.con.execute("UPDATE listings SET url=?, data=?, price=?, last_seen=?, status='ativo', removed_at=NULL, "
                         "missed=0 WHERE source=? AND source_id=?",
                         (l.url, data, l.price or row["price"], ts, l.source, l.source_id))
        return change

    def _price(self, l, ts):
        self.con.execute("INSERT OR REPLACE INTO price_history VALUES (?,?,?,?)", (l.source, l.source_id, ts, l.price))

    def mark_missing(self, source, seen_ids: set[str], ts: str, threshold: int) -> int:
        removed = 0
        for row in self.con.execute("SELECT source_id, missed FROM listings WHERE source=? AND status='ativo'",
                                    (source,)).fetchall():
            if row["source_id"] in seen_ids:
                continue
            missed = row["missed"] + 1
            status = "retirado" if missed >= threshold else "ativo"
            removed += status == "retirado"
            if status == "retirado":
                self.event(source, row["source_id"], ts, "retirado")
            self.con.execute("UPDATE listings SET missed=?, status=?, removed_at=? WHERE source=? AND source_id=?",
                             (missed, status, ts if status == "retirado" else None, source, row["source_id"]))
        return removed

    def set_removed(self, source, sid, ts):
        self.event(source, sid, ts, "retirado")
        self.con.execute("UPDATE listings SET status='retirado', removed_at=? WHERE source=? AND source_id=?",
                         (ts, source, sid))

    def log_run(self, ts, source, ok, found, new, error=None):
        self.con.execute("INSERT OR REPLACE INTO runs VALUES (?,?,?,?,?,?)", (ts + "|" + source, source, int(ok),
                                                                                found, new, error))

    def all(self):
        return self.con.execute("SELECT * FROM listings").fetchall()

    def history(self):
        h = {}
        for r in self.con.execute("SELECT * FROM price_history ORDER BY seen_at"):
            h.setdefault((r["source"], r["source_id"]), []).append((r["seen_at"], r["price"]))
        return h

    def events(self, since: str):
        e = {}
        for r in self.con.execute("SELECT * FROM events WHERE ts >= ? ORDER BY ts", (since,)):
            e.setdefault((r["source"], r["source_id"]), []).append(
                [r["ts"], r["source"], r["kind"], json.loads(r["data"]) if r["data"] else None])
        return e

    def commit(self):
        self.con.commit()
