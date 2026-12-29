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
     `start` eine neue (Push-to-Start). Wann eine Sitzung endet (`end`),
     steht in lifetime.py.

Abhängigkeiten: websockets, aiohttp (siehe requirements.txt).
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import os
import re
import secrets
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

import aiohttp
import websockets
from aiohttp import web

import activity
import alarms
import lifetime
import panel
import ha_language
import presence

log = logging.getLogger("bridge")

BRIDGE_VERSION = "0.7.2"
# Über die Seitenleiste von Home Assistant kommt jede Anfrage von dieser festen
# Adresse im internen Netz, und Home Assistant hat die Anmeldung geprüft. Port
# 8090 im Heimnetz hat keine eigene Anmeldung — dort gibt es keine Tasten.
# Wecker verlangen dort das MA-Token der App (#361), Anmeldungen der App
# tragen ein Gerätegeheimnis (#1214).
INGRESS = "172.30.32.2"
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
# Anwesenheit: Als Home-Assistant-App kommt das Token vom Supervisor.
HA_PERSON = setting("HA_PERSON")
HA_URL = os.environ.get("HA_URL", "").strip() or (presence.SUPERVISOR_URL if os.environ.get("SUPERVISOR_TOKEN") else "")
HA_TOKEN = os.environ.get("HA_TOKEN", "").strip() or os.environ.get("SUPERVISOR_TOKEN", "")
BRIDGE_LISTEN = setting("BRIDGE_LISTEN", "0.0.0.0:8090")
STATE_PATH = Path(setting("STATE_PATH", "/data/state.json"))
ALARMS_PATH = Path(setting("ALARMS_PATH", str(STATE_PATH.with_name("alarms.json"))))
LOG_LEVEL = setting("LOG_LEVEL", "INFO").upper()
RECENT_SECONDS = 15 * 60  # Statusseite: so lange bleibt stehen, was eben noch lief
ELAPSED_TOLERANCE = 30.0  # Zeitticks erst ab so vielen Sekunden Abweichung pushen
# Apple stellt Pushes verzögert zu, und jeder unnötige kostet Zustellbudget
# (28.11.2026: drei bis vier Pushes für EINEN Start, weil der Server beim
# Anlaufen eines Titels eine Salve von Ständen schickt). Deshalb: erst senden,
# wenn die Salve vorbei ist, und reine Positionssprünge nicht dichter als alle
# zehn Sekunden.
SETTLE_SECONDS = float(setting("SETTLE_SECONDS", "1.5"))
POSITION_MIN_INTERVAL = float(setting("POSITION_MIN_INTERVAL", "10"))


# #1214: Anmeldungen ohne Gerätegeheimnis annehmen (App-Versionen, die keins
# schicken). Bewusst keine Add-on-Option; zum späteren Umschalten genügt die
# Konstante, für Tests liest sie die Umgebungsvariable.
REQUIRE_DEVICE_SECRET = os.environ.get("REQUIRE_DEVICE_SECRET", "").strip().lower() in ("1", "true", "yes", "on")
DEVICE_SECRET_PATTERN = re.compile(r"^[0-9a-fA-F]{64}$")
# Wie lange eine Prüfung des MA-Tokens der App gilt (nur im Speicher, je Hash);
# ein abgelehntes Token kürzer, damit nicht jede Anfrage MA erneut fragt.
TOKEN_CACHE_SECONDS = 5 * 60
TOKEN_REJECT_SECONDS = 30
TOKEN_CACHE_MAX = 64

MAUnreachable = alarms.MAUnreachable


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
    return t in ("group", "sync_group") or bool(alarms.member_ids(p))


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


def artwork_source(item: dict, media: dict, player: dict) -> tuple[str | None, str | None, str]:
    """Woher das Cover kommt: (proxy_id, path, provider). Dieselbe Reihenfolge
    wie `Snapshot.artworkKey` in der App (#242, #758), damit der Dateiname der
    Karte das Cover trifft, das die App abgelegt hat:
    1. Bild zum laufenden Titel aus den Strommetadaten (Radio),
    2. Bild des Eintrags, sonst seines Albums.
    Zuletzt das Bild, das Music Assistant am Player meldet: Ein Sender, der nur
    als Stream-Adresse läuft (`builtin://radio/https://…`), hat kein eigenes
    Bild — seine Karte blieb sonst ohne Cover, während derselbe Sender aus der
    Bibliothek auf einem anderen Player eins hatte (#1206)."""
    live = (item.get("streamdetails") or {}).get("stream_metadata") or {}
    live_image = live.get("image_url")
    if isinstance(live_image, str) and live_image.startswith(("http://", "https://")):
        return None, live_image, ""
    thumb = thumb_image(media) or thumb_image(media.get("album"))
    if thumb and (thumb.get("proxy_id") or thumb.get("path")):
        return thumb.get("proxy_id"), thumb.get("path"), thumb.get("provider") or ""
    return current_media_image(player)


