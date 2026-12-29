"""Sprache aus den Einstellungen von Home Assistant für die Statusseite.

Nur als Home-Assistant-App: Die Brücke fragt über den Supervisor. Damit kommt
die Seite gleich beim ersten Aufbau in der richtigen Sprache; weicht das Profil
des Nutzers davon ab, stellt die Seite selbst um (`HEAD_SCRIPT` in panel.py).
"""
from __future__ import annotations

import asyncio
import logging
import time

import aiohttp

log = logging.getLogger("bridge.language")

FRESH = 10 * 60.0      # so lange gilt eine Antwort
RETRY = 60.0           # nach einem Fehler nicht bei jedem Aufruf neu fragen
PATIENCE = 2.0         # die Seite wartet nicht länger auf Home Assistant


class HomeLanguage:
    def __init__(self, url: str, token: str) -> None:
        self.url, self.token = url.rstrip("/"), token
        self.http: aiohttp.ClientSession | None = None
        self.code: str | None = None
        self.ask_after = 0.0

    async def get(self) -> str | None:
        """Sprachkennung von Home Assistant („de“, „pt“, „en-GB“), None wenn unbekannt."""
        now = time.monotonic()
        if not (self.url and self.token and self.http) or now < self.ask_after:
            return self.code
        self.ask_after = now + RETRY
        try:
            async with self.http.get(f"{self.url}/api/config", headers={"Authorization": f"Bearer {self.token}"},
                                     timeout=aiohttp.ClientTimeout(total=PATIENCE)) as r:
                if r.status != 200:
                    raise ConnectionError(f"HTTP {r.status}")
                code = (await r.json(content_type=None)).get("language")
            self.code = code if isinstance(code, str) and code else None
            self.ask_after = now + FRESH
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError, AttributeError) as e:
            log.info("Sprache von Home Assistant nicht lesbar: %s", str(e) or type(e).__name__)
        return self.code
