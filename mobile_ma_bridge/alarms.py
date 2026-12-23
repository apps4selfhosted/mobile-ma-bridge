"""Wecker der Brücke (#361): gespeichert hier, ausgelöst von hier.

Die App stellt Wecker über `/v1/alarms` (Port 8090) und weist sich dabei mit
ihrem MA-Token aus. Die Brücke prüft es beim eigenen Server (`auth/me`), legt
die Wecker in `/data/alarms.json` ab und löst sie selbst aus: Player
einschalten, Startlautstärke setzen, `player_queues/play_media` im Namen des
Nutzers (`user`), danach die Lautstärke langsam anheben. Spielen im Namen
eines anderen Nutzers darf MA nur Admins und Dienstkonten — deshalb muss das
Token der Brücke zu einem davon gehören (`alarms_ready`).

Doppelt geweckt wird nie: Der Termin, der bearbeitet wird, steht in
`last_occurrence`, und der Merker wird gespeichert, BEVOR die Brücke auslöst.
Ein Absturz mitten im Auslösen kostet höchstens diesen einen Wecker.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
import time
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from aiohttp import web

log = logging.getLogger("bridge.alarms")

TICK = 5.0                      # Takt gegen die Wanduhr
CATCH_UP = 10 * 60              # so lange wird ein Termin nachgeholt
MAX_PER_USER = 50
MAX_LABEL = 100
MAX_TEXT = 200                  # player_id, player_name, source.name
MAX_URI = 2048
MAX_RAMP = 1800
SOURCE_KINDS = ("playlist", "radio", "album", "favorite_tracks")
FAVORITE_TRACKS_URI = "builtin://playlist/all_favorite_tracks"
MIN_SERVER = (2, 10)
IMPERSONATING_ROLES = ("admin", "service")
QUEUE_CONTROL_ROLES = ("admin", "user", "service")
# Auslösen: Wartezeiten (Sekunden). Als Modulwerte, damit Tests sie kürzen können.
POWER_WAIT = 5.0
VOLUME_WAIT = 3.0
PLAY_WAIT = 20.0
PLAY_ATTEMPTS = 3
POLL = 0.25
RAMP_STEP = 10.0
RAMP_TOLERANCE = 2
DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def member_ids(p: dict) -> list:
    """Mitglieder einer Gruppe bzw. die am Sync-Leader hängenden Player. MA
    2.11 schickt den Alias `group_childs` nicht mehr, nur noch `group_members`
    (wertgleich) — dieselbe Regel wie `MAPlayer.groupChilds` in der App."""
    return list(p.get("group_childs") or p.get("group_members") or [])


class Invalid(Exception):
    """Formfehler in einem Wecker (HTTP 400)."""


class MAUnreachable(Exception):
    """Music Assistant hat auf die Prüfung eines Tokens nicht geantwortet."""


class AlarmFailed(Exception):
    """Auslösen gescheitert; der Text geht als `detail` in `last_result`."""


# ---------------------------------------------------------------- Zeit

def local_time(day: date, hour: int, minute: int, tz: ZoneInfo) -> float:
    """Unix-Zeit von hh:mm am Tag `day` in der Zeitzone. Fällt die Uhrzeit in
    die Lücke der Sommerzeitumstellung, gilt die nächste gültige Minute; gibt
    es sie im Herbst zweimal, das erste Vorkommen (fold=0)."""
    wanted = datetime(day.year, day.month, day.day, hour, minute, tzinfo=tz, fold=0)
    if _exists(wanted, tz):
        return wanted.timestamp()
    probe = wanted.replace(tzinfo=None)
    for _ in range(24 * 60):
        probe += timedelta(minutes=1)
        candidate = probe.replace(tzinfo=tz, fold=0)
        if _exists(candidate, tz):
            return candidate.timestamp()
    return wanted.timestamp()   # nicht erreichbar: keine Zone hat eine Lücke von einem Tag


def _exists(moment: datetime, tz: ZoneInfo) -> bool:
    back = moment.astimezone(timezone.utc).astimezone(tz)
    return back.replace(tzinfo=None) == moment.replace(tzinfo=None)


def occurrence_key(day: date, hour: int, minute: int) -> str:
    """Der Termin als lokaler Text, z. B. 2026-12-19T07:30 (Merker gegen Doppelt)."""
    return f"{day.isoformat()}T{hour:02d}:{minute:02d}"


def zone(alarm: dict) -> ZoneInfo:
    return ZoneInfo(alarm["timezone"])


def latest_occurrence(alarm: dict, now: float) -> tuple[str, float] | None:
    """Jüngster Termin ≤ jetzt: (Text, Unix-Zeit), None ohne."""
    tz = zone(alarm)
    hour, minute = alarm["hour"], alarm["minute"]
    if not alarm.get("weekdays"):
        if not alarm.get("once_date"):
            return None
        day = date.fromisoformat(alarm["once_date"])
        at = local_time(day, hour, minute, tz)
        return (occurrence_key(day, hour, minute), at) if at <= now else None
    today = datetime.fromtimestamp(now, tz).date()
    for back in range(0, 9):
        day = today - timedelta(days=back)
        if day.isoweekday() in alarm["weekdays"]:
            at = local_time(day, hour, minute, tz)
            if at <= now:
                return occurrence_key(day, hour, minute), at
    return None


def next_occurrence(alarm: dict, now: float) -> float | None:
    """Nächster Termin > jetzt (Unix-Zeit), None ohne."""
    tz = zone(alarm)
    hour, minute = alarm["hour"], alarm["minute"]
    if not alarm.get("weekdays"):
        if not alarm.get("once_date"):
            return None
        at = local_time(date.fromisoformat(alarm["once_date"]), hour, minute, tz)
        return at if at > now else None
    today = datetime.fromtimestamp(now, tz).date()
    for ahead in range(0, 9):
        day = today + timedelta(days=ahead)
        if day.isoweekday() in alarm["weekdays"]:
            at = local_time(day, hour, minute, tz)
            if at > now:
                return at
    return None


def next_once_date(hour: int, minute: int, tz: ZoneInfo, now: float) -> str:
    """Datum des nächsten Vorkommens von hh:mm nach jetzt (einmaliger Wecker)."""
    today = datetime.fromtimestamp(now, tz).date()
    for ahead in range(0, 3):
        day = today + timedelta(days=ahead)
        if local_time(day, hour, minute, tz) > now:
            return day.isoformat()
    return (today + timedelta(days=1)).isoformat()


def server_too_old(version: str | None) -> bool:
    """Vor MA 2.10? Dieselbe Regel wie in der App (Verzeichnis der
    Serverunterschiede): Ohne Angabe gilt der Server als neu genug. Eine
    gemeldete, aber unlesbare Version zählt als alt, ebenso 0.x. Je Teil
    zählen die führenden Ziffern („2.10.0rc2“ → 2.10), Fehlendes zählt 0."""
    if not version or not version.strip():
        return False
    parts = version.strip().split(".")

    def number(index: int) -> int:
        digits = re.match(r"\d*", parts[index]).group() if index < len(parts) else ""
        return int(digits) if digits else 0
    return (number(0), number(1)) < MIN_SERVER


# ---------------------------------------------------------------- Prüfen

def _int(body: dict, key: str, low: int, high: int, default: int | None = None) -> int:
    value = body.get(key, default)
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise Invalid(f"{key}: integer {low}–{high}")
    return value


def validate(body: dict, now: float) -> dict:
    """Die Felder, die die App setzt, geprüft und bereinigt. Felder, die nur
    die Brücke setzt, kommen nicht mit."""
    if not isinstance(body, dict):
        raise Invalid("body: object")
    label = body.get("label", "")
    if label is None:
        label = ""
    if not isinstance(label, str) or len(label) > MAX_LABEL:
        raise Invalid(f"label: text up to {MAX_LABEL} characters")
    enabled = body.get("enabled", True)
    if not isinstance(enabled, bool):
        raise Invalid("enabled: true or false")
    hour, minute = _int(body, "hour", 0, 23), _int(body, "minute", 0, 59)
    weekdays = body.get("weekdays") or []
    if not isinstance(weekdays, list) or any(isinstance(d, bool) or not isinstance(d, int) or not 1 <= d <= 7
                                             for d in weekdays) or len(set(weekdays)) != len(weekdays):
        raise Invalid("weekdays: distinct integers 1–7")
    name = body.get("timezone")
    try:
        if not isinstance(name, str) or not name:
            raise ValueError
        tz = ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError, OSError):
        raise Invalid("timezone: unknown IANA time zone") from None
    once = body.get("once_date")
    if weekdays:
        once = None
    elif once is not None:
        try:
            if not isinstance(once, str) or not DATE_PATTERN.match(once):
                raise ValueError
            date.fromisoformat(once)
        except ValueError:
            raise Invalid("once_date: YYYY-MM-DD") from None
    player_id = body.get("player_id")
    if not isinstance(player_id, str) or not player_id:
        raise Invalid("player_id: required")
    if len(player_id) > MAX_TEXT:
        raise Invalid(f"player_id: up to {MAX_TEXT} characters")
    player_name = body.get("player_name") or ""
    if not isinstance(player_name, str) or len(player_name) > MAX_TEXT:
        raise Invalid(f"player_name: text up to {MAX_TEXT} characters")
    source = body.get("source")
    if not isinstance(source, dict) or source.get("kind") not in SOURCE_KINDS:
        raise Invalid("source.kind: " + "|".join(SOURCE_KINDS))
    uri, source_name = source.get("uri"), source.get("name") or ""
    if source["kind"] == "favorite_tracks":
        uri = FAVORITE_TRACKS_URI
    elif not isinstance(uri, str) or not uri.strip():
        raise Invalid("source.uri: required")
    elif len(uri) > MAX_URI:
        raise Invalid(f"source.uri: up to {MAX_URI} characters")
    if not isinstance(source_name, str) or len(source_name) > MAX_TEXT:
        raise Invalid(f"source.name: text up to {MAX_TEXT} characters")
    volume = body.get("volume")
    if volume is not None:
        if not isinstance(volume, dict):
            raise Invalid("volume: object or null")
        volume = {"start": _int(volume, "start", 0, 100), "target": _int(volume, "target", 0, 100),
                  "ramp_seconds": _int(volume, "ramp_seconds", 0, MAX_RAMP, 0)}
    if not weekdays and enabled:
        # Einmalig ohne Datum, oder ein Datum, das schon vorbei ist (wieder
        # eingeschaltet): nächstes Vorkommen von hh:mm.
        if once is None or local_time(date.fromisoformat(once), hour, minute, tz) <= now:
            once = next_once_date(hour, minute, tz, now)
    return {"label": label, "enabled": enabled, "hour": hour, "minute": minute, "weekdays": weekdays,
            "once_date": once, "timezone": name, "player_id": player_id, "player_name": player_name,
            "source": {"kind": source["kind"], "uri": uri.strip(), "name": source_name}, "volume": volume}


def may_control_queues(role: str | None, custom_scopes: list[str] | None) -> bool:
    """Darf der Nutzer Warteschlangen steuern? Eingebaute Rollen fest, eigene
    Rollen über `auth/scopes` des Servers."""
    if role in QUEUE_CONTROL_ROLES:
        return True
    if role == "guest" or not role:
        return False
    return bool(custom_scopes) and ("queues.control" in custom_scopes or "*" in custom_scopes)


# ---------------------------------------------------------------- Wecker

class Alarms:
    def __init__(self, bridge, path: Path) -> None:
        self.bridge = bridge
        self.path = Path(path)
        self.alarms: list[dict] = []
        self.started_at = time.time()
        self.firing: dict[str, asyncio.Task] = {}
        self.ramps: dict[str, asyncio.Task] = {}
        self.lock = asyncio.Lock()
        # Datei da, aber gerade nicht lesbar (Rechte, Ein-/Ausgabefehler): Sie
        # bleibt liegen und wird nicht überschrieben, bis das Laden gelingt.
        self.unreadable = False
        self.load()

    # -- Speicher
    def load(self) -> bool:
        """Wecker aus der Datei. False, solange sie da, aber nicht lesbar ist."""
        try:
            raw = self.path.read_bytes()
        except FileNotFoundError:
            self.unreadable = False
            return True
        except OSError as e:
            if not self.unreadable:
                log.warning("Wecker gerade nicht lesbar (%s) — Datei bleibt liegen, neuer Versuch im Takt",
                            type(e).__name__)
            self.unreadable = True
            return False
        try:
            data = json.loads(raw.decode("utf-8"))
        except ValueError as e:   # auch JSONDecodeError und UnicodeDecodeError
            broken = self.path.with_name(self.path.name + ".broken")
            log.warning("Wecker kaputt (%s) — beiseitegelegt als %s", type(e).__name__, broken.name)
            try:
                os.replace(self.path, broken)
            except OSError:
                pass
            self.unreadable = False
            return True
        items = data.get("alarms") if isinstance(data, dict) else None
        self.alarms = [a for a in items or [] if isinstance(a, dict) and a.get("id") and a.get("user_id")]
        if self.unreadable:
            log.info("Wecker wieder lesbar")
        self.unreadable = False
        log.info("Wecker geladen: %d", len(self.alarms))
        return True

    def save(self) -> bool:
        if self.unreadable:
            log.warning("Wecker nicht gespeichert: Datei noch nicht gelesen")
            return False
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(json.dumps({"version": 1, "alarms": self.alarms}, ensure_ascii=False))
                f.flush()
                os.fsync(f.fileno())
            os.chmod(tmp, 0o600)
            os.replace(tmp, self.path)
            # Auch das Verzeichnis, sonst kann die Umbenennung einen Stromausfall
            # nicht überleben.
            try:
                folder = os.open(self.path.parent, os.O_RDONLY)
                try:
                    os.fsync(folder)
                finally:
                    os.close(folder)
            except OSError:
                pass
            return True
        except Exception as e:
            log.warning("Wecker nicht gespeichert: %s", e)
            return False

    def find(self, alarm_id: str, user_id: str | None = None) -> dict | None:
        wanted = alarm_id.lower()
        return next((a for a in self.alarms if str(a["id"]).lower() == wanted
                     and (user_id is None or a.get("user_id") == user_id)), None)

    # -- Bereitschaft
    def readiness(self) -> dict:
        b = self.bridge
        if b.ws is None or not getattr(b, "loaded", False):
            return {"ready": False, "reason": "not_connected"}
        if server_too_old(b.server_version):
            return {"ready": False, "reason": "server_too_old"}
        if getattr(b, "bridge_role", None) not in IMPERSONATING_ROLES:
            return {"ready": False, "reason": "no_impersonation"}
        return {"ready": True}

    def summary(self, now: float) -> dict | None:
        """Für die Statusseite: Zahl der aktiven Wecker und der nächste Termin.
        None, solange es keinen Wecker gibt."""
        if not self.alarms:
            return None
        active = [a for a in self.alarms if a.get("enabled")]
        upcoming = sorted((at, a["timezone"]) for a in active if (at := self.next_fire(a, now)))
        return {"active": len(active), "next": upcoming[0][0] if upcoming else None,
                "timezone": upcoming[0][1] if upcoming else None}

    @staticmethod
    def next_fire(alarm: dict, now: float) -> float | None:
        if not alarm.get("enabled"):
            return None
        try:
            return next_occurrence(alarm, now)
        except Exception:
            return None

    def shown(self, alarm: dict, now: float) -> dict:
        return alarm | {"next_fire": self.next_fire(alarm, now)}

    # -- HTTP
    def add_routes(self, app: web.Application) -> None:
        app.router.add_get("/v1/alarms", self.handle_list)
        app.router.add_post("/v1/alarms", self.handle_create)
        app.router.add_put("/v1/alarms/{id}", self.handle_update)
        app.router.add_delete("/v1/alarms/{id}", self.handle_delete)

    async def user_for(self, request: web.Request) -> tuple[dict | None, web.Response | None]:
        """Der MA-Nutzer der App, sonst die Fehlerantwort."""
        try:
            user = await self.bridge.ma_user(self.bridge.bearer(request))
            if user is None:
                return None, web.json_response({"error": "unauthorized"}, status=401)
            if not await self.may_control(user):
                return None, web.json_response({"error": "forbidden"}, status=403)
        except MAUnreachable as e:
            log.info("Wecker: MA nicht erreichbar (%s)", e)
            return None, web.json_response({"error": "ma_unreachable"}, status=503)
        if self.unreadable and not self.load():
            return None, web.json_response({"error": "storage_unavailable"}, status=503)
        return user, None

    async def may_control(self, user: dict) -> bool:
        """Darf der Nutzer Warteschlangen steuern? Wirft MAUnreachable, wenn
        eine eigene Rolle nachgesehen werden müsste, die Verbindung aber fehlt."""
        role = user.get("role")
        role = str(role) if role else None
        scopes = None
        if role and role not in QUEUE_CONTROL_ROLES and role != "guest":
            try:
                found = await self.bridge.call("auth/scopes")
                scopes = (found or {}).get(role) if isinstance(found, dict) else None
            except (ConnectionError, asyncio.TimeoutError) as e:
                raise MAUnreachable(type(e).__name__) from e
            except Exception as e:
                log.info("auth/scopes: %s", e)
        return may_control_queues(role, scopes)

    async def body_of(self, request: web.Request) -> dict | None:
        try:
            body = await request.json()
        except Exception:
            return None
        return body if isinstance(body, dict) else None

    def player_allowed(self, user: dict, player_id: str) -> bool:
        """Wie der Server (`player_access_filter`, MA 2.11/2.12): Vollzugriff
        (Scope `*`) hebt den Player-Filter auf. Den hat nur die eingebaute Rolle
        admin, eigene Rollen dürfen `*` nicht tragen. Für einen Admin ist sein
        player_filter nur eine Anzeigevorliebe, kein Verbot."""
        if user.get("role") == "admin":
            return True
        allowed = user.get("player_filter") or []
        if not allowed:
            return True
        return player_id in allowed or self.resolve_player(player_id) in allowed

    async def handle_list(self, request: web.Request) -> web.Response:
        user, denied = await self.user_for(request)
        if denied:
            return denied
        now = time.time()
        mine = [self.shown(a, now) for a in self.alarms if a.get("user_id") == user["user_id"]]
        return web.json_response({"alarms": mine, "alarms_ready": self.readiness(), "now": now})

    async def handle_create(self, request: web.Request) -> web.Response:
        return await self.store(request, None)

    async def handle_update(self, request: web.Request) -> web.Response:
        return await self.store(request, request.match_info["id"])

    async def store(self, request: web.Request, alarm_id: str | None) -> web.Response:
        user, denied = await self.user_for(request)
        if denied:
            return denied
        body = await self.body_of(request)
        if body is None:
            return web.json_response({"error": "invalid", "detail": "body: JSON object"}, status=400)
        now = time.time()
        try:
            fields = validate(body, now)
        except Invalid as e:
            return web.json_response({"error": "invalid", "detail": str(e)}, status=400)
        if not self.player_allowed(user, fields["player_id"]):
            return web.json_response({"error": "player_forbidden"}, status=403)
        async with self.lock:
            uid = user["user_id"]
            if alarm_id is None:
                new_id = body.get("id")
                if new_id is not None and (not isinstance(new_id, str) or not new_id.strip() or len(new_id) > 64):
                    return web.json_response({"error": "invalid", "detail": "id: text up to 64 characters"},
                                             status=400)
                new_id = (new_id or str(uuid.uuid4())).strip()
                if self.find(new_id):
                    return web.json_response({"error": "exists"}, status=409)
                if sum(1 for a in self.alarms if a.get("user_id") == uid) >= MAX_PER_USER:
                    return web.json_response({"error": "invalid", "detail": f"at most {MAX_PER_USER} alarms"},
                                             status=400)
                old = None
            else:
                old = self.find(alarm_id, uid)
                if old is None:
                    return web.json_response({"error": "not_found"}, status=404)
            ready = self.readiness()
            if fields["enabled"] and not ready["ready"]:
                return web.json_response({"error": ready["reason"]}, status=409)
            alarm = {"id": old["id"] if old else new_id} | fields | {
                "user_id": uid, "user_name": user.get("display_name") or user.get("username") or "",
                "created_at": old.get("created_at", now) if old else now, "updated_at": now,
                "last_occurrence": old.get("last_occurrence") if old else None,
                "last_result": old.get("last_result") if old else None}
            alarm["next_fire"] = self.next_fire(alarm, now)
            if old:
                self.alarms[self.alarms.index(old)] = alarm
            else:
                self.alarms.append(alarm)
            self.save()
        log.info("Wecker %s %s: %02d:%02d %s", label_of(alarm), "geändert" if old else "angelegt",
                 alarm["hour"], alarm["minute"], "an" if alarm["enabled"] else "aus")
        return web.json_response(alarm, status=200 if old else 201)

    async def handle_delete(self, request: web.Request) -> web.Response:
        user, denied = await self.user_for(request)
        if denied:
            return denied
        async with self.lock:
            alarm = self.find(request.match_info["id"], user["user_id"])
            if alarm is None:
                return web.json_response({"error": "not_found"}, status=404)
            self.alarms.remove(alarm)
            self.save()
        log.info("Wecker %s gelöscht", label_of(alarm))
        return web.json_response({"ok": True})

    # -- Takt
    async def run(self) -> None:
        while True:
            try:
                await self.tick(time.time())
            except Exception:
                log.exception("Wecker-Takt")
            await asyncio.sleep(TICK)

    async def tick(self, now: float) -> None:
        if self.unreadable and not self.load():
            return   # ohne die Datei ist unbekannt, welche Wecker es gibt
        ready = self.readiness()
        async with self.lock:
            for alarm in list(self.alarms):
                if alarm.get("enabled"):
                    self.check(alarm, now, ready)

    def check(self, alarm: dict, now: float, ready: dict) -> None:
        try:
            found = latest_occurrence(alarm, now)
        except Exception as e:
            log.warning("Wecker %s: Termin nicht berechenbar (%s)", label_of(alarm), e)
            return
        if not found:
            return
        key, at = found
        if alarm.get("last_occurrence") == key or at <= float(alarm.get("updated_at") or 0):
            return
        if now - at > CATCH_UP:
            if self.started_at <= at + CATCH_UP:
                # Die Brücke lief im Nachholfenster, war aber nicht bereit
                # (sonst hätte sie ausgelöst) — kein „verpasst“.
                self.finish(alarm, key, "failed", ready.get("reason") or "not_connected")
            else:
                self.finish(alarm, key, "missed", "bridge was not running")
            return
        if not ready["ready"]:
            if ready["reason"] in ("no_impersonation", "server_too_old"):
                self.finish(alarm, key, "failed", ready["reason"])
            return   # not_connected: im Fenster weiter warten
        # Merker VOR dem Auslösen setzen und speichern: nie doppelt.
        alarm["last_occurrence"] = key
        if not alarm.get("weekdays"):
            alarm["enabled"] = False
        saved = self.save()
        if not saved:
            # Wecken geht vor. Im laufenden Prozess schützt der Merker im
            # Speicher; nur ein Neustart im Nachholfenster weckt ein zweites Mal.
            log.warning("Wecker %s: Merker nicht gespeichert, nach einem Neustart ist ein zweites Wecken möglich",
                        label_of(alarm))
        log.info("Wecker %s löst aus (%s)", label_of(alarm), key)
        snapshot = json.loads(json.dumps(alarm))
        self.firing[alarm["id"]] = asyncio.create_task(self.fire(snapshot, key, saved))

    def finish(self, alarm: dict, key: str, status: str, detail: str) -> None:
        """Termin ohne Auslösen abschließen (verpasst, nicht bereit)."""
        alarm["last_occurrence"] = key
        alarm["last_result"] = {"at": time.time(), "occurrence": key, "status": status, "detail": detail}
        if not alarm.get("weekdays"):
            alarm["enabled"] = False
        self.save()
        log.info("Wecker %s → %s (%s)", label_of(alarm), status, detail)

    def record(self, alarm_id: str, key: str, status: str, detail: str) -> None:
        stored = self.find(alarm_id)
        if stored is None:
            return   # inzwischen gelöscht
        stored["last_result"] = {"at": time.time(), "occurrence": key, "status": status, "detail": detail}
        self.save()

    # -- Auslösen
    async def fire(self, alarm: dict, key: str, saved: bool = True) -> None:
        note = "" if saved else "; marker not saved"
        try:
            detail = await self.perform(alarm)
            status = "ok"
        except AlarmFailed as e:
            status, detail = "failed", str(e)
        except asyncio.CancelledError:
            self.record(alarm["id"], key, "failed", "cancelled" + note)
            raise
        except Exception as e:
            log.exception("Wecker %s", label_of(alarm))
            status, detail = "failed", f"error: {type(e).__name__}"
        finally:
            self.firing.pop(alarm["id"], None)
        detail += note
        self.record(alarm["id"], key, status, detail)
        log.info("Wecker %s → %s (%s)", label_of(alarm), status, detail)

    def resolve_player(self, player_id: str) -> str | None:
        """Live-ID vor früherer ID (`legacy_ids`, MA 2.11); mehrdeutig → None.
        Dieselbe Regel wie `MAPlayerIdResolver` in der App."""
        players = self.bridge.players
        if player_id in players:
            return player_id
        owners = [pid for pid, p in players.items() if player_id in (p.get("legacy_ids") or [])]
        return owners[0] if len(owners) == 1 else None

    async def perform(self, alarm: dict) -> str:
        pid = self.resolve_player(alarm["player_id"])
        if pid is None:
            raise AlarmFailed("player not found")
        await self.check_owner(alarm)
        player = self.bridge.players[pid]
        was_off = player.get("powered") is False
        if was_off:
            # Hinter einer schaltbaren Steckdose wartet MA beim Einschalten länger,
            # als `call` wartet. Scheitern ist kein Grund aufzugeben: `play_media`
            # schaltet unter MA 2.11 selbst ein.
            try:
                await self.command("players/cmd/power", {"player_id": pid, "powered": True})
            except Exception as e:
                log.info("Wecker %s: Einschalten nicht bestätigt (%s), spiele trotzdem", label_of(alarm),
                         str(e)[:120] or type(e).__name__)
            await self.wait_for(lambda: self.bridge.players.get(pid, {}).get("powered") is not False, POWER_WAIT)
        volume = alarm.get("volume")
        can_set = self.can_set_volume(pid)
        before = self.reported_volume(pid) if volume and can_set else None
        if volume and can_set:
            await self.set_volume(pid, volume["start"], verify=True)
        try:
            await self.start_playback(pid, alarm)
        except AlarmFailed:
            # Nichts spielt: den Player so hinterlassen, wie er war (am .154,
            # 19.12.2026: nach einem gescheiterten Wecker blieb die Küche auf der
            # Startlautstärke 10 stehen statt auf 70).
            await self.restore(pid, before, was_off, label_of(alarm))
            raise
        if volume and can_set and was_off:
            # War er aus, kann das Einschalten (auch durch `play_media`) die
            # Startlautstärke überschrieben haben: nachsehen, sonst neu setzen.
            reported = self.reported_volume(pid)
            if reported is None or abs(reported - volume["start"]) > RAMP_TOLERANCE:
                await self.set_volume(pid, volume["start"], verify=True)
        if volume and can_set and volume["ramp_seconds"] > 0 and volume["target"] != volume["start"]:
            if old := self.ramps.pop(pid, None):
                old.cancel()
            self.ramps[pid] = asyncio.create_task(
                self.ramp(pid, volume["start"], volume["target"], volume["ramp_seconds"], label_of(alarm)))
        return "playing" if pid == alarm["player_id"] else f"playing on {pid}"

    async def restore(self, pid: str, volume: int | None, was_off: bool, label: str) -> None:
        """Nach einem gescheiterten Wecker: vorherige Lautstärke zurück, und war
        der Player aus, wieder ausschalten. Fehler hier ändern das Ergebnis nicht."""
        try:
            if volume is not None and self.bridge.players.get(pid, {}).get("state") != "playing":
                await self.set_volume(pid, volume)
            if was_off and self.bridge.players.get(pid, {}).get("state") != "playing":
                await self.command("players/cmd/power", {"player_id": pid, "powered": False})
        except Exception as e:
            log.info("Wecker %s: Zustand nicht wiederhergestellt (%s)", label, str(e)[:120] or type(e).__name__)

    async def check_owner(self, alarm: dict) -> None:
        """Darf der Nutzer, der den Wecker gestellt hat, das noch? Geprüft beim
        Speichern — seitdem kann er gelöscht, deaktiviert, herabgestuft oder auf
        andere Player beschränkt worden sein. Einschalten und Lautstärke laufen
        mit dem Token der Brücke, also ohne Prüfung durch MA. Kann die Brücke
        Nutzer nicht nachsehen (Recht `users.read` fehlt), prüft MA wenigstens
        `play_media` im Namen des Nutzers."""
        try:
            user = await self.command("auth/user", {"user_id": alarm["user_id"]})
        except Exception as e:
            log.info("Wecker %s: Nutzer nicht nachsehbar (%s), MA prüft beim Abspielen", label_of(alarm),
                     str(e)[:120] or type(e).__name__)
            return
        if not isinstance(user, dict) or not user.get("user_id") or user.get("enabled") is False:
            raise AlarmFailed("user not found or disabled")
        try:
            allowed = await self.may_control(user)
        except MAUnreachable:
            return
        if not allowed:
            raise AlarmFailed("user not allowed")
        if not self.player_allowed(user, alarm["player_id"]):
            raise AlarmFailed("player not allowed")

    async def command(self, command: str, args: dict) -> object:
        return await self.bridge.call(command, args)

    def can_set_volume(self, pid: str) -> bool:
        features = self.bridge.players.get(pid, {}).get("supported_features") or []
        return not features or "volume_set" in features

    def group(self, pid: str) -> bool:
        """Gruppen-Player und Sync-Leader regeln die ganze Gruppe
        (`players/cmd/group_volume`, MA 2.10 und 2.11) — wie die App."""
        p = self.bridge.players.get(pid, {})
        return (p.get("type") or "").lower() in ("group", "sync_group") or bool(member_ids(p))

    def reported_volume(self, pid: str) -> int | None:
        p = self.bridge.players.get(pid, {})
        raw = p.get("group_volume") if self.group(pid) else None
        if raw is None:
            raw = p.get("volume_level")
        return None if raw is None else int(round(float(raw)))

    async def set_volume(self, pid: str, level: int, verify: bool = False) -> None:
        cmd = "players/cmd/group_volume" if self.group(pid) else "players/cmd/volume_set"
        for attempt in range(2 if verify else 1):
            before = self.reported_volume(pid)
            try:
                await self.command(cmd, {"player_id": pid, "volume_level": level})
            except Exception as e:
                log.info("Wecker: Lautstärke %s nicht gesetzt (%s)", level, e)
            # Bestätigt ist sie, wenn der Player sie meldet — oder wenn sich die
            # Meldung bewegt hat: Mit einem Lautstärkebereich in MA kommt sie
            # gerundet zurück, nie genau.
            if not verify or await self.wait_for(
                    lambda: (r := self.reported_volume(pid)) == level or (before != level and r != before),
                    VOLUME_WAIT):
                return
        log.info("Wecker: Lautstärke %s nicht bestätigt, spiele trotzdem", level)

    def queue_item(self, queue_id: str | None) -> object:
        return ((self.bridge.queues.get(queue_id or "") or {}).get("current_item") or {}).get("queue_item_id")

    def play_queues(self, pid: str) -> list[str]:
        """Die Warteschlangen, auf denen ein `play_media` für den Player landen
        kann: seine eigene, und spielt er in einer Gruppe mit, die des Leaders
        bzw. Gruppen-Players (MA leitet dorthin um, `_get_play_media_target`)."""
        p = self.bridge.players.get(pid, {})
        found = [pid] + [q for q in (p.get("synced_to"), p.get("active_group")) if isinstance(q, str) and q]
        return list(dict.fromkeys(found))

    async def start_playback(self, pid: str, alarm: dict) -> None:
        """`play_media` mit bis zu drei Versuchen. Ein Zeitlimit nach zehn Sekunden
        bricht den Befehl am Server nicht ab — deshalb vor jedem weiteren
        Versuch nachsehen, ob er inzwischen spielt."""
        source = alarm["source"]
        args = {"queue_id": pid, "media": source["uri"], "option": "replace",
                "shuffle": source["kind"] == "favorite_tracks", "user": alarm["user_id"]}
        was_playing = self.bridge.players.get(pid, {}).get("state") == "playing"
        before = {q: self.queue_item(q) for q in self.play_queues(pid)}
        accepted = False   # ein `play_media` kam ohne Fehler zurück

        def started() -> bool:
            if self.bridge.players.get(pid, {}).get("state") != "playing":
                return False
            if not was_playing:
                return True
            # Spielte er schon vorher, zählt nur ein neuer Eintrag in einer der
            # Warteschlangen. War keine bekannt, wenigstens ein angenommener Befehl.
            now = {q: self.queue_item(q) for q in self.play_queues(pid)}
            if any(item is not None and item != before.get(q) for q, item in now.items()):
                return True
            return accepted and all(item is None for item in before.values())

        last_error = ""
        for attempt in range(1, PLAY_ATTEMPTS + 1):
            if attempt > 1 and started():
                return
            try:
                await self.command("player_queues/play_media", dict(args))
                accepted = True
            except asyncio.TimeoutError:
                last_error = "timeout"
            except Exception as e:
                last_error = str(e)[:120] or type(e).__name__
                log.info("Wecker: play_media Versuch %d: %s", attempt, last_error)
            if await self.wait_for(started, PLAY_WAIT):
                return
        raise AlarmFailed(f"did not start playing ({last_error})" if last_error else "did not start playing")

    async def ramp(self, pid: str, start: int, target: int, seconds: int, label: str) -> None:
        """Lautstärke anheben; Abbruch, sobald jemand selbst regelt oder der
        Player nicht mehr spielt. „Selbst geregelt“ heißt: Die Meldung liegt
        nicht mehr zwischen dem, was der Player nach dem letzten eigenen Schritt
        gemeldet hat, und dem zuletzt gesetzten Wert. Mit einem
        Lautstärkebereich in MA kommt der Wert gerundet zurück (bis zu einige
        Punkte weniger) — das ist kein Eingriff."""
        span = target - start
        steps = max(1, min(int(seconds // RAMP_STEP) or 1, abs(span)))
        interval = seconds / steps
        loop = asyncio.get_running_loop()
        began = loop.time()
        last = start
        reference = self.reported_volume(pid)
        try:
            for i in range(1, steps + 1):
                await asyncio.sleep(max(0.0, began + interval * i - loop.time()))
                p = self.bridge.players.get(pid, {})
                reported = self.reported_volume(pid)
                if p.get("state") != "playing":
                    log.info("Wecker %s: Anheben beendet, Player spielt nicht mehr", label)
                    return
                if reported is not None and not on_path(reported, reference, last):
                    log.info("Wecker %s: Anheben beendet, Lautstärke wurde von Hand geändert", label)
                    return
                last = round(start + span * i / steps)
                await self.set_volume(pid, last)
                # Auf die Meldung zu diesem Schritt warten und sie als Bezug nehmen —
                # nur wenn sie dazu passt; sonst hat in der Zwischenzeit jemand
                # gedreht, und der nächste Schritt bemerkt es.
                await self.wait_for(lambda: (r := self.reported_volume(pid)) == last or r != reported, VOLUME_WAIT)
                seen = self.reported_volume(pid)
                reference = seen if seen is not None and on_path(seen, reported, last) else reported
        except asyncio.CancelledError:
            raise
        except Exception as e:
            log.info("Wecker %s: Anheben abgebrochen (%s)", label, e)
        finally:
            if self.ramps.get(pid) is asyncio.current_task():
                self.ramps.pop(pid, None)

    @staticmethod
    async def wait_for(condition, seconds: float) -> bool:
        deadline = time.monotonic() + seconds
        while True:
            if condition():
                return True
            if time.monotonic() >= deadline:
                return False
            await asyncio.sleep(POLL)

def on_path(reported: int, reference: int | None, level: int) -> bool:
    """Liegt die gemeldete Lautstärke auf dem Weg des Anhebens: zwischen dem
    Bezug (letzte passende Meldung) und dem zuletzt gesetzten Wert, mit
    `RAMP_TOLERANCE` Spielraum?"""
    low, high = (level, level) if reference is None else (min(reference, level), max(reference, level))
    return low - RAMP_TOLERANCE <= reported <= high + RAMP_TOLERANCE


def label_of(alarm: dict) -> str:
    return repr(alarm.get("label")) if alarm.get("label") else str(alarm.get("id", ""))[:8]
