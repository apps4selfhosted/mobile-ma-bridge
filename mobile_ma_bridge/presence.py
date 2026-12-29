"""Ist der Nutzer zu Hause? Antwort von Home Assistant, nie vom iPhone selbst:
Es wird weder angefunkt noch geweckt.

Als Home-Assistant-App fragt die Brücke über den Supervisor, unter Docker mit
HA_URL und HA_TOKEN. Ohne ausgewählte Person ist die Erkennung aus.
"""
from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime

import aiohttp

from lifetime import AWAY_GRACE, HOME_GRACE

log = logging.getLogger("bridge.presence")

SUPERVISOR_URL = "http://supervisor/core"
POLL = 30.0
SEARCH_AGAIN = 5 * 60.0
# Fällt Home Assistant aus, gilt „nicht zu Hause“ so lange weiter. Sonst käme
# bei jedem Neustart von Home Assistant unterwegs eine neue Karte.
KEEP_LAST = 30 * 60.0
# Nach dem Start der Brücke so lange auf die erste Antwort warten, bevor sie
# etwas öffnet.
FIRST_ANSWER = 60.0
# Ein abgelehntes Token nicht alle 30 s wiederholen: Home Assistant zählt jeden
# Versuch als fehlgeschlagene Anmeldung und kann die Adresse sperren.
DENIED_AGAIN = 60 * 60.0
UNKNOWN = ("unknown", "unavailable", "", None)


def find_person(wanted: str, states: list) -> dict | None:
    """Kennung (person.alex, alex) oder Name; ein Namensanfang nur, wenn er eindeutig ist."""
    people = [s for s in states if isinstance(s, dict) and str(s.get("entity_id", "")).startswith("person.")]
    want = wanted.strip().casefold()
    if not want:
        return None

    def name(s: dict) -> str:
        return str((s.get("attributes") or {}).get("friendly_name") or "").casefold()
    for person in people:
        if want in (person["entity_id"].casefold(), person["entity_id"].split(".", 1)[1].casefold()):
            return person
    for matches in ([p for p in people if name(p) == want], [p for p in people if name(p).startswith(want + " ")]):
        if matches:
            return matches[0] if len(matches) == 1 else None
    return None


class Denied(ConnectionError):
    """Home Assistant lehnt das Token ab."""


def changed_at(person: dict, now: float) -> float:
    """Seit wann Home Assistant diesen Aufenthalt kennt, höchstens `now`."""
    try:
        return min(now, datetime.fromisoformat(str(person["last_changed"]).replace("Z", "+00:00")).timestamp())
    except (KeyError, ValueError):
        return now


