#!/usr/bin/env python3
"""Brücke Music Assistant → APNs-Push-Relay für die Fernsitzung von Mobile MA (#738).

Apples Modell (NowPlaying, iOS 27): Die Erweiterung der App lebt nur, solange die
App wach ist. Damit die Karte auf Sperrbildschirm und Kontrollzentrum auch im
Hintergrund aktuell bleibt, schickt ein Backend Pushes vom Typ `nowplaying`.
Music Assistant kann das nicht — diese Brücke hört die MA-Ereignisse und
reicht den Sitzungsstand an den Push-Relay (`POST /v1/session/<kanal>`).

Verteilung: ein Image für Docker (Umgebungsvariablen) und für Home Assistant
(Add-on-Optionen aus /data/options.json). Kanal und Secret beim Relay erzeugt
die Brücke beim ersten Start selbst und legt sie neben dem Zustand ab.

Ablauf:
  1. App/Erweiterung melden Token hier an (`POST /v1/session`): Update-Token je
     Sitzung (mit player_id) oder Push-to-Start-Token der App. Die Brücke
     registriert sie beim Relay (Kind nowplaying / nowplaying_start).
  2. Die Brücke hält eine WebSocket-Verbindung zum MA-Server, hört
     player_updated / queue_updated / queue_time_updated und baut daraus die
     Attribute der Sitzung (dieselben Felder wie `MARemoteSessionAttributes`).
  3. Sichtbare Änderungen (Titel, Zustand, Dauer, Geräte) gehen als `update`
     an den Relay; ohne laufende Sitzung startet ein spielender Player per
     `start` eine neue (Push-to-Start). Pausiert der Player länger als
     15 Minuten, endet die Sitzung (`end`).

Abhängigkeiten: websockets, aiohttp (siehe requirements.txt).
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import secrets
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import aiohttp
import websockets
from aiohttp import web

import activity
import panel

log = logging.getLogger("bridge")

BRIDGE_VERSION = "0.3.0"
DEFAULT_RELAY_URL = "https://push.hanold.online"


def _addon_options() -> dict:
    """Home Assistant: Der Supervisor legt die Add-on-Optionen als JSON ab.
    Unter Docker fehlt die Datei, dann gelten nur die Umgebungsvariablen."""
    try:
        data = json.loads(Path(os.environ.get("OPTIONS_PATH", "/data/options.json")).read_text())
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


_OPTIONS = _addon_options()


def setting(name: str, default: str = "") -> str:
    """Umgebungsvariable NAME, sonst Add-on-Option name, sonst der Standard."""
    value = os.environ.get(name)
    if value is None or value == "":
        value = _OPTIONS.get(name.lower())
    return str(value).strip() if value not in (None, "") else default


MA_URL = setting("MA_URL").rstrip("/")
MA_TOKEN = setting("MA_TOKEN")
# Der Relay ist fest und keine Einstellung für Nutzer (Sven, 27.11.2026): keine
# Add-on-Option, nicht in compose.yaml. Nur der Testaufbau mit eigenem Relay
# (compose.dev.yaml) setzt die Umgebungsvariable.
RELAY_URL = (os.environ.get("RELAY_URL") or DEFAULT_RELAY_URL).strip().rstrip("/")
CHANNEL_ID = setting("CHANNEL_ID")
CHANNEL_SECRET = setting("CHANNEL_SECRET")
RELAY_APP = setting("RELAY_APP", "mobilema")
RELAY_APNS_ENV = setting("RELAY_APNS_ENV")  # "" = Standard des Relays
LOCAL_PLAYER_ID = setting("LOCAL_PLAYER_ID")
BRIDGE_LISTEN = setting("BRIDGE_LISTEN", "0.0.0.0:8090")
STATE_PATH = Path(setting("STATE_PATH", "/data/state.json"))
LOG_LEVEL = setting("LOG_LEVEL", "INFO").upper()
PAUSE_GRACE = 15 * 60
ELAPSED_TOLERANCE = 30.0  # Zeitticks erst ab so vielen Sekunden Abweichung pushen
# Apple stellt Pushes verzögert zu, und jeder unnötige kostet Zustellbudget
# (28.11.2026: drei bis vier Pushes für EINEN Start, weil der Server beim
# Anlaufen eines Titels eine Salve von Ständen schickt). Deshalb: erst senden,
# wenn die Salve vorbei ist, und reine Positionssprünge nicht dichter als alle
# zehn Sekunden.
SETTLE_SECONDS = float(setting("SETTLE_SECONDS", "1.5"))
POSITION_MIN_INTERVAL = float(setting("POSITION_MIN_INTERVAL", "10"))


# Sekunden zwischen 1970-01-01 und 2001-01-01 (UTC), Apples Bezugsdatum.
APPLE_EPOCH_OFFSET = 978307200


def apple_time(ts: float | None) -> float:
    """Zeitpunkt als Sekunden seit 2001-01-01 UTC — so liest ein `JSONDecoder`
    ohne Datumsstrategie ein `Date`, und so dekodiert iOS die Attribute eines
    Fernsitzungs-Pushes. ISO-Text (bis 0.1.9) ließ das Dekodieren scheitern;
    die Erweiterung der App stürzte dann bei jedem Push ab (Mobile MA #1090)."""
    return round((ts if ts else time.time()) - APPLE_EPOCH_OFFSET, 3)


def unix_time(stamp) -> float | None:
    """Der Zeitstempel eines Sitzungsstands als Unix-Zeit — Zahl (seit 0.1.10)
    oder ISO-Text (ältere Stände im Speicher)."""
    if isinstance(stamp, bool):
        return None
    if isinstance(stamp, (int, float)):
        return float(stamp) + APPLE_EPOCH_OFFSET
    try:
        return datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp()
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------- Projektion

def is_group(p: dict) -> bool:
    t = (p.get("type") or "").lower()
    return t in ("group", "sync_group") or bool(p.get("group_childs"))


def device_kind(p: dict) -> str:
    # `multi_channel` (MA ≥ 2.11.0b10, Chromecast-Paar) wie `stereo_pair` —
    # so ordnet es auch die App ein (MAPlayer.isPairType), sonst meldete der
    # Push für einen Cast-Verbund „tv“.
    if is_group(p) or (p.get("type") or "").lower() in ("stereo_pair", "multi_channel"):
        return "speaker"
    prov = (p.get("provider") or "").lower()
    if prov in ("chromecast", "cast", "googlecast", "androidtv", "android_tv", "appletv"):
        return "tv"
    if prov in ("fully_kiosk", "fully"):
        return "tablet"
    if prov in ("iphone", "ios", "ma_ios"):
        return "phone"
    if prov in ("musicassistant", "ma_web", "web", "browser"):
        return "web"
    return "speaker"


def device_level(p: dict) -> float | None:
    raw = (p.get("group_volume") if is_group(p) else None) or p.get("volume_level")
    if raw is None:
        return None
    return max(0.0, min(100.0, float(raw))) / 100.0


def projection(p: dict) -> dict:
    return {
        "id": p["player_id"],
        "name": p.get("name") or p["player_id"],
        "kind": device_kind(p),
        "volume": device_level(p),
        "canSetVolume": "volume_set" in (p.get("supported_features") or []),
    }


def is_visible(p: dict) -> bool:
    return bool(p.get("available", True)) and bool(p.get("enabled", True)) \
        and not p.get("hide_in_ui", False) and not p.get("private", False)


def thumb_image(media: dict | None) -> dict | None:
    if not media:
        return None
    for img in ((media.get("metadata") or {}).get("images") or []):
        if img.get("type") == "thumb":
            return img
    return None


def attributes_for(session_id: str, player: dict, queue: dict | None, players: dict) -> dict | None:
    """Sitzungsattribute für einen Player — nil, wenn nichts anzuzeigen ist."""
    # Fremde Quelle (TV-Ton am Sonos, Spotify Connect): Der Titel in der
    # MA-Warteschlange ist dann veraltet, wahr ist `current_media` — dieselbe
    # Regel wie in der App (27.11.2026: die Brücke pushte 45 Minuten lang den
    # zuletzt aus MA gespielten Titel für einen Sonos mit TV-Ton).
    source = player.get("active_source")
    if source and source != player["player_id"]:
        return external_attributes(session_id, player, players)
    item = (queue or {}).get("current_item") or player.get("current_item")
    if not item:
        return None
    media = item.get("media_item") or {}
    title = media.get("name") or item.get("name")
    if not title:
        return None
    artists = ", ".join(a.get("name", "") for a in (media.get("artists") or []) if a.get("name"))
    album = (media.get("album") or {}).get("name")
    duration = item.get("duration") or media.get("duration")
    thumb = thumb_image(media) or thumb_image(media.get("album"))
    proxy_id = (thumb or {}).get("proxy_id")
    path = (thumb or {}).get("path")
    if proxy_id:
        artwork_key = f"proxy:{proxy_id}"
    elif path:
        artwork_key = f"url:{(thumb or {}).get('provider') or ''}|{path}"
    else:
        artwork_key = f"uri:{media.get('uri')}" if media.get("uri") else None
    # Geräte: Mitglieder einer Gruppe, sonst der Player selbst.
    members = [players[c] for c in (player.get("group_childs") or []) if c in players and is_visible(players[c])]
    devices = [projection(m) for m in members] or [projection(player)]
    elapsed = (queue or {}).get("elapsed_time")
    anchored = (queue or {}).get("elapsed_time_last_updated")
    return {
        "id": session_id,
        "playerId": player["player_id"],
        "devices": devices,
        "title": title,
        "artist": artists or None,
        "album": album,
        "isPlaying": player.get("state") == "playing",
        "elapsed": float(elapsed) if elapsed is not None else None,
        "duration": float(duration) if duration else None,
        "timestamp": apple_time(anchored),
        "artworkKey": artwork_key,
        "artworkFile": None,
        "artworkPath": path,
        "artworkProxyId": proxy_id,
    }


def external_attributes(session_id: str, player: dict, players: dict) -> dict | None:
    media = player.get("current_media") or {}
    title = (media.get("title") or "").strip()
    if not title:
        return None
    path = media.get("image_url")
    duration = media.get("duration")
    elapsed = media.get("elapsed_time")
    members = [players[c] for c in (player.get("group_childs") or []) if c in players and is_visible(players[c])]
    return {
        "id": session_id,
        "playerId": player["player_id"],
        "devices": [projection(m) for m in members] or [projection(player)],
        "title": title,
        "artist": media.get("artist") or None,
        "album": media.get("album") or None,
        "isPlaying": player.get("state") == "playing",
        "elapsed": float(elapsed) if elapsed is not None else None,
        "duration": float(duration) if duration and duration > 0 else None,
        "timestamp": apple_time(media.get("elapsed_time_last_updated")),
        "artworkKey": f"url:|{path}" if path else (f"uri:{media.get('uri')}" if media.get("uri") else None),
        "artworkFile": None,
        "artworkPath": path,
        "artworkProxyId": None,
    }


def without_nulls(value):
    """Die Nutzlast ohne null-Werte. Apples Beispiele für Fernsitzungs-Pushes
    enthalten keine; fehlende Felder liest die App als „nicht gesetzt“. Auf
    iOS 27.2.1 stürzte die Erweiterung bei jedem unserer Pushes im
    NowPlaying-Framework ab (28.11.2026) — null-Werte sind der Verdacht."""
    if isinstance(value, dict):
        return {k: without_nulls(v) for k, v in value.items() if v is not None}
    if isinstance(value, list):
        return [without_nulls(v) for v in value]
    return value


def visibly_changed(old: dict | None, new: dict) -> bool:
    return change_kind(old, new) != "none"


def change_kind(old: dict | None, new: dict) -> str:
    """„content“ (Titel, Zustand, Geräte …), „position“ (nur gespult) oder „none“."""
    if old is None:
        return "content"
    keys = ("playerId", "devices", "title", "artist", "album", "isPlaying", "duration", "artworkKey")
    if any(old.get(k) != new.get(k) for k in keys):
        return "content"
    # Position: beide Stände auf denselben Augenblick hochrechnen. Läuft der
    # Titel einfach weiter, ist das keine Änderung — das iPhone zählt selbst
    # (27.11.2026: der Vergleich der rohen Positionen pushte alle zwei Minuten).
    # Nur Spulen oder ein Neustart des Titels weicht ab.
    now = time.time()
    a, b = position_at(old, now), position_at(new, now)
    if a is None and b is None:
        return "none"
    return "position" if abs((a or 0) - (b or 0)) > ELAPSED_TOLERANCE else "none"


def position_at(attrs: dict, moment: float) -> float | None:
    """Wiedergabeposition eines Sitzungsstands zum Zeitpunkt `moment`."""
    elapsed = attrs.get("elapsed")
    if elapsed is None:
        return None
    if not attrs.get("isPlaying"):
        return float(elapsed)
    anchor = unix_time(attrs.get("timestamp"))
    if anchor is None:
        return float(elapsed)
    return float(elapsed) + (moment - anchor)


# ---------------------------------------------------------------- Zustand

class Bridge:
    def __init__(self) -> None:
        self.players: dict[str, dict] = {}
        self.queues: dict[str, dict] = {}
        self.server_id: str | None = None
        self.server_version: str | None = None
        # session_id -> {"player_id": str}; Sitzungen, deren Update-Token beim Relay liegt.
        self.sessions: dict[str, dict] = {}
        # Push-to-Start-Token der App ("" = keines). Eine Brücke bedient ein Gerät
        # je Server-Kennung; meldet sich ein zweites, löst es das erste ab.
        self.start_token = ""
        self.last_sent: dict[str, dict] = {}
        self.paused_since: dict[str, float] = {}
        self.http: aiohttp.ClientSession | None = None
        self.publish_task: asyncio.Task | None = None
        self.ws = None
        self.fetching: set[str] = set()
        self.last_push_at: dict[str, float] = {}
        self.followup: asyncio.Task | None = None
        self.channel_id = CHANNEL_ID
        self.channel_secret = CHANNEL_SECRET
        # Anmeldungen und Abmeldungen nacheinander: Beide warten auf den Relay,
        # und ein „start“ während eines „off“ würde sonst gleich mit verworfen.
        self.session_lock = asyncio.Lock()
        self.local_player_id = LOCAL_PLAYER_ID
        self.activity = activity.LiveActivity(self, attributes_for, is_visible, MA_URL, MA_TOKEN)
        self.load_state()
        self.ensure_channel()

    # -- Persistenz (Sitzung ↔ Player, damit ein Neustart der Brücke nichts vergisst)
    def load_state(self) -> None:
        try:
            data = json.loads(STATE_PATH.read_text())
            self.sessions = data.get("sessions", {})
            self.start_token = str(data.get("start_token") or "")
            self.stored_channel = data.get("channel") or {}
            self.activity.load(data.get("activity") or {})
        except Exception:
            self.stored_channel = {}

    def ensure_channel(self) -> None:
        """Kanal beim Relay: vorgegeben (Umgebung), sonst der gespeicherte, sonst
        ein neuer. Die erste Registrierung legt ihn beim Relay an und fixiert
        das Secret — deshalb muss er Neustarts überleben."""
        if self.channel_id and self.channel_secret:
            return
        if self.stored_channel.get("id") and self.stored_channel.get("secret"):
            self.channel_id, self.channel_secret = self.stored_channel["id"], self.stored_channel["secret"]
            return
        self.channel_id, self.channel_secret = str(uuid.uuid4()), secrets.token_urlsafe(32)
        self.stored_channel = {"id": self.channel_id, "secret": self.channel_secret}
        # Ein neuer Kanal kennt die alten Anmeldungen nicht.
        self.sessions, self.start_token = {}, ""
        self.activity.forget_tokens()
        if not self.save_state():
            log.warning("Kanal nicht gespeichert — ohne beständiges /data gehen die Anmeldungen bei jedem Neustart verloren")

    def save_state(self) -> bool:
        try:
            STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
            tmp = STATE_PATH.with_suffix(".tmp")
            tmp.write_text(json.dumps({"sessions": self.sessions, "start_token": self.start_token,
                                       "channel": self.stored_channel, "activity": self.activity.dump()}))
            os.chmod(tmp, 0o600)  # enthält das Kanal-Secret und Push-Token
            os.replace(tmp, STATE_PATH)
            return True
        except Exception as e:
            log.warning("Zustand nicht gespeichert: %s", e)
            return False

    @property
    def session_id(self) -> str:
        return f"mobilema-{self.server_id}"

    # -- Relay
    async def relay_register(self, kind: str, token: str) -> int:
        body = {"channel_id": self.channel_id, "channel_secret": self.channel_secret, "device_token": token,
                "kind": kind, "app": RELAY_APP, "content_mode": "metadata"}
        if RELAY_APNS_ENV:
            body["environment"] = RELAY_APNS_ENV
        async with self.http.post(f"{RELAY_URL}/v1/register", json=body) as r:
            text = await r.text()
            log.info("relay register kind=%s → %s %s", kind, r.status, text.strip()[:120])
            return r.status

    async def relay_unregister(self, kind: str, token: str) -> None:
        """Ein abgelöstes Token beim Relay abmelden. Jede neue Sitzung bringt ein
        neues Token; ohne Abmelden sammeln sie sich im Kanal, bis der Relay bei
        zehn Geräten keine Anmeldung mehr annimmt (27.11.2026: sechs Token in
        fünf Minuten)."""
        # Der Relay prüft die Abmeldung wie eine Anmeldung: ohne gültiges `kind`
        # lehnt er sie mit 400 ab (28.11.2026).
        body = {"channel_id": self.channel_id, "channel_secret": self.channel_secret, "device_token": token,
                "kind": kind, "app": RELAY_APP}
        try:
            async with self.http.post(f"{RELAY_URL}/v1/unregister", json=body) as r:
                log.info("relay unregister → %s", r.status)
        except Exception as e:
            log.warning("relay unregister fehlgeschlagen: %s", e)

    def rotate_channel(self) -> None:
        """Neuer Kanal, wenn der alte voll ist (Geräte-Limit des Relays): Die
        alten Token kennt die Brücke nicht mehr, abmelden kann sie sie nicht.
        Nur für selbst erzeugte Kanäle — ein vorgegebener bleibt."""
        self.channel_id, self.channel_secret = str(uuid.uuid4()), secrets.token_urlsafe(32)
        self.stored_channel = {"id": self.channel_id, "secret": self.channel_secret}
        self.sessions, self.start_token = {}, ""
        self.activity.forget_tokens()
        self.last_sent.clear()
        self.save_state()
        log.warning("Kanal beim Relay war voll — neuer Kanal %s…, die App meldet sich neu", self.channel_id[:8])

    async def register_token(self, kind: str, token: str) -> int:
        """Anmelden; ist der selbst erzeugte Kanal voll (409), einmal mit neuem Kanal."""
        status = await self.relay_register(kind, token)
        if status == 409 and not (CHANNEL_ID and CHANNEL_SECRET):
            self.rotate_channel()
            status = await self.relay_register(kind, token)
        return status

    async def relay_session(self, event: str, attributes: dict) -> None:
        body = {"channel_secret": self.channel_secret, "event": event, "attributes": without_nulls(attributes)}
        try:
            async with self.http.post(f"{RELAY_URL}/v1/session/{self.channel_id}", json=body) as r:
                text = await r.text()
                log.info("push %s titel=%r spielt=%s → %s %s", event, attributes.get("title"),
                         attributes.get("isPlaying"), r.status, text.strip()[:120])
                if r.status == 404 and (self.sessions or self.start_token):
                    self.channel_gone()
        except Exception as e:
            log.warning("push %s fehlgeschlagen: %s", event, e)

    def channel_gone(self) -> None:
        """Der Relay räumt Kanäle ohne Gerät ab (abgelaufene Token, Neustart).
        Anmeldungen vergessen, damit die nächste Meldung der App den Kanal neu
        anlegt statt als „unchanged“ quittiert zu werden."""
        log.warning("Relay kennt den Kanal nicht mehr — Anmeldungen verworfen, die App meldet sich neu")
        self.sessions, self.start_token = {}, ""
        self.activity.forget_tokens()
        self.last_sent.clear()
        self.save_state()

    async def relay_activity(self, body: dict) -> tuple[int, int | None]:
        """Live-Aktivitäts-Push; (Status, Zahl der Geräte). Status 0 = nicht erreichbar."""
        try:
            async with self.http.post(f"{RELAY_URL}/v1/activity/{self.channel_id}", json=body) as r:
                if r.status != 202:
                    log.warning("Karte %s abgelehnt: %s %s", body.get("event"), r.status, (await r.text()).strip()[:120])
                    return r.status, None
                return r.status, int((await r.json(content_type=None)).get("devices", 0))
        except Exception as e:
            log.warning("Karte %s fehlgeschlagen: %s", body.get("event"), e)
            return 0, None

    # -- Veröffentlichen
    def loop_later(self, delay: float) -> None:
        """Einmal nachfassen, wenn ein Positionssprung zurückgestellt wurde."""
        if self.followup and not self.followup.done():
            return

        async def later():
            await asyncio.sleep(delay)
            self.schedule_publish()
        self.followup = asyncio.create_task(later())

    def schedule_publish(self) -> None:
        self.activity.wake()
        if self.publish_task and not self.publish_task.done():
            self.publish_task.cancel()
        self.publish_task = asyncio.create_task(self._publish_later())

    async def _publish_later(self) -> None:
        await asyncio.sleep(SETTLE_SECONDS)
        try:
            await self.publish()
        except Exception:
            log.exception("publish fehlgeschlagen")

    async def publish(self) -> None:
        if not self.server_id:
            return
        now = time.time()
        # Laufende Sitzungen (Update-Token bekannt) aktuell halten.
        for sid, info in list(self.sessions.items()):
            if sid != self.session_id:
                continue
            player = self.players.get(info.get("player_id", ""))
            if not player:
                continue
            attrs = attributes_for(sid, player, self.queues.get(player["player_id"]), self.players)
            if attrs is None:
                if sid not in self.last_sent:
                    # Nichts anzuzeigen und nie etwas gesendet: kein leerer Push
                    # (28.11.2026: „titel=None“ gleich nach dem Start der Brücke).
                    continue
                attrs = dict(self.last_sent[sid])
                attrs["isPlaying"] = False
            if not attrs["isPlaying"]:
                since = self.paused_since.setdefault(sid, now)
                if now - since > PAUSE_GRACE:
                    await self.relay_session("end", {"id": sid})
                    self.sessions.pop(sid, None)
                    self.last_sent.pop(sid, None)
                    self.paused_since.pop(sid, None)
                    self.save_state()
                    continue
            else:
                self.paused_since.pop(sid, None)
            art = change_kind(self.last_sent.get(sid), attrs)
            if art == "position" and now - self.last_push_at.get(sid, 0) < POSITION_MIN_INTERVAL:
                # Zu dicht am letzten Push: später noch einmal ansehen, falls
                # bis dahin kein weiterer Stand kommt.
                self.loop_later(POSITION_MIN_INTERVAL)
                continue
            if art != "none":
                await self.relay_session("update", attrs)
                self.last_sent[sid] = attrs
                self.last_push_at[sid] = now
        # Push-to-Start: keine laufende Sitzung, aber ein fremder Player spielt.
        # Nur bei SICHTBARER Änderung (Titel, Zustand, …) — Position und
        # Zeitstempel ändern sich mit jedem Stand.
        if self.start_token and self.session_id not in self.sessions:
            playing = [p for p in self.players.values()
                       if p.get("state") == "playing" and is_visible(p) and p["player_id"] != LOCAL_PLAYER_ID
                       and (p.get("active_source") in (None, "", p["player_id"]))]
            log.debug("publish: keine Sitzung, spielend=%s", [p.get("name") for p in playing])
            if playing:
                p = playing[0]
                attrs = attributes_for(self.session_id, p, self.queues.get(p["player_id"]), self.players)
                if attrs is None:
                    log.info("publish: %s spielt, aber keine Attribute (queue bekannt=%s)", p.get("name"), p["player_id"] in self.queues)
                elif visibly_changed(self.last_sent.get("start"), attrs):
                    await self.relay_session("start", attrs)
                    self.last_sent["start"] = attrs

    # -- MA
    async def ma_loop(self) -> None:
        url = MA_URL.replace("http://", "ws://").replace("https://", "wss://") + "/ws"
        delay = 1
        while True:
            try:
                async with websockets.connect(url, max_size=16 * 1024 * 1024) as ws:
                    info = json.loads(await ws.recv())
                    self.server_id = info.get("server_id")
                    self.server_version = info.get("server_version")
                    log.info("MA verbunden version=%s server=%s", info.get("server_version"), self.server_id)
                    await self.command(ws, "auth", {"token": MA_TOKEN})
                    self.ws = ws
                    await self.load_state_from_ma(ws)
                    delay = 1
                    async for raw in ws:
                        self.handle(json.loads(raw))
            except Exception as e:
                log.warning("MA-Verbindung: %s — neuer Versuch in %ss", e, delay)
            self.ws = None
            await asyncio.sleep(delay)
            delay = min(30, delay * 2)

    async def command(self, ws, command: str, args: dict | None = None) -> dict:
        mid = str(uuid.uuid4())
        await ws.send(json.dumps({"message_id": mid, "command": command, "args": args or {}}))
        parts: list = []
        while True:
            msg = json.loads(await ws.recv())
            if msg.get("message_id") != mid:
                if "event" in msg:
                    self.handle(msg)
                continue
            if msg.get("error_code") is not None:
                raise RuntimeError(f"{command}: {msg.get('details')}")
            result = msg.get("result")
            if msg.get("partial"):
                parts.extend(result or [])
                continue
            if parts:
                parts.extend(result or [])
                return parts
            return result

    async def load_state_from_ma(self, ws) -> None:
        players = await self.command(ws, "players/all", {"return_disabled": True}) or []
        self.players = {p["player_id"]: p for p in players}
        for p in players:
            if p.get("state") in ("playing", "paused"):
                try:
                    q = await self.command(ws, "player_queues/get", {"queue_id": p["player_id"]})
                    if q and q.get("queue_id"):
                        self.queues[q["queue_id"]] = q
                except Exception as e:
                    log.debug("queue %s: %s", p["player_id"], e)
        log.info("Zustand: %d Player, %d Queues", len(self.players), len(self.queues))
        self.schedule_publish()

    def ensure_queue(self, player_id: str) -> None:
        """Spielender Player ohne bekannte Warteschlange: nachladen. Sonst bliebe
        die Brücke blind, bis der Server von sich aus queue_updated schickt
        (28.09.: nach einem Neustart kam nur queue_time_updated, das ohne
        bekannte Warteschlange verworfen wurde)."""
        if player_id in self.queues or player_id in self.fetching or not self.ws:
            return
        p = self.players.get(player_id)
        if not p or p.get("state") not in ("playing", "paused"):
            return
        self.fetching.add(player_id)

        async def fetch():
            try:
                q = await self.command(self.ws, "player_queues/get", {"queue_id": player_id})
                if q and q.get("queue_id"):
                    self.queues[q["queue_id"]] = q
                    log.info("Warteschlange nachgeladen: %s", q["queue_id"])
                    self.schedule_publish()
            except Exception as e:
                log.debug("queue %s: %s", player_id, e)
            finally:
                self.fetching.discard(player_id)
        asyncio.create_task(fetch())

    def handle(self, msg: dict) -> None:
        ev = msg.get("event")
        data = msg.get("data")
        oid = msg.get("object_id")
        if ev in ("player_updated", "player_added") and isinstance(data, dict) and data.get("player_id"):
            cached = self.players.get(data["player_id"], {})
            merged = dict(cached)
            merged.update(data)
            self.players[data["player_id"]] = merged
            self.ensure_queue(data["player_id"])
            self.schedule_publish()
        elif ev == "player_removed" and oid:
            self.players.pop(oid, None)
            self.queues.pop(oid, None)
            self.schedule_publish()
        elif ev == "queue_updated" and isinstance(data, dict) and data.get("queue_id"):
            self.queues[data["queue_id"]] = data
            log.info("queue_updated %s: %s", data["queue_id"][:10], ((data.get("current_item") or {}).get("name") or "-"))
            self.schedule_publish()
        elif ev == "queue_time_updated" and oid and isinstance(data, (int, float)):
            if oid not in self.queues:
                self.ensure_queue(oid)
                return
            self.queues[oid]["elapsed_time"] = float(data)
            self.queues[oid]["elapsed_time_last_updated"] = time.time()
            self.schedule_publish()

    # -- HTTP (App / Erweiterung)
    async def handle_session(self, request: web.Request) -> web.Response:
        try:
            body = await request.json()
        except Exception:
            return web.json_response({"error": "ungültiges JSON"}, status=400)
        kind = body.get("kind")
        token = (body.get("token") or "").lower()
        cards = ("activity_start", "activity_update", "activity_end")
        if kind not in ("update", "start", "off", *cards) or not token:
            return web.json_response({"error": "kind (update|start|off|activity_*) und token nötig"}, status=400)
        async with self.session_lock:
            if kind == "off":
                extra = body.get("tokens")
                mine = {str(t).lower() for t in (extra if isinstance(extra, list) else []) if t} | {token}
                return await self.switch_off(token, mine)
            if kind in cards:
                return await self.register_activity(kind, token, body)
            return await self.register_session(kind, token, body)

    async def register_activity(self, kind: str, token: str, body: dict) -> web.Response:
        if kind == "activity_update" and not body.get("player_id"):
            return web.json_response({"error": "player_id nötig"}, status=400)
        try:
            status = await self.activity.register(kind, token, body)
        except Exception as e:
            return web.json_response({"error": f"Relay nicht erreichbar: {e}"}, status=502)
        if status not in (200, 204):
            return web.json_response({"error": f"Relay {status}"}, status=502)
        self.save_state()
        self.activity.wake()
        return web.json_response({"ok": True})

    async def register_session(self, kind: str, token: str, body: dict) -> web.Response:
        if kind == "update":
            sid, pid = body.get("session_id"), body.get("player_id")
            if not sid or not pid:
                return web.json_response({"error": "session_id und player_id nötig"}, status=400)
            bekannt = self.sessions.get(sid) or {}
            if bekannt.get("player_id") == pid and bekannt.get("token") == token:
                # Dieselbe Anmeldung nach jedem Wecken (die Erweiterung startet je
                # Push neu). Kein erneuter Push, sonst weckt er die Erweiterung, die
                # sich neu meldet, worauf wieder ein Push folgt — jede Minute (28.09.).
                return web.json_response({"ok": True, "unchanged": True})
            try:
                status = await self.register_token("nowplaying", token)
            except Exception as e:
                return web.json_response({"error": f"Relay nicht erreichbar: {e}"}, status=502)
            if status != 204:
                return web.json_response({"error": f"Relay {status}"}, status=502)
            # `sessions` neu lesen: ein voller Kanal wurde eben ersetzt.
            abgeloest = (self.sessions.get(sid) or {}).get("token")
            self.sessions[sid] = {"player_id": pid, "token": token}
            if abgeloest and abgeloest != token:
                await self.relay_unregister("nowplaying", abgeloest)
            # Kein erzwungener Push mehr nach der Anmeldung: Die App startet die
            # Sitzung mit dem aktuellen Stand; gepusht wird, wenn er sich danach
            # sichtbar ändert (28.11.2026: jede Anmeldung kostete einen Push).
            log.info("Sitzung %s folgt Player %s", sid, pid)
        else:
            if self.start_token == token:
                # Die App meldet ihr Push-to-Start-Token bei jedem Start erneut.
                return web.json_response({"ok": True, "unchanged": True})
            try:
                status = await self.register_token("nowplaying_start", token)
            except Exception as e:
                return web.json_response({"error": f"Relay nicht erreichbar: {e}"}, status=502)
            if status != 204:
                return web.json_response({"error": f"Relay {status}"}, status=502)
            abgeloest, self.start_token = self.start_token, token
            if abgeloest:
                await self.relay_unregister("nowplaying_start", abgeloest)
        self.save_state()
        self.schedule_publish()
        return web.json_response({"ok": True})

    async def switch_off(self, token: str, mine: set[str]) -> web.Response:
        """#1100: Die App hat die Fernsitzung ausgeschaltet. Ihre Token beim
        Relay abmelden und vergessen — danach pusht die Brücke diesem Gerät
        nichts mehr, bis sich die App wieder meldet. Der Port hat keine
        Anmeldung: Abgemeldet wird nur, was die App mitschickt UND die Brücke
        kennt; ein Token eines anderen Geräts bleibt."""
        cards = await self.activity.switch_off(mine)
        start = self.start_token if self.start_token in mine else ""
        sessions = {sid: info for sid, info in self.sessions.items() if info.get("token") in mine}
        if not start and not sessions:
            if cards:
                self.save_state()
                log.info("Live-Aktivität abgemeldet — %d Token", cards)
                return web.json_response({"ok": True})
            # Schon abgemeldet (oder fremdes Token): nichts zu tun.
            return web.json_response({"ok": True, "unchanged": True})
        # Erst vergessen und speichern, dann beim Relay abmelden: Ab hier geht
        # kein Push mehr an diese Token, auch während die Abmeldung läuft.
        if start:
            self.start_token = ""
            self.last_sent.pop("start", None)
        for sid in sessions:
            self.sessions.pop(sid, None)
            self.last_sent.pop(sid, None)
            self.paused_since.pop(sid, None)
            self.last_push_at.pop(sid, None)
        self.save_state()
        if start:
            await self.relay_unregister("nowplaying_start", start)
        for info in sessions.values():
            await self.relay_unregister("nowplaying", info["token"])
        log.info("Fernsitzung in der App ausgeschaltet — %d Token abgemeldet, keine Pushes mehr an dieses Gerät",
                 (1 if start else 0) + len(sessions) + cards)
        return web.json_response({"ok": True})

    async def handle_health(self, request: web.Request) -> web.Response:
        # Ohne Token: der Endpunkt ist im Heimnetz offen.
        return web.json_response({"ok": True, "version": BRIDGE_VERSION, "server": self.server_id,
                                  "connected": self.ws is not None, "players": len(self.players),
                                  "sessions": {sid: info.get("player_id") for sid, info in self.sessions.items()},
                                  "startTokens": 1 if self.start_token else 0,
                                  "card": {"paired": bool(self.activity.start_token), "running": bool(self.activity.token)}})

    # -- Seite (Home-Assistant-Seitenleiste per Ingress, Docker unter /)
    async def now_playing(self) -> list[dict]:
        """Was die Fernsitzung und die Karte gerade zeigen; ohne Anmeldung der
        erste spielende Player."""
        ids = [i.get("player_id") for i in self.sessions.values()] + [self.activity.player_id]
        shown = [self.players[i] for i in dict.fromkeys(ids) if i in self.players]
        # Die Anmeldung hängt am Player von damals. Spielt er nicht, aber ein
        # anderer, ist der andere das, was läuft.
        playing = [p for p in shown if p.get("state") == "playing"] or self.activity.candidates()[:1]
        entries = []
        for player in playing or shown[:1]:
            state, attrs = self.activity.state_for(player, time.time())
            if not state:
                continue
            # Gruppe samt Mitgliedern nennen, ohne den Namen zu wiederholen.
            names = [player.get("name") or player["player_id"]]
            names += [n for c in (player.get("group_childs") or []) if (n := (self.players.get(c) or {}).get("name"))]
            try:
                thumb = await asyncio.wait_for(self.activity.thumb(attrs), 3)
            except Exception:
                thumb = None  # die Seite wartet nicht auf ein Cover
            entries.append({"title": state["title"], "artist": state["artist"], "playing": state["isPlaying"],
                            "speakers": list(dict.fromkeys(names)), "thumb": thumb})
        return entries

    async def handle_panel(self, request: web.Request) -> web.Response:
        status = {"version": BRIDGE_VERSION, "connected": self.ws is not None,
                  "server_version": self.server_version, "players": len(self.players),
                  "sessions": len(self.sessions), "start": bool(self.start_token),
                  "now": await self.now_playing() if self.ws is not None else []}
        body = panel.render(panel.language(request.headers.get("Accept-Language")), status)
        return web.Response(text=body, content_type="text/html", headers={"Cache-Control": "no-store"})

    async def handle_asset(self, request: web.Request) -> web.Response:
        found = panel.asset(request.match_info["name"])
        if not found:
            raise web.HTTPNotFound()
        data, mime = found
        return web.Response(body=data, content_type=mime, headers={"Cache-Control": "max-age=86400"})


async def main() -> None:
    logging.basicConfig(level=getattr(logging, LOG_LEVEL, logging.INFO), format="%(asctime)s %(levelname)s %(message)s")
    if not (MA_URL and MA_TOKEN):
        log.error("MA_URL und MA_TOKEN sind Pflicht (Docker: Umgebungsvariablen, Home Assistant: Add-on-Konfiguration)")
        sys.exit(2)
    if not MA_URL.startswith(("http://", "https://")):
        log.error("MA_URL muss mit http:// oder https:// beginnen: %s", MA_URL)
        sys.exit(2)
    bridge = Bridge()
    bridge.http = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15))
    app = web.Application()
    app.router.add_post("/v1/session", bridge.handle_session)
    app.router.add_get("/healthz", bridge.handle_health)
    app.router.add_get("/", bridge.handle_panel)
    app.router.add_get("/{name}", bridge.handle_asset)
    host, port = BRIDGE_LISTEN.rsplit(":", 1)
    # Kein Zugriffsprotokoll: Der Healthcheck fragt alle 30 Sekunden und füllte
    # sonst das Protokoll. Anmeldungen der App protokolliert handle_session selbst.
    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    await web.TCPSite(runner, host or "0.0.0.0", int(port)).start()
    log.info("Brücke %s hört auf %s, MA %s, Relay %s, Kanal %s…", BRIDGE_VERSION, BRIDGE_LISTEN, MA_URL, RELAY_URL,
             bridge.channel_id[:8])
    log.info("Unofficial: Mobile MA, an independent app for Music Assistant on iPhone, iPad, Mac and Apple TV: %s",
             panel.APP_STORE.format(ct="HA-Bridge-log"))
    cards = asyncio.create_task(bridge.activity.run())  # Referenz halten
    try:
        await bridge.ma_loop()
    finally:
        cards.cancel()


if __name__ == "__main__":
    asyncio.run(main())
