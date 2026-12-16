"""Live-Aktivität von Mobile MA per Push (Sperrbildschirm-Karte und Dynamic Island).

Die Fernsitzung (NowPlaying) zeigt iOS auf dem Sperrbildschirm nur, wenn es
will. Die Live-Aktivität ist die eigene Karte der App und braucht diesen Vorrang
nicht — nur muss sie jemand starten und aktuell halten, während die App schläft.

Ablauf: Die App meldet ihr Push-to-Start-Token (`activity_start`). Spielt ein
Player, öffnet die Brücke die Karte (`start`). iOS weckt die App kurz, die meldet
das Update-Token (`activity_update`), danach gehen Titelwechsel und Pausen als
`update`, das Ende als `end`.

Je Wiedergabe-Abschnitt höchstens EIN Start: Wischt der Nutzer die Karte weg,
kommt sie erst wieder, wenn zwischendurch eine Weile nichts gespielt hat.
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import io
import json
import logging
import time

log = logging.getLogger("bridge.activity")

ATTRIBUTES_TYPE = "MANowPlayingActivityAttributes"
PAUSE_GRACE = 15 * 60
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


def content_state(player: dict, queue: dict | None, attrs: dict | None, now: float) -> dict | None:
    """Der `ContentState` der App. Pflichtfelder stehen immer drin, fehlende
    Werte werden weggelassen (nie null). `attrs` ist der Sitzungsstand derselben
    Player/Queue-Lage (`attributes_for`), damit beide Karten dasselbe zeigen."""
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
        "isFavorite": bool(media.get("favorite")), "isStalled": False,
    }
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


class LiveActivity:
    def __init__(self, bridge, attributes_for, is_visible, ma_url: str, ma_token: str) -> None:
        self.bridge, self.attributes_for, self.is_visible = bridge, attributes_for, is_visible
        self.ma_url, self.ma_token = ma_url, ma_token
        self.start_token = ""       # Push-to-Start der App
        self.token = ""             # Update-Token der laufenden Karte
        self.player_id = ""
        self.started_at = 0.0       # Beginn der laufenden Karte
        self.started = False        # in diesem Abschnitt schon geöffnet
        self.local_player_id = ""   # das iPhone selbst: hat die Systemkarte
        self.last: dict | None = None
        self.last_at = 0.0
        self.paused_since: float | None = None
        self.idle_since: float | None = None
        self.playing_since: float | None = None
        self.thumbs: dict[str, str | None] = {}
        self._event = asyncio.Event()

    # -- Persistenz
    def dump(self) -> dict:
        return {"start_token": self.start_token, "token": self.token, "player_id": self.player_id,
                "started_at": self.started_at, "started": self.started, "local_player_id": self.local_player_id}

    def load(self, data: dict) -> None:
        for key in ("start_token", "token", "player_id", "local_player_id"):
            setattr(self, key, str(data.get(key) or ""))
        self.started_at, self.started = float(data.get("started_at") or 0), bool(data.get("started"))

    def forget_card(self) -> None:
        self.token, self.player_id, self.started_at = "", "", 0.0
        self.last, self.paused_since = None, None

    def forget_tokens(self) -> None:
        """Der Kanal beim Relay ist weg: Alle Anmeldungen sind hinfällig."""
        self.forget_card()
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

    def candidates(self) -> list[dict]:
        excluded = {self.local_player_id, self.bridge.local_player_id} - {""}
        return [p for p in self.bridge.players.values()
                if p.get("state") == "playing" and self.is_visible(p) and p["player_id"] not in excluded
                and p.get("active_source") in (None, "", p["player_id"])]

    def state_for(self, player: dict, now: float) -> tuple[dict | None, dict | None]:
        queue = self.bridge.queues.get(player["player_id"])
        attrs = self.attributes_for(self.bridge.session_id, player, queue, self.bridge.players)
        return content_state(player, queue, attrs, now), attrs

    async def step(self, now: float) -> None:
        if not self.bridge.server_id or not self.bridge.players or not (self.start_token or self.token):
            return
        playing = self.candidates()
        if self.token:
            await self.keep(playing, now)
        if not self.token:
            await self.open(playing, now)

    async def keep(self, playing: list[dict], now: float) -> None:
        player = self.bridge.players.get(self.player_id)
        state, attrs = self.state_for(player, now) if player else (None, None)
        if state is None and self.last is not None:
            # Player weg oder leere Warteschlange: letzter Stand, angehalten.
            state = {k: v for k, v in self.last.items() if k not in _TIMELINE} | {"isPlaying": False}
        if state and state["isPlaying"]:
            self.paused_since = None
            if self.started_at and now - self.started_at > MAX_AGE and self.start_token:
                await self.end("Höchstdauer")
                return
        else:
            self.paused_since = self.paused_since or now
            others = [p for p in playing if p["player_id"] != self.player_id]
            if others and self.start_token:
                # Der Name des Players steht fest in der Karte: neue Karte statt Update.
                await self.end("anderer Player spielt")
                return
            if now - self.paused_since > PAUSE_GRACE:
                await self.end("Pause")
                return
        if state is None:
            return
        art = change_kind(self.last, state)
        if art == "position" and now - self.last_at < POSITION_MIN_INTERVAL:
            return
        # Radio und Pause haben kein Titelende; die Frist rechtzeitig erneuern.
        renew = "endsAt" not in state and now - self.last_at > OPEN_FRESHNESS / 2
        if art == "none" and not renew:
            return
        thumb = await self.thumb(attrs)
        devices = await self.push("update", state, thumb, now, priority=10 if art == "content" else 5)
        if devices is None:
            return  # Relay nicht erreichbar: beim nächsten Takt noch einmal
        if devices == 0:
            # Apple kennt das Token nicht mehr: weggewischt oder abgelaufen.
            log.info("Karte gibt es nicht mehr — neue erst beim nächsten Abschnitt")
            self.forget_card()
            self.bridge.save_state()
            return
        self.last, self.last_at = state, now

    async def open(self, playing: list[dict], now: float) -> None:
        if not playing:
            self.playing_since = None
            self.idle_since = self.idle_since or now
            if self.started and now - self.idle_since > PAUSE_GRACE:
                self.started = False
                self.bridge.save_state()
            return
        self.idle_since = None
        self.playing_since = self.playing_since or now
        if self.started or not self.start_token:
            return
        if now - self.playing_since < START_DELAY:
            asyncio.get_running_loop().call_later(START_DELAY, self.wake)
            return
        player = playing[0]
        state, attrs = self.state_for(player, now)
        if state is None:
            return
        devices = await self.push("start", state, await self.thumb(attrs), now, player=player)
        if devices:
            self.started, self.started_at = True, now
            self.bridge.save_state()

    def closing_state(self) -> dict:
        """Letzter Stand, angehalten. iOS verwirft einen Ende-Push ohne
        `content-state` stillschweigend, deshalb nie ohne Zustand senden —
        auch nicht nach einem Neustart der Brücke, wenn der Player weg ist."""
        state = self.last
        player = self.bridge.players.get(self.player_id)
        if state is None and player:
            state, _ = self.state_for(player, time.time())
        blank = {"playerId": self.player_id, "title": "", "artist": "", "isRadio": False,
                 "isSpokenWord": False, "isFavorite": False, "isStalled": False}
        return blank | {k: v for k, v in (state or {}).items() if k not in _TIMELINE} | {"isPlaying": False}

    async def end(self, reason: str) -> None:
        log.info("Karte beenden: %s", reason)
        token = self.token
        if await self.push("end", self.closing_state(), None, time.time()) is None:
            return
        self.forget_card()
        self.started = False
        self.playing_since = None
        self.bridge.save_state()
        # Nicht sofort abmelden: Der Relay stellt den letzten Push aus der
        # Warteschlange zu und kennt das Ziel schon.
        await self.bridge.relay_unregister("live_activity", token)

    async def push(self, event: str, state: dict | None, thumb: str | None, now: float,
                   player: dict | None = None, priority: int = 10) -> int | None:
        """Anzahl der Geräte, None bei einem Fehler."""
        body = {"channel_secret": self.bridge.channel_secret, "event": event, "priority": priority}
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
        log.info("Karte %s titel=%r spielt=%s bild=%s → %s, Geräte %s", event, (state or {}).get("title"),
                 (state or {}).get("isPlaying"), "artworkThumb" in body.get("content_state", {}), status, devices)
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
            data = await self.fetch_cover(attrs)
            if data is None:
                return None  # nicht merken: beim nächsten Push neu versuchen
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
            if token == self.token:
                # Die App hat die Karte beendet oder gesehen, dass sie weg ist.
                self.forget_card()
                self.started = bool(self.candidates())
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
        if token == self.token:
            if player_id and player_id != self.player_id:
                self.player_id, self.last = player_id, None
            return 200
        status = await self.bridge.register_token("live_activity", token)
        if status == 204:
            old, self.token = self.token, token
            # Hat Apple nur das Token gewechselt, läuft dieselbe Karte weiter und
            # ihr Alter zählt weiter; sonst ist sie eben erst geöffnet.
            if not (old and player_id == self.player_id):
                self.started_at = time.time()
            self.player_id, self.last, self.paused_since = player_id, None, None
            self.started = True
            if old:
                await self.bridge.relay_unregister("live_activity", old)
        return status

    async def switch_off(self, mine: set[str]) -> int:
        gone = [(k, t) for k, t in (("live_activity_start", self.start_token), ("live_activity", self.token))
                if t and t in mine]
        if any(k == "live_activity" for k, _ in gone):
            self.forget_card()
        if any(k == "live_activity_start" for k, _ in gone):
            self.start_token, self.started = "", False
        for kind, token in gone:
            await self.bridge.relay_unregister(kind, token)
        return len(gone)