class Presence:
    """`changed` wird bei jedem gemeldeten Wechsel gerufen, `save`, wenn sich
    `not_home_since` ändert (es übersteht einen Neustart der Brücke)."""

    def __init__(self, person: str, url: str, token: str, changed=lambda: None, save=lambda: None) -> None:
        self.person, self.url, self.token = person.strip(), url.rstrip("/"), token
        self.changed, self.save = changed, save
        self.http: aiohttp.ClientSession | None = None
        self.entity_id = ""
        self.name = ""
        self.problem = ""              # Schlüssel in `presence_states` oder "denied"
        self.not_home_since: float | None = None
        self.home_since: float | None = None    # seit der letzten Heimkehr, None: nicht bekannt
        self.seen_at: float | None = None
        self.search_after = 0.0
        self.created = time.time()
        self.answered = False          # seit dem Start der Brücke
        self.reported = (False, None)  # zuletzt gemeldet: nicht zu Hause, darf öffnen

    def load(self, not_home_since) -> None:
        """Stand vor dem Neustart; gilt, bis Home Assistant antwortet, höchstens KEEP_LAST."""
        if self.configured and isinstance(not_home_since, (int, float)):
            self.not_home_since, self.seen_at = float(not_home_since), self.created

    @property
    def configured(self) -> bool:
        return bool(self.person)

    def away_since(self, now: float) -> float | None:
        """Seit wann sicher nicht zu Hause; None heißt zu Hause oder unbekannt."""
        if self.not_home_since is None or not self.known(now):
            return None
        return self.not_home_since if now - self.not_home_since >= AWAY_GRACE else None

    def known(self, now: float) -> bool:
        return self.seen_at is not None and now - self.seen_at <= KEEP_LAST

    def may_open(self, now: float) -> bool:
        """Darf die Brücke von sich aus etwas öffnen? Schon beim ersten „nicht zu
        Hause“ nicht mehr: Was in der Bestätigungsminute aufginge, bliebe stehen.
        Nach der Heimkehr erst, wenn das iPhone im WLAN sein kann."""
        if not self.configured:
            return True
        if self.known(now):
            return self.not_home_since is None and (self.home_since is None or now - self.home_since >= HOME_GRACE)
        return self.answered or now - self.created > FIRST_ANSWER

    def note(self, state: str | None, now: float, since: float | None = None) -> None:
        """`since`: seit wann der Zustand laut Home Assistant gilt."""
        if state in UNKNOWN:
            return
        before = self.not_home_since
        if state == "home":
            if before is not None:
                self.home_since = now if since is None else since
            elif self.seen_at is None:
                self.home_since = since     # Neustart der Brücke kurz nach der Heimkehr
            self.not_home_since = None
        elif self.seen_at is not None and not self.known(now):
            # Zu lange nichts gehört: Was in der Lücke aufging, zählt als vorher.
            self.not_home_since = now
        elif before is None:
            self.not_home_since = now if since is None else since
        # Eine benannte Zone wie „Arbeit“ ist auch nicht zu Hause.
        self.seen_at = now
        if self.not_home_since != before:
            self.save()

    def status(self, now: float) -> dict | None:
        """Für die Statusseite (nur über Home Assistant gezeigt)."""
        if not self.configured:
            return None
        problem = "unreachable" if self.problem == "denied" else self.problem
        state = problem or ("unknown" if not self.known(now) else "home" if self.not_home_since is None else "away")
        return {"name": self.name or self.person, "state": state}

    async def get(self, path: str):
        async with self.http.get(f"{self.url}/api/states{path}", headers={"Authorization": f"Bearer {self.token}"}) as r:
            if r.status == 404:
                return None
            if r.status in (401, 403):
                raise Denied(f"HTTP {r.status}")
            if r.status != 200:
                raise ConnectionError(f"HTTP {r.status}")
            return await r.json(content_type=None)

    async def look(self, now: float) -> None:
        if not self.entity_id:
            if now < self.search_after:
                return
            states = await self.get("")
            person = find_person(self.person, states or [])
            if person is None:
                self.search_after = now + SEARCH_AGAIN
                self.report("not_found", "Person %r in Home Assistant nicht (eindeutig) gefunden, vorhanden: %s", self.person,
                            ", ".join(s["entity_id"] for s in states or [] if str(s.get("entity_id", "")).startswith("person.")) or "keine")
                return
            self.entity_id = person["entity_id"]
            log.info("Anwesenheit folgt %s", self.entity_id)
        else:
            person = await self.get(f"/{self.entity_id}")
            if person is None:          # umbenannt oder gelöscht
                self.entity_id = ""
                return
        self.name = str((person.get("attributes") or {}).get("friendly_name") or self.entity_id)
        self.note(person.get("state"), now, changed_at(person, now))
        if self.known(now):
            self.problem = ""
        else:
            self.report("unknown", "Home Assistant kennt den Aufenthaltsort von %s nicht (Zustand %r) — hat die Person ein Ortungsgerät?",
                        self.entity_id, person.get("state"))

    def report(self, problem: str, message: str, *args) -> None:
        if self.problem != problem:     # einmal melden, nicht bei jeder Abfrage
            log.warning(message, *args)
        self.problem = problem

    async def run(self) -> None:
        if not self.configured:
            return
        if not (self.url and self.token):
            self.report("unreachable", "Person eingestellt, aber Adresse oder Token von Home Assistant fehlt (HA_URL, HA_TOKEN)")
            return
        while True:
            await asyncio.sleep(await self.poll(time.time()))

    async def poll(self, now: float) -> float:
        """Eine Abfrage; gibt zurück, wie lange bis zur nächsten zu warten ist."""
        wait = POLL
        try:
            await self.look(now)
            self.answered = True
        except Denied as e:
            self.report("denied", "Home Assistant lehnt das Token ab: %s", e)
            if self.url != SUPERVISOR_URL:
                wait = DENIED_AGAIN
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError) as e:
            self.report("unreachable", "Home Assistant nicht erreichbar: %s", str(e) or type(e).__name__)
        except Exception:
            log.exception("Anwesenheit")
        state = (self.away_since(now) is not None, self.may_open(now))
        if state != self.reported:
            if state[0] != self.reported[0]:
                log.info("Anwesenheit: %s", "nicht zu Hause" if state[0] else "zu Hause")
            self.reported = state
            self.changed()
        return wait
