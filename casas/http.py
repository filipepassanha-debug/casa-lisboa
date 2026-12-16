"""Pedidos HTTP educados: um de cada vez, com pausa, e com novas tentativas em falhas temporárias."""
from __future__ import annotations

import random
import time

import httpx

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0 Safari/537.36")


class Fetcher:
    def __init__(self, pause: float = 1.5):
        self.pause = pause
        self._last = 0.0
        self.client = httpx.Client(
            headers={"User-Agent": UA, "Accept-Language": "pt-PT,pt;q=0.9,en;q=0.8",
                     "Accept": "text/html,application/json;q=0.9,*/*;q=0.8"},
            timeout=30, follow_redirects=True)

    def get(self, url: str, **kw) -> httpx.Response:
        for attempt in range(3):
            wait = self.pause + random.uniform(0, self.pause / 2) - (time.time() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.time()
            try:
                r = self.client.get(url, **kw)
            except httpx.TransportError:
                if attempt == 2:
                    raise
                time.sleep(5 * (attempt + 1))
                continue
            if r.status_code in (429, 500, 502, 503, 504) and attempt < 2:
                time.sleep(10 * (attempt + 1))
                continue
            return r
        return r

    def post(self, url: str, **kw) -> httpx.Response:
        self._last = time.time()
        return self.client.post(url, **kw)
