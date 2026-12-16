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

    def get(self, source, sid):
        return self.con.execute("SELECT * FROM listings WHERE source=? AND source_id=?", (source, sid)).fetchone()

    def upsert(self, l: Listing, ts: str) -> str:
        """Grava o anúncio. Devolve 'novo', 'preco', 'reativado' ou 'igual'."""
        row = self.get(l.source, l.source_id)
        data = json.dumps(l.to_dict(), ensure_ascii=False)
        if row is None:
            self.con.execute("INSERT INTO listings (source, source_id, url, data, price, first_seen, last_seen) "
                             "VALUES (?,?,?,?,?,?,?)", (l.source, l.source_id, l.url, data, l.price, ts, ts))
            self._price(l, ts)
            return "novo"
        change = "igual"
        if row["status"] != "ativo":
            change = "reativado"
        if l.price and row["price"] and l.price != row["price"]:
            self._price(l, ts)
            change = "preco"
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
            self.con.execute("UPDATE listings SET missed=?, status=?, removed_at=? WHERE source=? AND source_id=?",
                             (missed, status, ts if status == "retirado" else None, source, row["source_id"]))
        return removed

    def set_removed(self, source, sid, ts):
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

    def commit(self):
        self.con.commit()