def current_media_image(player: dict) -> tuple[str | None, str | None, str]:
    """Bild aus `current_media` wie in der App (`MAPlayerMedia.imageProxyId`):
    Eine `/imageproxy/<id>`-Adresse des Servers wird zur proxy_id — die rohe
    Adresse braucht eine Anmeldung. Sonst nur eine echte http(s)-Adresse."""
    current = (player.get("current_media") or {}).get("image_url")
    if not isinstance(current, str) or not current.startswith(("http://", "https://")):
        return None, None, ""
    route = urlsplit(current).path
    if "/imageproxy/" in route:
        proxy_id = route.rstrip("/").rsplit("/", 1)[-1]
        if proxy_id and proxy_id != "imageproxy":
            return proxy_id, current, ""
    return None, current, ""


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
    proxy_id, path, provider = artwork_source(item, media, player)
    if proxy_id:
        artwork_key = f"proxy:{proxy_id}"
    elif path:
        artwork_key = f"url:{provider}|{path}"
    else:
        artwork_key = f"uri:{media.get('uri')}" if media.get("uri") else None
    # Geräte: Mitglieder einer Gruppe, sonst der Player selbst.
    members = [players[c] for c in alarms.member_ids(player) if c in players and is_visible(players[c])]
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
    proxy_id, path, _ = current_media_image(player)
    duration = media.get("duration")
    elapsed = media.get("elapsed_time")
    members = [players[c] for c in alarms.member_ids(player) if c in players and is_visible(players[c])]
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
        "artworkKey": f"proxy:{proxy_id}" if proxy_id else (f"url:|{path}" if path
                                                             else (f"uri:{media.get('uri')}" if media.get("uri") else None)),
        "artworkFile": None,
        "artworkPath": path,
        "artworkProxyId": proxy_id,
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
        # Zustand aus MA geladen (`load_state_from_ma` fertig) und Rolle des
        # Brückennutzers laut `auth/me` (None = unbekannt, #361).
        self.loaded = False
        # Seit wann kein Zustand aus MA vorliegt; None = verbunden und geladen.
        self.offline_since: float | None = time.time()
        self.bridge_role: str | None = None
        self.ma_url = MA_URL
        # #1214: SHA-256 des Gerätegeheimnisses, das zuerst kam (TOFU). Nie das
        # Geheimnis selbst. "" = noch kein Gerät mit Geheimnis.
        self.owner = ""
        self.owner_lock = asyncio.Lock()
        # Geprüfte MA-Token der App: SHA-256 → (Zeitpunkt, Nutzer oder None =
        # abgelehnt). Nur im Speicher.
        self.token_cache: dict[str, tuple[float, dict | None]] = {}
        # session_id -> {"player_id": str}; Sitzungen, deren Update-Token beim Relay liegt.
        self.sessions: dict[str, dict] = {}
        # Push-to-Start-Token der App ("" = keines). Eine Brücke bedient ein Gerät
        # je Server-Kennung; meldet sich ein zweites, löst es das erste ab.
        self.start_token = ""
        self.last_sent: dict[str, dict] = {}
        self.paused_since: dict[str, float] = {}
        self.held: set[str] = set()      # wie `activity.Card.held`, je Sitzung
        self.home_language = ha_language.HomeLanguage(presence.SUPERVISOR_URL, os.environ.get("SUPERVISOR_TOKEN", ""))
        self.presence = presence.Presence(HA_PERSON, HA_URL, HA_TOKEN, self.schedule_publish, self.save_state)
        self.session_check = asyncio.Event()     # weckt `watch`
        # Zuletzt per Push gestartete Fernsitzung, deren Token noch aussteht.
        self.session_pushed: tuple[str, float] | None = None
        self.http: aiohttp.ClientSession | None = None
        self.publish_task: asyncio.Task | None = None
        self.ws = None
        self.waiting: dict[str, tuple[asyncio.Future, list]] = {}  # offene Befehle
        self.recent: dict[str, float] = {}  # Player → zuletzt spielend gesehen (Statusseite)
        self.fetching: set[str] = set()
        # #1204: Herz je URI. Der Server hält das Feld im Queue-Eintrag nach
        # einem Favoritenwechsel nicht nach, unter MA 2.11 gilt es zudem je
        # Nutzer. Gespeist von der App, von Favoriten-Ereignissen und vom
        # Nachschlagen beim Titelwechsel; geht in Karte und Statusseite vor.
        self.favorites: dict[str, bool] = {}
        self.favorite_lookups: set[str] = set()
        self.favorite_missed: dict[str, float] = {}     # URI → letzter vergeblicher Versuch
        self.favorite_from_app: dict[str, float] = {}   # URI → letzte Meldung der App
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
        self.alarms = alarms.Alarms(self, ALARMS_PATH)

    # -- Persistenz (Sitzung ↔ Player, damit ein Neustart der Brücke nichts vergisst)
    def load_state(self) -> None:
        try:
            data = json.loads(STATE_PATH.read_text())
            self.sessions = data.get("sessions", {})
            self.start_token = str(data.get("start_token") or "")
            self.stored_channel = data.get("channel") or {}
            self.activity.load(data.get("activity") or {})
            self.paused_since = {k: float(v) for k, v in (data.get("paused_since") or {}).items() if k in self.sessions}
            self.held = {k for k in data.get("held") or [] if k in self.paused_since}
            self.presence.load(data.get("not_home_since"))
            owner = data.get("owner")
            self.owner = owner if isinstance(owner, str) and len(owner) == 64 else ""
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
                                       "channel": self.stored_channel, "activity": self.activity.dump(),
                                       "paused_since": self.paused_since, "held": sorted(self.held),
                                       "not_home_since": self.presence.not_home_since, "owner": self.owner}))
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

    async def relay_session(self, event: str, attributes: dict) -> bool:
        """False, wenn der Relay nicht erreichbar war und es sich lohnt, es noch einmal zu versuchen."""
        body = {"channel_secret": self.channel_secret, "event": event, "attributes": without_nulls(attributes)}
        try:
            async with self.http.post(f"{RELAY_URL}/v1/session/{self.channel_id}", json=body) as r:
                text = await r.text()
                log.info("push %s titel=%r spielt=%s → %s %s", event, attributes.get("title"),
                         attributes.get("isPlaying"), r.status, text.strip()[:120])
                if r.status == 404 and (self.sessions or self.start_token):
                    self.channel_gone()
                return r.status < 500 and r.status != 429
        except Exception as e:
            log.warning("push %s fehlgeschlagen: %s", event, e)
            return False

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

    # -- Ende der Fernsitzung
    async def end_sessions(self, now: float) -> bool:
        """Beendet, was nicht mehr stehen soll (Regeln: lifetime.py). Nur aus
        `watch`, damit nie zwei Läufe dieselbe Sitzung beenden."""
        ended = False
        if lifetime.was_out(self.presence.away_since(now), now) and self.session_id not in self.sessions:
            # Nach der Heimkehr darf sie auch bei demselben Titel wiederkommen.
            self.last_sent.pop("start", None)
        for sid, info in list(self.sessions.items()):
            pid = info.get("player_id", "")
            reason = lifetime.end_reason(self.offline_since, self.presence.away_since(now), float(info.get("at") or 0),
                                         pid in self.activity.local_ids, now)
            if reason is None and self.offline_since is None and sid == self.session_id:
                reason = self.silence(sid, pid, now)
            if reason is None:
                continue
            log.info("Sitzung beenden: %s", reason)
            if not await self.relay_session("end", {"id": sid}):
                continue        # beim nächsten Takt noch einmal
            if self.sessions.get(sid) is not info:
                continue        # inzwischen neu angemeldet
            ended = True
            self.sessions.pop(sid)
            self.last_sent.pop(sid, None)
            # Sonst käme die Sitzung bei demselben Titel nicht wieder.
            self.last_sent.pop("start", None)
            self.paused_since.pop(sid, None)
            self.held.discard(sid)
            self.save_state()
        return ended

    def session_opened_at(self, before: dict, pid: str) -> float:
        """Neues Token derselben Sitzung oder Antwort auf den eigenen Start-Push:
        Der Beginn liegt früher als diese Meldung."""
        now, pushed, self.session_pushed = time.time(), self.session_pushed, None
        if before.get("player_id") == pid and before.get("at"):
            return float(before["at"])
        return lifetime.opened_at(pushed[1] if pushed and pushed[0] == pid else None, lifetime.SESSION_ANSWER, now)

    def silence(self, sid: str, pid: str, now: float) -> str | None:
        player, queue = self.players.get(pid), self.queues.get(pid)
        # Wie bei der Karte: Spielt der Player etwas ohne Titel (TV-Ton), steht
        # die Sitzung auf „angehalten“ und zählt als still.
        attrs = attributes_for(sid, player, queue, self.players) if player else None
        if attrs and attrs.get("isPlaying"):
            if self.paused_since.pop(sid, None) is not None:
                self.held.discard(sid)
                self.save_state()
            return None
        held = sid in self.held or not lifetime.is_stopped(player, queue)
        if sid not in self.paused_since or held != (sid in self.held):
            self.paused_since.setdefault(sid, now)
            if held:
                self.held.add(sid)
            self.save_state()
        if lifetime.silence_over(self.paused_since[sid], held, now):
            return "Pause" if held else "gestoppt"
        return None

    async def watch(self) -> None:
        """Fristen laufen auch ab, wenn Music Assistant schweigt oder weg ist."""
        while True:
            try:
                await asyncio.wait_for(self.session_check.wait(), activity.TICK)
            except asyncio.TimeoutError:
                pass
            self.session_check.clear()
            try:
                if await self.end_sessions(time.time()):
                    self.schedule_publish()     # vielleicht spielt ein anderer Player
            except Exception:
                log.exception("Sitzungsende")

    async def publish(self) -> None:
        if not self.server_id:
            return
        now = time.time()
        self.session_check.set()
        if self.offline_since is not None:
            return      # der Stand der Player ist veraltet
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
        if self.start_token and self.session_id not in self.sessions and self.presence.may_open(now):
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
                    if await self.relay_session("start", attrs):
                        self.session_pushed = (p["player_id"], now)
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
                    login = await self.command(ws, "auth", {"token": MA_TOKEN})
                    self.bridge_role = await self.own_role(ws, login)
                    self.ws = ws
                    await self.load_state_from_ma(ws)
                    delay = 1
                    async for raw in ws:
                        self.handle(json.loads(raw))
            except Exception as e:
                log.warning("MA-Verbindung: %s — neuer Versuch in %ss", e, delay)
            self.ws = None
            self.loaded = False
            self.offline_since = self.offline_since or time.time()
            for answer, _ in self.waiting.values():
                if not answer.done():
                    answer.set_exception(ConnectionError("Verbindung getrennt"))
            self.waiting.clear()
            await asyncio.sleep(delay)
            delay = min(30, delay * 2)

    async def own_role(self, ws, login) -> str | None:
        """Rolle des Brückennutzers (#361): Wecker spielen im Namen des Nutzers,
        der sie gestellt hat, und das darf MA nur Admins und Dienstkonten
        (`users.impersonate`). Kennt der Server `auth/me` nicht, gilt die
        Antwort der Anmeldung; ohne beides ist die Rolle unbekannt."""
        try:
            me = await self.command(ws, "auth/me")
        except Exception as e:
            log.info("auth/me: %s", e)
            me = (login or {}).get("user") if isinstance(login, dict) else None
        role = me.get("role") if isinstance(me, dict) else None
        log.info("Brückennutzer: Rolle %s", role or "unbekannt")
        return str(role) if role else None

    async def call(self, command: str, args: dict | None = None) -> dict | None:
        """Befehl bei laufender Verbindung. Die Antwort liefert `handle` — selbst
        lesen darf hier niemand, das tut schon die Empfangsschleife."""
        if self.ws is None:
            raise ConnectionError("nicht mit Music Assistant verbunden")
        mid, answer = str(uuid.uuid4()), asyncio.get_running_loop().create_future()
        self.waiting[mid] = (answer, [])
        try:
            await self.ws.send(json.dumps({"message_id": mid, "command": command, "args": args or {}}))
            return await asyncio.wait_for(answer, 10)
        finally:
            self.waiting.pop(mid, None)

    def resolve(self, msg: dict) -> None:
        answer, parts = self.waiting.get(msg.get("message_id"), (None, []))
        if answer is None or answer.done():
            return
        result = msg.get("result")
        if msg.get("error_code") is not None:
            answer.set_exception(RuntimeError(str(msg.get("details") or msg["error_code"])))
        elif msg.get("partial"):
            parts.extend(result or [])
        else:
            answer.set_result(parts + (result or []) if parts else result)

    async def command(self, ws, command: str, args: dict | None = None) -> dict:
        mid = str(uuid.uuid4())
        await ws.send(json.dumps({"message_id": mid, "command": command, "args": args or {}}))
        parts: list = []
        while True:
            msg = json.loads(await ws.recv())
            if msg.get("message_id") != mid:
                if "event" in msg:
                    self.handle(msg)
                elif "message_id" in msg:
                    self.resolve(msg)   # Antwort auf einen `call` aus der Zeit des Ladens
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
        self.loaded = True
        self.offline_since = None
        # #1204: Nach dem (Wieder-)Verbinden gilt der Stand des Servers neu.
        self.favorites.clear()
        self.favorite_missed.clear()
        for uri in self.current_uris():
            self.lookup_favorite(uri)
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
                q = await self.call("player_queues/get", {"queue_id": player_id})
                if q and q.get("queue_id"):
                    self.queues[q["queue_id"]] = q
                    log.info("Warteschlange nachgeladen: %s", q["queue_id"])
                    if uri := self.current_uri(q):
                        self.lookup_favorite(uri)
                    self.schedule_publish()
            except Exception as e:
                log.debug("queue %s: %s", player_id, e)
            finally:
                self.fetching.discard(player_id)
        asyncio.create_task(fetch())

    FAVORITES_KEPT = 512
    FAVORITE_RETRY = 300.0   # nach einem vergeblichen Nachschlagen Ruhe (Sekunden)

    def note_favorite(self, uri: str, favorite: bool) -> bool:
        """Merkt den Favoritenstand einer URI. Ändert er sich, werden Karten und
        Seite aktualisiert. Gibt zurück, ob er sich geändert hat."""
        if not uri:
            return False
        changed = self.favorites.get(uri) != favorite
        self.favorites.pop(uri, None)
        self.favorites[uri] = favorite
        while len(self.favorites) > self.FAVORITES_KEPT:
            self.favorites.pop(next(iter(self.favorites)))
        if changed:
            log.info("Favorit %s: %s", uri[:40], favorite)
            self.schedule_publish()
        return changed

    @staticmethod
    def current_uri(queue: dict | None) -> str | None:
        return (((queue or {}).get("current_item") or {}).get("media_item") or {}).get("uri")

    def current_uris(self) -> set[str]:
        return {u for q in self.queues.values() if (u := self.current_uri(q))}

    def lookup_favorite(self, uri: str) -> None:
        """Fragt den Server nach dem Favoritenstand (im Kontext des
        Brückennutzers). Läuft im Hintergrund; doppelte Anfragen entfallen,
        nach einem vergeblichen Versuch ist einige Minuten Ruhe. Eine Meldung
        der App, die während der Anfrage kommt, gewinnt."""
        if not uri or uri in self.favorite_lookups or not self.ws:
            return
        if time.monotonic() - self.favorite_missed.get(uri, -self.FAVORITE_RETRY) < self.FAVORITE_RETRY:
            return
        self.favorite_lookups.add(uri)
        started = time.monotonic()

        async def fetch():
            try:
                entry = await self.call("music/item_by_uri", {"uri": uri})
                if not isinstance(entry, dict) or "favorite" not in entry \
                        or not isinstance(entry["favorite"], (bool, type(None))):
                    raise LookupError("kein Favoritenstand")
                if self.favorite_from_app.get(uri, 0) < started:
                    self.note_favorite(uri, entry.get("favorite") is True)
                self.favorite_missed.pop(uri, None)
            except Exception as e:
                self.favorite_missed[uri] = time.monotonic()
                while len(self.favorite_missed) > self.FAVORITES_KEPT:
                    self.favorite_missed.pop(next(iter(self.favorite_missed)))
                log.debug("Favorit %s: %s", uri[:40], e)
            finally:
                self.favorite_lookups.discard(uri)
        asyncio.create_task(fetch())

    def favorite_event(self, uri: str, favorite: bool) -> None:
        """Ein Favoritenwechsel am Server (2.11 favorite_updated, 2.10
        media_item_updated). Das Ereignis nennt die URI der Bibliothek; läuft
        derselbe Titel unter einer Anbieter-URI, wird diese nachgeschlagen."""
        if not self.note_favorite(uri, favorite):
            return
        for current in self.current_uris():
            if current != uri and not current.startswith("library://"):
                self.favorite_missed.pop(current, None)
                self.lookup_favorite(current)

    def handle(self, msg: dict) -> None:
        if "message_id" in msg and "event" not in msg:
            self.resolve(msg)
            return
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
            before = self.current_uri(self.queues.get(data["queue_id"]))
            self.queues[data["queue_id"]] = data
            uri = self.current_uri(data)
            if uri and uri != before:
                self.lookup_favorite(uri)   # #1204: neuer Titel, Herz einmal nachschlagen
            log.info("queue_updated %s: %s", data["queue_id"][:10], ((data.get("current_item") or {}).get("name") or "-"))
            self.schedule_publish()
        elif ev == "favorite_updated" and isinstance(data, dict) and data.get("uri"):
            self.favorite_event(str(data["uri"]), data.get("favorite") is True)
        elif ev == "media_item_updated" and isinstance(data, dict) and data.get("uri") \
                and isinstance(data.get("favorite"), bool):
            # MA 2.10 meldet einen Favoritenwechsel so; unter 2.11 steht hier None.
            uri, current = str(data["uri"]), self.current_uris()
            if uri in self.favorites or uri in current or any(not u.startswith("library://") for u in current):
                self.favorite_event(uri, data["favorite"])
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
        if kind not in ("update", "start", "off", "favorite", *cards) or not token:
            return web.json_response({"error": "kind (update|start|off|favorite|activity_*) und token nötig"}, status=400)
        if kind == "favorite":
            return await self.report_favorite(token, body, request)
        if self.unchanged(kind, token, body):
            # Dieselbe Anmeldung wie zuletzt: antworten, ohne zu prüfen und
            # ohne den Besitzer zu setzen (#1214).
            return web.json_response({"ok": True, "unchanged": True})
        # Die Prüfung läuft außerhalb der Sperre: Sie kann MA fragen (bis zu
        # acht Sekunden), und ein fremdes Gerät soll damit nicht alle anderen
        # Anmeldungen aufhalten.
        if denied := await self.authorize(request, body):
            return denied
        async with self.session_lock:
            if self.unchanged(kind, token, body):
                # Inzwischen von einer gleichen Anmeldung erledigt.
                return web.json_response({"ok": True, "unchanged": True})
            if kind == "off":
                extra = body.get("tokens")
                mine = {str(t).lower() for t in (extra if isinstance(extra, list) else []) if t} | {token}
                return await self.switch_off(token, mine)
            if kind in cards:
                return await self.register_activity(kind, token, body)
            return await self.register_session(kind, token, body)

    def unchanged(self, kind: str, token: str, body: dict) -> bool:
        """Der Schnellweg „unchanged“ von `register_session`: gleiches Token, gleicher Player."""
        if kind == "update":
            bekannt = self.sessions.get(body.get("session_id") or "") or {}
            return bool(body.get("player_id")) and bekannt.get("player_id") == body.get("player_id") \
                and bekannt.get("token") == token
        return kind == "start" and self.start_token == token

    # -- Absicherung (#1214)
    @staticmethod
    def bearer(request: web.Request) -> str:
        """Das MA-Token aus `Authorization: Bearer …` ("" ohne)."""
        header = request.headers.get("Authorization", "")
        return header[7:].strip() if header[:7].lower() == "bearer " else ""

    async def ma_user(self, token: str) -> dict | None:
        """Prüft ein MA-Token der App beim eigenen Server (`auth/me`) und gibt
        dessen Nutzer zurück, None bei ungültigem Token. Ergebnis je Hash fünf
        Minuten im Speicher; das Token selbst wird weder gespeichert noch
        protokolliert. Wirft MAUnreachable, wenn der Server nicht antwortet."""
        if not token:
            return None
        key, now = hashlib.sha256(token.encode()).hexdigest(), time.monotonic()
        hit = self.token_cache.get(key)
        if hit and now - hit[0] < self.cache_seconds(hit[1]):
            return hit[1]
        try:
            async with self.http.post(f"{self.ma_url}/api", json={"message_id": "auth", "command": "auth/me", "args": {}},
                                      headers={"Authorization": f"Bearer {token}"},
                                      timeout=aiohttp.ClientTimeout(total=8)) as r:
                if r.status >= 500:
                    raise MAUnreachable(f"HTTP {r.status}")
                user = await r.json(content_type=None) if r.status == 200 else None
        except MAUnreachable:
            raise
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError) as e:
            raise MAUnreachable(type(e).__name__) from e
        except ValueError:
            user = None   # kein JSON
        if not isinstance(user, dict) or not user.get("user_id"):
            user = None
        self.token_cache = {k: v for k, v in self.token_cache.items() if now - v[0] < self.cache_seconds(v[1])}
        while len(self.token_cache) >= TOKEN_CACHE_MAX:
            self.token_cache.pop(next(iter(self.token_cache)))
        self.token_cache[key] = (now, user)
        return user

    @staticmethod
    def cache_seconds(user: dict | None) -> float:
        return TOKEN_CACHE_SECONDS if user is not None else TOKEN_REJECT_SECONDS

    async def authorize(self, request: web.Request, body: dict) -> web.Response | None:
        """#1214: Darf dieses Gerät die Brücke bedienen? None = ja, sonst die
        Antwort für die App. Ohne Gerätegeheimnis wie bis 0.4.2 (App-Versionen
        ohne Geheimnis). Das erste Geheimnis wird Besitzer; ein anderes braucht
        ein gültiges MA-Token und löst dann den Besitzer ab."""
        secret = body.get("device_secret")
        if secret is not None and (not isinstance(secret, str) or not DEVICE_SECRET_PATTERN.match(secret)):
            return web.json_response({"error": "device_secret: 64 hex characters"}, status=400)
        kind = body.get("kind")
        if secret is None:
            # Ohne Sperre: App-Versionen ohne Geheimnis warten auf nichts.
            if not REQUIRE_DEVICE_SECRET:
                return None
            return await self.check_token_fallback(request, None, kind)
        digest = hashlib.sha256(secret.lower().encode()).hexdigest()
        async with self.owner_lock:
            if not self.owner:
                self.owner = digest
                self.save_state()
                log.info("Gerätegeheimnis: erstes Gerät übernommen")
                return None
            if hmac.compare_digest(digest, self.owner):
                return None
        # MA fragen ohne Sperre; den Besitzer setzt `check_token_fallback` kurz unter ihr.
        return await self.check_token_fallback(request, digest, kind)

    async def check_token_fallback(self, request: web.Request, digest: str | None,
                                   kind: str | None = None) -> web.Response | None:
        """Fremdes oder fehlendes Geheimnis: nur mit gültigem MA-Token eines
        Nutzers, der Warteschlangen steuern darf (wie bei den Weckern; ein
        Party-Gast nicht). Mit Geheimnis wird dessen Gerät neuer Besitzer."""
        try:
            user = await self.ma_user(self.bearer(request))
            allowed = user is not None and await self.alarms.may_control(user)
        except MAUnreachable as e:
            if kind == "off":
                # Abgemeldet werden ohnehin nur Token, die die Brücke kennt.
                # Sonst pusht sie weiter an ein Gerät, das die Fernsitzung
                # ausgeschaltet hat.
                log.info("Gerätegeheimnis: MA nicht erreichbar (%s) — Abmelden trotzdem angenommen", e)
                return None
            log.info("Gerätegeheimnis: MA-Token nicht prüfbar, MA nicht erreichbar (%s)", e)
            return web.json_response({"error": "ma_unreachable"}, status=503)
        if not allowed:
            log.info("Anmeldung abgelehnt: kein passendes Gerätegeheimnis und keine gültige MA-Anmeldung mit Steuerrecht")
            return web.json_response({"error": "device not authorized", "need": "auth"}, status=403)
        if digest:
            async with self.owner_lock:
                self.owner = digest
                self.save_state()
            log.info("Gerätegeheimnis: neues Gerät übernimmt (MA-Anmeldung geprüft)")
        return None

    async def report_favorite(self, token: str, body: dict, request: web.Request) -> web.Response:
        """#1204: Die App hat den Favoriten gesetzt (Herz der Karte). Nur von
        einem Gerät, dessen Token die Brücke kennt."""
        known = {t.lower() for t in (self.start_token, self.activity.start_token, *self.activity.cards.keys(),
                                     *(str(s.get("token") or "") for s in self.sessions.values())) if t}
        extra = body.get("tokens")
        offered = {str(t).lower() for t in (extra if isinstance(extra, list) else []) if t} | {token}
        if not offered & known:
            return web.json_response({"error": "Token unbekannt"}, status=403)
        if denied := await self.authorize(request, body):
            return denied
        uri, favorite = body.get("uri"), body.get("favorite")
        if not isinstance(uri, str) or not uri or not isinstance(favorite, bool):
            return web.json_response({"error": "uri und favorite nötig"}, status=400)
        self.favorite_from_app[uri] = time.monotonic()
        while len(self.favorite_from_app) > self.FAVORITES_KEPT:
            self.favorite_from_app.pop(next(iter(self.favorite_from_app)))
        self.note_favorite(uri, favorite)
        return web.json_response({"ok": True})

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
            # Dieselbe Anmeldung nach jedem Wecken (die Erweiterung startet je
            # Push neu) beantwortet schon `unchanged`: Kein erneuter Push, sonst
            # weckt er die Erweiterung, die sich neu meldet, worauf wieder ein
            # Push folgt — jede Minute (28.09.).
            try:
                status = await self.register_token("nowplaying", token)
            except Exception as e:
                return web.json_response({"error": f"Relay nicht erreichbar: {e}"}, status=502)
            if status != 204:
                return web.json_response({"error": f"Relay {status}"}, status=502)
            # `sessions` neu lesen: ein voller Kanal wurde eben ersetzt.
            vorher = self.sessions.get(sid) or {}
            abgeloest = vorher.get("token")
            if vorher.get("player_id") != pid:
                self.paused_since.pop(sid, None)    # anderer Player, neue Frist
                self.held.discard(sid)
            self.sessions[sid] = {"player_id": pid, "token": token, "at": self.session_opened_at(vorher, pid)}
            if abgeloest and abgeloest != token:
                await self.relay_unregister("nowplaying", abgeloest)
            # Kein erzwungener Push mehr nach der Anmeldung: Die App startet die
            # Sitzung mit dem aktuellen Stand; gepusht wird, wenn er sich danach
            # sichtbar ändert (28.11.2026: jede Anmeldung kostete einen Push).
            log.info("Sitzung %s folgt Player %s", sid, pid)
        else:
            # Die App meldet ihr Push-to-Start-Token bei jedem Start erneut;
            # dasselbe Token beantwortet schon `unchanged`.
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
        # Ohne Anmeldung, der Endpunkt ist im Heimnetz offen. Deshalb seit 0.5.0
        # nur noch, was die App zum Finden braucht (#1214): keine Sitzungen,
        # Player oder Karten. Docker und der Watchdog brauchen nur den Status 200.
        return web.json_response({"ok": True, "version": BRIDGE_VERSION, "server": self.server_id,
                                  "connected": self.ws is not None, "features": ["device_secret", "alarms"],
                                  "alarms": self.alarms.readiness()})

    # -- Seite (Home-Assistant-Seitenleiste per Ingress, Docker unter /)
    async def now_playing(self) -> list[dict]:
        """Alles, was gerade läuft, dazu eine Viertelstunde lang, was eben noch
        lief: Wer hier auf Pause drückt, will dort auch fortsetzen. Die
        Reihenfolge bleibt stehen; zuerst kommt, was Fernsitzung und Karte zeigen."""
        ids = [i.get("player_id") for i in self.sessions.values()] + [c.player_id for c in self.activity.cards.values()]
        shown = [self.players[i] for i in dict.fromkeys(ids) if i in self.players]
        # Mitglieder einer Gruppe haben den Leader als Quelle und stehen dort.
        def own(p: dict) -> bool:
            return is_visible(p) and p.get("active_source") in (None, "", p["player_id"])
        now = time.time()
        playing = [p for p in shown if p.get("state") == "playing"]
        playing += [p for p in self.players.values() if p not in playing and p.get("state") == "playing" and own(p)]
        for player in playing:
            self.recent[player["player_id"]] = now
        self.recent = {i: at for i, at in self.recent.items()
                       if now - at < RECENT_SECONDS and i in self.players}
        playing = [p for i in self.recent if (p := self.players[i]) in playing or own(p)]

        async def entry(player: dict) -> dict | None:
            state, attrs = self.activity.state_for(player, time.time())
            if not state:
                return None
            # Gruppe samt Mitgliedern nennen, ohne den Namen zu wiederholen.
            names = [player.get("name") or player["player_id"]]
            names += [n for c in alarms.member_ids(player) if (n := (self.players.get(c) or {}).get("name"))]
            try:
                thumb = await asyncio.wait_for(self.activity.thumb(attrs), 3)
            except Exception:
                thumb = None  # die Seite wartet nicht auf ein Cover
            return {"title": state["title"], "artist": state["artist"], "playing": state["isPlaying"],
                    "player_id": player["player_id"], "radio": state["isRadio"], "spoken": state["isSpokenWord"],
                    "favorite": state["isFavorite"] if state.get("trackUri") else None,
                    "speakers": list(dict.fromkeys(names)), "thumb": thumb}

        return [e for e in await asyncio.gather(*map(entry, playing or shown[:1])) if e]

    async def control(self, player_id: str, action: str) -> None:
        """Eine Taste der Seite. Ausgeführt wird nur, was hier steht, und nur an
        sichtbaren Playern; Titel und Position kennt die Brücke selbst."""
        player, queue = self.players.get(player_id), self.queues.get(player_id) or {}
        if not player or not is_visible(player):
            raise LookupError("Player unbekannt")
        target = {"player_id": player_id}
        item = queue.get("current_item") or {}
        media = item.get("media_item") or {}
        if action in ("play", "pause", "next", "previous"):
            await self.call(f"players/cmd/{action}", target)
        elif action in ("back", "forward"):
            position = float(queue.get("elapsed_time") or 0)
            if player.get("state") == "playing":
                position += (time.time() - float(queue.get("elapsed_time_last_updated") or time.time())) \
                    * float(queue.get("playback_speed") or 1)
            position += -15 if action == "back" else 30
            if item.get("duration"):
                position = min(position, item["duration"] - 1)
            await self.call("players/cmd/seek", target | {"position": int(max(0, position))})
        elif action == "favorite" and media.get("uri"):
            await self.call("music/favorites/add_item", {"item": media["uri"]})
            self.note_favorite(media["uri"], True)
        elif action == "unfavorite" and media.get("uri"):
            # Der Server entfernt nur über die Kennung in der Bibliothek.
            entry = media if media.get("provider") == "library" else await self.call("music/item_by_uri", {"uri": media["uri"]})
            if entry and entry.get("provider") == "library":
                await self.call("music/favorites/remove_item",
                                {"media_type": media["media_type"], "library_item_id": entry["item_id"]})
            self.note_favorite(media["uri"], False)
        else:
            raise LookupError("Taste unbekannt")
        if "favorite" in action:
            self.schedule_publish()

    async def handle_control(self, request: web.Request) -> web.Response:
        if request.remote != INGRESS:
            return web.json_response({"error": "nur über Home Assistant"}, status=403)
        try:
            body = await request.json()
            await self.control(str(body.get("player_id") or ""), str(body.get("action") or ""))
        except LookupError as e:
            return web.json_response({"error": str(e)}, status=404)
        except Exception as e:
            log.info("Taste: %s", e or type(e).__name__)
            return web.json_response({"error": "Music Assistant hat den Befehl nicht ausgeführt"}, status=502)
        return web.json_response({"ok": True})

    def player_label(self, alarm: dict) -> str | None:
        """Der Name, den MA heute für den Player des Weckers meldet."""
        try:
            pid = self.alarms.resolve_player(str(alarm.get("player_id") or ""))
            return (self.players.get(pid) or {}).get("name") if pid else None
        except Exception:
            return None

    async def panel_status(self, request: web.Request) -> dict:
        controls, now = request.remote == INGRESS, time.time()
        return {"controls": controls, "version": BRIDGE_VERSION, "connected": self.ws is not None,
                  "server_version": self.server_version, "players": len(self.players),
                  "sessions": len(self.sessions), "start": bool(self.start_token),
                  "alarms": self.alarms.summary(now),
                  # Wer zu Hause ist, geht das offene Heimnetz nichts an.
                  "presence": self.presence.status(now) if controls else None,
                  # Weckzeiten nur über Home Assistant, nie am offenen Port (#361).
                  "alarm_list": [self.alarms.shown(a, now) | {"player_shown": self.player_label(a)}
                                 for a in self.alarms.alarms] if controls else None,
                  "now": await self.now_playing() if self.ws is not None else []}

    async def panel_language(self, request: web.Request) -> str:
        """Sprache der Statusseite: `?lang=` (Sprache des HA-Profils, #1238), sonst
        die Einstellung von Home Assistant, außerhalb davon der Browser."""
        wanted = request.query.get("lang")
        home = await self.home_language.get() if request.remote == INGRESS and not wanted else None
        return panel.language(request.headers.get("Accept-Language"), wanted, home)

    async def handle_live(self, request: web.Request) -> web.Response:
        blocks = panel.live(await self.panel_language(request), await self.panel_status(request))
        return web.json_response(blocks, headers={"Cache-Control": "no-store"})

    async def handle_panel(self, request: web.Request) -> web.Response:
        body = panel.render(await self.panel_language(request), await self.panel_status(request))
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
    app.router.add_get("/live", bridge.handle_live)
    app.router.add_post("/control", bridge.handle_control)
    bridge.alarms.add_routes(app)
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
    clock = asyncio.create_task(bridge.alarms.run())     # Wecker (#361)
    bridge.presence.http = bridge.home_language.http = bridge.http
    others = [asyncio.create_task(bridge.watch()), asyncio.create_task(bridge.presence.run())]
    try:
        await bridge.ma_loop()
    finally:
        cards.cancel()
        clock.cancel()
        for task in others:
            task.cancel()


if __name__ == "__main__":
    asyncio.run(main())
