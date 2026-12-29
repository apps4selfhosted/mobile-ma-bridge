"""Live-Aktivität von Mobile MA per Push (Sperrbildschirm-Karte und Dynamic Island).

Die Fernsitzung (NowPlaying) zeigt iOS auf dem Sperrbildschirm nur, wenn es
will. Die Live-Aktivität ist die eigene Karte der App und braucht diesen Vorrang
nicht — nur muss sie jemand starten und aktuell halten, während die App schläft.

Ablauf: Die App meldet ihr Push-to-Start-Token (`activity_start`). Spielt ein
Player, öffnet die Brücke die Karte (`start`). iOS weckt die App kurz, die meldet
das Update-Token (`activity_update`), danach gehen Titelwechsel und Pausen als
`update`, das Ende als `end`.

Jeder spielende Player hat seine eigene Karte, höchstens MAX_CARDS zugleich.
Gruppen sind ein Player. Je Karte gibt es ein eigenes Update-Token; der Relay
stellt gezielt an dieses zu (`activity_token`).

Je Player und Wiedergabe-Abschnitt höchstens EIN Start: Wischt der Nutzer die
Karte weg, kommt sie erst wieder, wenn der Player eine Weile nicht gespielt hat
oder der Nutzer unterwegs war.
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import io
import json
import logging
import time
from dataclasses import dataclass

from lifetime import CARD_ANSWER, PAUSE_GRACE, STOP_GRACE, end_reason, forgotten_when_out, is_stopped, opened_at, silence_over, was_out

log = logging.getLogger("bridge.activity")

ATTRIBUTES_TYPE = "MANowPlayingActivityAttributes"
# So lange muss ein Player still gewesen sein, damit eine weggewischte Karte
# beim nächsten Start wiederkommt.
NEW_SECTION = 15 * 60
MAX_CARDS = 3
# So lange zählt eine geöffnete Karte ohne Update-Token als vorhanden. iOS gibt
# das Token erst nach „Erlauben" auf dem Sperrbildschirm heraus.
PENDING = 120
# Startet die Musik aus der App selbst, öffnet die App ihre Karte und meldet
# deren Token. So lange warten, sonst stünden zwei Karten da.
START_DELAY = 8.0
# iOS beendet eine Live-Aktivität nach acht Stunden. Kurz vorher ablösen.
MAX_AGE = 7.75 * 3600
TRACK_END_GRACE = 120
OPEN_FRESHNESS = 2 * 3600
SEEK_TOLERANCE = 5.0
POSITION_MIN_INTERVAL = 10.0
SETTLE = 1.5
SETTLE_MAX = 5.0
TICK = 30.0
APPLE_EPOCH_OFFSET = 978307200
MAX_BODY = 3600  # Apple: 4 KB je Push, mit Reserve für Hülle und Zeichen
THUMB_BYTES = 1500
MAX_COVER = 8 * 1024 * 1024


def _media(queue: dict | None, player: dict) -> tuple[dict, dict]:
    item = (queue or {}).get("current_item") or player.get("current_item") or {}
    return item, item.get("media_item") or {}


def content_state(player: dict, queue: dict | None, attrs: dict | None, now: float,
                  favorites: dict | None = None) -> dict | None:
    """Der `ContentState` der App. Pflichtfelder stehen immer drin, fehlende
    Werte werden weggelassen (nie null). `attrs` ist der Sitzungsstand derselben
    Player/Queue-Lage (`attributes_for`), damit beide Karten dasselbe zeigen.
    `favorites` (URI → Favorit) geht vor dem Feld im Queue-Eintrag: Das hält
    der Server nach einem Favoritenwechsel nicht nach (#1204)."""
    if not attrs or not attrs.get("title"):
        return None
    external = bool(player.get("active_source")) and player["active_source"] != player["player_id"]
    item, media = ({}, {}) if external else _media(queue, player)
    kind = media.get("media_type") or ""
    radio = kind == "radio"
    spoken = kind in ("podcast", "podcast_episode", "audiobook")
    title, artist, album = attrs["title"], attrs.get("artist") or "", attrs.get("album")
    if radio:
        # Der laufende Titel steht in den Strommetadaten, der Sender als dritte Zeile.
        live = (item.get("streamdetails") or {}).get("stream_metadata") or {}
        station = media.get("name") or item.get("name")
        title, artist, album = live.get("title") or station or title, live.get("artist") or "", station
    elif spoken:
        show = (media.get("podcast") or {}).get("name")
        by = [a if isinstance(a, str) else (a or {}).get("name", "") for a in (media.get("authors") or [])]
        artist = show or artist or ", ".join(filter(None, by)) or album or ""
    playing = bool(attrs.get("isPlaying"))
    duration = attrs.get("duration")
    state = {
        "playerId": player["player_id"], "title": title[:150], "artist": artist[:150],
        "isPlaying": playing, "isRadio": radio, "isSpokenWord": spoken,
        "isFavorite": favorite_of(media, favorites), "isStalled": False,
    }
    if player.get("name"):
        state["playerName"] = str(player["name"])[:80]
    if album:
        state["album"] = album[:150]
    if media.get("uri"):
        state["trackUri"] = media["uri"]
    if duration and not radio:
        elapsed = float(attrs.get("elapsed") or 0)
        speed = float((queue or {}).get("playback_speed") or 1) or 1.0
        if speed != 1:
            state["playbackSpeed"] = speed
        if playing:
            anchor = attrs.get("timestamp")
            if isinstance(anchor, (int, float)):
                elapsed += max(0.0, now - (anchor + APPLE_EPOCH_OFFSET)) * speed
            elapsed = max(0.0, min(elapsed, duration))
            state["startedAt"] = round(now - elapsed / speed - APPLE_EPOCH_OFFSET, 3)
            state["endsAt"] = round(state["startedAt"] + duration / speed, 3)
        else:
            state["heldFraction"] = round(max(0.0, min(1.0, elapsed / duration)), 4)
    key = attrs.get("artworkKey")
    if key:
        state["artworkFileName"] = cover_file(key)
    return state


def favorite_of(media: dict, favorites: dict | None) -> bool:
    """Herz der Karte: zuerst der gemerkte Stand je URI, sonst das Feld im
    Queue-Eintrag. Unter MA 2.11 ist das Feld je Nutzer und nach einem
    Favoritenwechsel veraltet; der Merker kommt von der App, von
    Favoriten-Ereignissen und vom Nachschlagen beim Titelwechsel (#1204)."""
    uri = media.get("uri")
    if uri and favorites and uri in favorites:
        return bool(favorites[uri])
    return bool(media.get("favorite"))


def cover_file(artwork_key: str) -> str:
    """Dateiname wie `MALiveActivityController.coverFileName` in der App: Hat die
    App dieses Cover schon abgelegt, zeigt die Karte das große Bild."""
    return f"la-cover-{hashlib.sha256(artwork_key.encode()).hexdigest()[:24]}.jpg"


def stale_date(state: dict, now: float) -> int:
    """Ab wann iOS die Karte als veraltet zeigt (falls die Brücke ausfällt)."""
    if "endsAt" in state:
        return int(state["endsAt"] + APPLE_EPOCH_OFFSET + TRACK_END_GRACE)
    return int(now + OPEN_FRESHNESS)


_TIMELINE = ("startedAt", "endsAt", "heldFraction", "artworkThumb")


def change_kind(old: dict | None, new: dict) -> str:
    """„content“, „position“ (gespult) oder „none“."""
    if old is None or {k: v for k, v in old.items() if k not in _TIMELINE} != \
            {k: v for k, v in new.items() if k not in _TIMELINE}:
        return "content"
    if "endsAt" in old and "endsAt" in new:
        return "position" if abs(old["endsAt"] - new["endsAt"]) > SEEK_TOLERANCE else "none"
    if ("endsAt" in old) != ("endsAt" in new):
        return "content"
    return "position" if abs(old.get("heldFraction", 0) - new.get("heldFraction", 0)) > 0.01 else "none"


def thumbnail(data: bytes) -> str | None:
    """Kleines JPEG als Base64 — so liest Swift ein `Data`-Feld."""
    try:
        from PIL import Image
        image = Image.open(io.BytesIO(data))
        image = image.convert("RGB")
        image.thumbnail((72, 72))
        for quality in (60, 45, 30, 18):
            out = io.BytesIO()
            image.save(out, "JPEG", quality=quality, optimize=True)
            if out.tell() <= THUMB_BYTES:
                return base64.b64encode(out.getvalue()).decode()
    except Exception as e:
        log.info("Vorschaubild nicht erzeugt: %s", type(e).__name__)
    return None


@dataclass
class Card:
    """Eine laufende Karte auf dem iPhone."""
    token: str
    player_id: str
    started_at: float = 0.0
    last: dict | None = None
    last_at: float = 0.0
    paused_since: float | None = None
    held: bool = False      # in dieser Stille nicht durchgehend gestoppt (`lifetime`)


class LiveActivity:
    def __init__(self, bridge, attributes_for, is_visible, ma_url: str, ma_token: str) -> None:
        self.bridge, self.attributes_for, self.is_visible = bridge, attributes_for, is_visible
        self.ma_url, self.ma_token = ma_url, ma_token
        self.start_token = ""                       # Push-to-Start der App
        self.cards: dict[str, Card] = {}            # Update-Token → Karte
        self.started: dict[str, float] = {}         # Player → in diesem Abschnitt geöffnet um
        self.pushed: set[str] = set()               # davon per Push geöffnet, Token steht noch aus
        self.local_player_id = ""                   # das iPhone selbst: hat die Systemkarte
        self.idle_since: dict[str, float] = {}
        self.playing_since: dict[str, float] = {}
        self.thumbs: dict[str, str | None] = {}
        self.thumb_missed: dict[str, float] = {}
        self._event = asyncio.Event()

    # -- Persistenz
    def dump(self) -> dict:
        return {"start_token": self.start_token, "local_player_id": self.local_player_id, "started": self.started,
                "pushed": sorted(self.pushed),
                "cards": [{"token": c.token, "player_id": c.player_id, "started_at": c.started_at,
                           "paused_since": c.paused_since, "held": c.held}
                          for c in self.cards.values()]}

    def load(self, data: dict) -> None:
        for key in ("start_token", "local_player_id"):
            setattr(self, key, str(data.get(key) or ""))
        started, cards = data.get("started"), data.get("cards")
        if cards is None and data.get("token"):     # Stand bis 0.3.x: genau eine Karte
            cards = [data]
        self.cards = {c["token"]: Card(c["token"], str(c.get("player_id") or ""), float(c.get("started_at") or 0),
                                       paused_since=c.get("paused_since"), held=bool(c.get("held")))
                      for c in cards or [] if c.get("token")}
        self.started = {k: float(v) for k, v in started.items()} if isinstance(started, dict) else \
            {c.player_id: c.started_at for c in self.cards.values()}

        self.pushed = {str(i) for i in data.get("pushed") or []}

    def opened_at(self, player_id: str) -> float:
        """Eine Karte, die die Brücke geöffnet hat, ist so alt wie ihr Push, auch
        wenn die App das Token erst später meldet (iOS wartet auf „Erlauben“)."""
        sent = self.started.get(player_id) if player_id in self.pushed else None
        self.pushed.discard(player_id)
        return opened_at(sent, CARD_ANSWER, time.time())

    def card_for(self, player_id: str) -> Card | None:
        return next((c for c in self.cards.values() if c.player_id == player_id), None)

    def forget_tokens(self) -> None:
        """Der Kanal beim Relay ist weg: Alle Anmeldungen sind hinfällig."""
        self.cards.clear()
        self.start_token = ""

    # -- Takt
    def wake(self) -> None:
        self._event.set()

    async def run(self) -> None:
        while True:
            try:
                await asyncio.wait_for(self._event.wait(), TICK)
            except asyncio.TimeoutError:
                pass
            # Salve beim Anlaufen eines Titels abwarten, aber nicht endlos.
            begin = time.monotonic()
            while self._event.is_set() and time.monotonic() - begin < SETTLE_MAX:
                self._event.clear()
                await asyncio.sleep(SETTLE)
            self._event.clear()
            try:
                await self.step(time.time())
            except Exception:
                log.exception("Live-Aktivität")

    @property
    def local_ids(self) -> set[str]:
        return {self.local_player_id, self.bridge.local_player_id} - {""}

    def candidates(self) -> list[dict]:
        excluded = self.local_ids
        return [p for p in self.bridge.players.values()
                if p.get("state") == "playing" and self.is_visible(p) and p["player_id"] not in excluded
                and p.get("active_source") in (None, "", p["player_id"])]

    def state_for(self, player: dict, now: float) -> tuple[dict | None, dict | None]:
        queue = self.bridge.queues.get(player["player_id"])
        attrs = self.attributes_for(self.bridge.session_id, player, queue, self.bridge.players)
        return content_state(player, queue, attrs, now, getattr(self.bridge, "favorites", None)), attrs

    async def step(self, now: float) -> None:
        if not (self.start_token or self.cards):
            return
        offline, away = self.bridge.offline_since, self.bridge.presence.away_since(now)
        for card in list(self.cards.values()):
            if card.token not in self.cards:
                continue
            if reason := end_reason(offline, away, card.started_at, card.player_id in self.local_ids, now):
                await self.end(card, reason)
            elif offline is None:
                await self.keep(card, now)
        if was_out(away, now):
            forgotten = forgotten_when_out(self.started, {c.player_id for c in self.cards.values()}, self.pushed, now)
            for i in forgotten:
                del self.started[i]
                self.pushed.discard(i)
            if forgotten:
                self.bridge.save_state()
        # Ohne Verbindung ist der Stand der Player von gestern: nichts öffnen.
        if offline is None:
            await self.open(self.candidates(), now, may_start=self.bridge.presence.may_open(now))

    async def keep(self, card: Card, now: float) -> None:
        player = self.bridge.players.get(card.player_id)
        state, attrs = self.state_for(player, now) if player else (None, None)
        leader = (player or {}).get("active_source")
        if leader and leader != card.player_id and leader in self.bridge.players \
                and (player or {}).get("state") == "playing":
            # Jetzt Mitglied einer Gruppe: Die steht auf der Karte ihres Leaders.
            await self.end(card, "gehört zu einer Gruppe")
            return
        if state is None and card.last is not None:
            # Player weg oder leere Warteschlange: letzter Stand, angehalten.
            state = {k: v for k, v in card.last.items() if k not in _TIMELINE} | {"isPlaying": False}
        if state and state["isPlaying"]:
            if card.paused_since is not None:
                card.paused_since, card.held = None, False
                self.bridge.save_state()
            if card.started_at and now - card.started_at > MAX_AGE and self.start_token:
                await self.end(card, "Höchstdauer")
                return
        else:
            held = card.held or not is_stopped(player, self.bridge.queues.get(card.player_id))
            if card.paused_since is None or held != card.held:
                card.paused_since, card.held = card.paused_since or now, held
                self.bridge.save_state()    # die Frist übersteht einen Neustart
                self.wake_in(card.paused_since + (PAUSE_GRACE if held else STOP_GRACE) + 1 - now)
            if silence_over(card.paused_since, card.held, now):
                await self.end(card, "Pause" if card.held else "gestoppt")
                return
        if state is None:
            return
        art = change_kind(card.last, state)
        if art == "position" and now - card.last_at < POSITION_MIN_INTERVAL:
            return
        # Radio und Pause haben kein Titelende; die Frist rechtzeitig erneuern.
        renew = "endsAt" not in state and now - card.last_at > OPEN_FRESHNESS / 2
        if art == "none" and not renew:
            return
        thumb = await self.thumb(attrs)
        devices = await self.push("update", state, thumb, now, card=card, priority=10 if art == "content" else 5)
        if devices is None:
            return  # Relay nicht erreichbar: beim nächsten Takt noch einmal
        if devices == 0:
            # Apple kennt das Token nicht mehr: weggewischt oder abgelaufen.
            log.info("Karte gibt es nicht mehr — neue erst beim nächsten Abschnitt")
            self.cards.pop(card.token, None)
            self.bridge.save_state()
            return
        card.last, card.last_at = state, now

    def wake_in(self, seconds: float) -> None:
        asyncio.get_running_loop().call_later(max(0.0, seconds), self.wake)

    async def open(self, playing: list[dict], now: float, may_start: bool = True) -> None:
        ids = [p["player_id"] for p in playing]
        self.playing_since = {i: self.playing_since.get(i, now) for i in ids}
        # Ein neuer Abschnitt beginnt, wenn der Player lange genug still war.
        self.idle_since = {i: self.idle_since.get(i, now) for i in self.started if i not in ids}
        over = [i for i, since in self.idle_since.items() if now - since > NEW_SECTION and not self.card_for(i)]
        for i in over:
            del self.started[i]
        if over:
            self.bridge.save_state()
        if not self.start_token or not may_start:
            return
        waiting = [p for p in playing if p["player_id"] not in self.started and not self.card_for(p["player_id"])]
        for player in sorted(waiting, key=lambda p: self.playing_since[p["player_id"]]):
            pid = player["player_id"]
            if now - self.playing_since[pid] < START_DELAY:
                self.wake_in(START_DELAY)
                continue
            state, attrs = self.state_for(player, now)
            if state is None or not await self.make_room(now):
                continue
            devices = await self.push("start", state, await self.thumb(attrs), now, player=player)
            if devices:
                self.started[pid] = now
                self.pushed.add(pid)
                self.bridge.save_state()

    async def make_room(self, now: float) -> bool:
        """Platz für eine weitere Karte; notfalls weicht die am längsten pausierte."""
        pending = [i for i, at in self.started.items() if now - at < PENDING and not self.card_for(i)]
        if len(self.cards) + len(pending) < MAX_CARDS:
            return True
        paused = [c for c in self.cards.values() if c.paused_since]
        return bool(paused) and await self.end(min(paused, key=lambda c: c.paused_since), "Platz für einen spielenden Player")

    def closing_state(self, card: Card) -> dict:
        """Letzter Stand, angehalten. iOS verwirft einen Ende-Push ohne
        `content-state` stillschweigend, deshalb nie ohne Zustand senden —
        auch nicht nach einem Neustart der Brücke, wenn der Player weg ist."""
        state = card.last
        player = self.bridge.players.get(card.player_id)
        if state is None and player:
            state, _ = self.state_for(player, time.time())
        blank = {"playerId": card.player_id, "title": "", "artist": "", "isRadio": False,
                 "isSpokenWord": False, "isFavorite": False, "isStalled": False}
        return blank | {k: v for k, v in (state or {}).items() if k not in _TIMELINE} | {"isPlaying": False}

    async def end(self, card: Card, reason: str) -> bool:
        log.info("Karte beenden: %s", reason)
        if await self.push("end", self.closing_state(card), None, time.time(), card=card) is None:
            return False
        self.cards.pop(card.token, None)
        self.started.pop(card.player_id, None)
        self.playing_since.pop(card.player_id, None)
        self.bridge.save_state()
        # Nicht sofort abmelden: Der Relay stellt den letzten Push aus der
        # Warteschlange zu und kennt das Ziel schon.
        await self.bridge.relay_unregister("live_activity", card.token)
        return True

    async def push(self, event: str, state: dict | None, thumb: str | None, now: float,
                   player: dict | None = None, card: Card | None = None, priority: int = 10) -> int | None:
        """Anzahl der Geräte, None bei einem Fehler."""
        body = {"channel_secret": self.bridge.channel_secret, "event": event, "priority": priority}
        if card:
            body["activity_token"] = card.token
        if state is not None:
            body["content_state"] = state
            body["stale_date"] = stale_date(state, now)
        if event == "start":
            name = (player or {}).get("name") or "Music Assistant"
            body |= {"attributes_type": ATTRIBUTES_TYPE, "attributes": {"playerName": name},
                     "alert": {"title": state["title"], "body": state["artist"] or name}}
        if event == "end":
            body["dismissal_date"] = int(now)
        if thumb:
            # Größe prüfen, wie sie zu Apple geht (ohne das Kanal-Secret).
            full = body | {"content_state": state | {"artworkThumb": thumb}, "channel_secret": ""}
            if len(json.dumps(full, ensure_ascii=False).encode()) <= MAX_BODY:
                body["content_state"] = full["content_state"]
        status, devices = await self.bridge.relay_activity(body)
        log.info("Karte %s player=%s titel=%r spielt=%s bild=%s → %s, Geräte %s", event,
                 (state or {}).get("playerId"), (state or {}).get("title"), (state or {}).get("isPlaying"), "artworkThumb" in body.get("content_state", {}), status, devices)
        if status == 404:
            self.bridge.channel_gone()
            return None
        return devices if status == 202 else None

    # -- Cover
    async def thumb(self, attrs: dict | None) -> str | None:
        key = (attrs or {}).get("artworkKey")
        if not key:
            return None
        if key not in self.thumbs:
            if time.monotonic() - self.thumb_missed.get(key, -60) < 60:
                return None
            data = await self.fetch_cover(attrs)
            if data is None:
                self.thumb_missed = {key: time.monotonic()}  # in einer Minute neu versuchen
                return None
            if len(self.thumbs) > 50:
                self.thumbs.clear()
            self.thumbs[key] = await asyncio.to_thread(thumbnail, data)
        return self.thumbs[key]

    async def fetch_cover(self, attrs: dict) -> bytes | None:
        proxy, path = attrs.get("artworkProxyId"), attrs.get("artworkPath") or ""
        headers = {}
        if proxy:
            url = f"{self.ma_url}/imageproxy/{proxy}?size=160"
            headers["Authorization"] = f"Bearer {self.ma_token}"  # nur an den eigenen Server
        elif path.startswith(("http://", "https://")):
            url = path
        else:
            # Sichtbar machen: Bis 0.4.1 blieb eine Karte so still ohne Cover (#1206).
            log.info("Cover: keine ladbare Quelle (%s)", (attrs.get("artworkKey") or "ohne Schlüssel").split(":", 1)[0])
            return None
        try:
            async with self.bridge.http.get(url, headers=headers) as r:
                if r.status != 200:
                    log.info("Cover → HTTP %s", r.status)
                    return None
                # Bis zum Ende lesen: `content.read(n)` gibt nur zurück, was
                # gerade schon da ist, und ein halbes Bild ist keins.
                data = bytearray()
                async for chunk in r.content.iter_chunked(64 * 1024):
                    data += chunk
                    if len(data) > MAX_COVER:
                        log.info("Cover zu groß")
                        return None
                return bytes(data)
        except Exception as e:
            log.info("Cover nicht geladen: %s", type(e).__name__)
            return None

    # -- Meldungen der App
    async def register(self, kind: str, token: str, body: dict) -> int:
        """HTTP-Status des Relays (204 = angenommen, 200 = schon bekannt)."""
        local = body.get("local_player_id")
        if isinstance(local, str) and local:
            self.local_player_id = local
        if kind == "activity_end":
            card = self.cards.pop(token, None)
            if card:
                # Die App hat die Karte beendet oder gesehen, dass sie weg ist.
                # Spielt der Player weiter, bleibt sie in diesem Abschnitt weg —
                # außer es gibt schon eine zweite für ihn.
                if not any(p["player_id"] == card.player_id for p in self.candidates()):
                    self.started.pop(card.player_id, None)
                await self.bridge.relay_unregister("live_activity", token)
            return 204
        if kind == "activity_start":
            if token == self.start_token:
                return 200
            status = await self.bridge.register_token("live_activity_start", token)
            if status == 204:
                old, self.start_token = self.start_token, token
                if old:
                    await self.bridge.relay_unregister("live_activity_start", old)
            return status
        player_id = str(body.get("player_id") or "")
        card = self.cards.get(token)
        if card:
            if player_id and player_id != card.player_id:
                # Die App zeigt auf dieser Karte jetzt einen anderen Player.
                card.player_id, card.last, card.paused_since, card.held = player_id, None, None, False
                self.started[player_id] = time.time()
            return 200
        status = await self.bridge.register_token("live_activity", token)
        if status == 204:
            old = self.card_for(player_id)
            # Hat Apple nur das Token gewechselt, läuft dieselbe Karte weiter und
            # ihr Alter zählt weiter; sonst ist sie eben erst geöffnet.
            self.cards[token] = Card(token, player_id, old.started_at if old else self.opened_at(player_id))
            self.started[player_id] = time.time()
            if old:
                self.cards.pop(old.token, None)
                await self.bridge.relay_unregister("live_activity", old.token)
        return status

    async def switch_off(self, mine: set[str]) -> int:
        """Abmelden, was die App nennt. Nennt sie ihr Start-Token, gehören ihr
        alle Karten: Die Brücke kennt nur ein Gerät."""
        start = self.start_token if self.start_token in mine else ""
        cards = [t for t in self.cards if start or t in mine]
        for token in cards:
            del self.cards[token]
        if start:
            self.start_token, self.started = "", {}
        gone = ([("live_activity_start", start)] if start else []) + [("live_activity", t) for t in cards]
        for kind, token in gone:
            await self.bridge.relay_unregister(kind, token)
        return len(gone)
