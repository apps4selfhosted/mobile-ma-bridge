"""Seite der Brücke: Werbung für Mobile MA und Stand der Brücke (ab 0.2.0).

Home Assistant zeigt sie als Eintrag „Mobile MA“ in der Seitenleiste (Ingress),
Docker unter http://<host>:8090/. Alle Verweise sind relativ, weil Home
Assistant die Seite unter /api/hassio_ingress/<token>/ ausliefert. Die Seite
zeigt keine Geheimnisse (kein Token, kein Kanal-Secret) – sie ist wie /healthz
im Heimnetz offen.

Sprache: Deutsch, wenn der Browser Deutsch zuerst nennt, sonst Englisch.
„Inoffiziell“ steht immer zuerst (Beanstandung 02.10.2026).
"""
from __future__ import annotations

import html
import logging
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

WWW = Path(__file__).with_name("www")
log = logging.getLogger("bridge.panel")

# Store-Link mit Kampagnen-Kennung für App Store Connect (ASC Analytics).
APP_STORE = "https://apps.apple.com/app/mobile-ma/id6761258120?pt=128697224&ct={ct}&mt=8"
GUIDE = "https://www.mobile-ma.app/{lang}/remote-session/"
SITE = "https://www.mobile-ma.app/{lang}/"

ASSETS = {
    "appicon.png": "image/png",
    "appstore-badge-en.svg": "image/svg+xml",
    "appstore-badge-de.svg": "image/svg+xml",
    "appstore-qr.svg": "image/svg+xml",
}

TEXT = {
    "en": {
        "title": "Mobile MA",
        "unofficial": "Unofficial. Mobile MA is an independent app and is not affiliated with Music Assistant or the Open Home Foundation.",
        "headline": "Your music. Your server. Everywhere.",
        "pitch": "Mobile MA is an independent app for Music Assistant on iPhone, iPad, Mac and Apple TV. "
                 "Control every player and multiroom group, browse your library and stream straight to your iPhone – "
                 "at home or on the go. It talks directly to your own server, no account needed.",
        "chips": ["iPhone", "iPad", "Mac", "Apple TV", "Apple Watch", "CarPlay", "Siri & Widgets"],
        "price": "Free on the App Store. Unlimited is a one-time purchase, no subscription.",
        "badge_alt": "Download on the App Store",
        "scan": "Scan with your iPhone",
        "more": "More about the app",
        "now": "Now playing",
        "paused": "Paused",
        "nothing": "Nothing is playing right now.",
        "on": "on",
        "failed": "Music Assistant did not carry out the command.",
        "buttons": {"favorite": "Add to favorites", "unfavorite": "Remove from favorites", "previous": "Previous track",
                    "back": "Skip back 15 seconds", "play": "Play", "pause": "Pause", "next": "Next track",
                    "forward": "Skip forward 30 seconds"},
        "status": "Bridge status",
        "version": "Bridge version",
        "ma": "Music Assistant",
        "ma_ok": "connected",
        "ma_bad": "not connected – check the address and token in the configuration and the log",
        "players": "Players",
        "sessions": "Lock-screen sessions",
        "start": "App registered",
        "alarms": "Alarms",
        "alarms_active": "{n} active",
        "months": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
        "weekday_names": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
        "once": "Once",
        "daily": "Daily",
        "weekdays": "Weekdays",
        "weekends": "Weekends",
        "alarm_off": "Off",
        "alarm_next": "Next time: {when}",
        "alarm_by": "Set by {name}",
        "alarm_last": "Last alarm: {when}",
        "alarm_volume": "Volume {target} %",
        "source_named": "{kind} “{name}”",
        "alarm_ramp": "Volume {start} → {target} % over {minutes} min",
        "kinds": {"playlist": "Playlist", "radio": "Radio", "album": "Album",
                  "favorite_tracks": "Favorite tracks, shuffled"},
        "results": {"ok": "The music started.", "skipped": "Skipped.", "missed": "Missed – the bridge was not running.",
                    "cancelled": "Cancelled.",
                    "player not found": "Failed: the player was not found.",
                    "user not found or disabled": "Failed: the Music Assistant user no longer exists or is disabled.",
                    "user not allowed": "Failed: the Music Assistant user may no longer control players.",
                    "player not allowed": "Failed: the Music Assistant user may no longer use this player.",
                    "server_too_old": "Failed: Music Assistant is older than 2.10.",
                    "no_impersonation": "Failed: the bridge needs a token of an admin or service account.",
                    "not_connected": "Failed: the bridge was not connected to Music Assistant.",
                    "did not start playing": "Failed: the player did not start playing.",
                    "other": "Failed: {detail}"},
        "yes": "yes",
        "no": "not yet",
        "setup": "Pair the app: in Mobile MA open Settings › Remote Session, switch it on and tap Search for Bridge.",
        "needs": "Remote Session needs iOS 27 and Mobile MA Unlimited.",
        "guide": "Step-by-step guide",
        "refresh": "“Now playing” and the status update by themselves.",
    },
    "de": {
        "title": "Mobile MA",
        "unofficial": "Inoffiziell. Mobile MA ist eine unabhängige App und gehört nicht zu Music Assistant oder der Open Home Foundation.",
        "headline": "Deine Musik. Dein Server. Überall.",
        "pitch": "Mobile MA ist eine unabhängige App für Music Assistant auf iPhone, iPad, Mac und Apple TV. "
                 "Steuere jeden Player und jede Multiroom-Gruppe, stöbere in deiner Bibliothek und höre direkt auf "
                 "dem iPhone – zu Hause und unterwegs. Sie spricht direkt mit deinem eigenen Server, ganz ohne Konto.",
        "chips": ["iPhone", "iPad", "Mac", "Apple TV", "Apple Watch", "CarPlay", "Siri & Widgets"],
        "price": "Kostenlos im App Store. Unlimited ist ein einmaliger Kauf, kein Abo.",
        "badge_alt": "Laden im App Store",
        "scan": "Mit dem iPhone scannen",
        "more": "Mehr über die App",
        "now": "Läuft gerade",
        "paused": "Pausiert",
        "nothing": "Gerade läuft nichts.",
        "on": "auf",
        "failed": "Music Assistant hat den Befehl nicht ausgeführt.",
        "buttons": {"favorite": "Zu Favoriten hinzufügen", "unfavorite": "Aus Favoriten entfernen", "previous": "Vorheriger Titel",
                    "back": "15 Sekunden zurück", "play": "Wiedergabe", "pause": "Pause", "next": "Nächster Titel",
                    "forward": "30 Sekunden vor"},
        "status": "Stand der Brücke",
        "version": "Version der Brücke",
        "ma": "Music Assistant",
        "ma_ok": "verbunden",
        "ma_bad": "nicht verbunden – Adresse und Token in der Konfiguration und das Protokoll prüfen",
        "players": "Player",
        "sessions": "Sitzungen auf dem Sperrbildschirm",
        "start": "App angemeldet",
        "alarms": "Wecker",
        "alarms_active": "{n} aktiv",
        "months": None,
        "weekday_names": ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"],
        "once": "Einmalig",
        "daily": "Täglich",
        "weekdays": "Wochentags",
        "weekends": "Wochenende",
        "alarm_off": "Aus",
        "alarm_next": "Nächstes Mal: {when}",
        "alarm_by": "Gestellt von {name}",
        "alarm_last": "Letzter Wecker: {when}",
        "alarm_volume": "Lautstärke {target} %",
        "source_named": "{kind} „{name}“",
        "alarm_ramp": "Lautstärke {start} → {target} % in {minutes} Min.",
        "kinds": {"playlist": "Playlist", "radio": "Radio", "album": "Album",
                  "favorite_tracks": "Lieblingslieder gemischt"},
        "results": {"ok": "Die Musik hat begonnen.", "skipped": "Übersprungen.",
                    "missed": "Verpasst – die Brücke lief nicht.", "cancelled": "Abgebrochen.",
                    "player not found": "Fehlgeschlagen: Der Player wurde nicht gefunden.",
                    "user not found or disabled": "Fehlgeschlagen: Der Music-Assistant-Benutzer existiert nicht mehr oder ist deaktiviert.",
                    "user not allowed": "Fehlgeschlagen: Der Music-Assistant-Benutzer darf keine Player mehr steuern.",
                    "player not allowed": "Fehlgeschlagen: Der Music-Assistant-Benutzer darf diesen Player nicht mehr verwenden.",
                    "server_too_old": "Fehlgeschlagen: Music Assistant ist älter als 2.10.",
                    "no_impersonation": "Fehlgeschlagen: Die Brücke braucht ein Token eines Admins oder Dienstkontos.",
                    "not_connected": "Fehlgeschlagen: Die Brücke war nicht mit Music Assistant verbunden.",
                    "did not start playing": "Fehlgeschlagen: Der Player hat nicht angefangen zu spielen.",
                    "other": "Fehlgeschlagen: {detail}"},
        "yes": "ja",
        "no": "noch nicht",
        "setup": "App koppeln: in Mobile MA Einstellungen › Fernsitzung öffnen, einschalten und „Brücke suchen“ tippen.",
        "needs": "Die Fernsitzung braucht iOS 27 und Mobile MA Unlimited.",
        "guide": "Anleitung Schritt für Schritt",
        "refresh": "„Läuft gerade“ und der Status aktualisieren sich von selbst.",
    },
}

CSS = """
:root { color-scheme: dark; --bg:#0b111a; --card:#121b27; --line:#223042; --text:#e8eef5; --muted:#9fb0c2;
        --teal:#1fd1b2; --bad:#ff7a6b; }
* { box-sizing: border-box; }
body { margin:0; background:var(--bg); color:var(--text);
       font: 15px/1.5 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }
main { max-width: 920px; margin: 0 auto; padding: 24px 20px 40px; }
.unofficial { color:var(--muted); font-size:13px; margin:0 0 16px; }
.hero { display:grid; grid-template-columns: 1fr auto; gap:28px; align-items:center;
        background: radial-gradient(120% 140% at 0% 0%, #12403c 0%, #121b27 55%, #24183a 100%);
        border:1px solid var(--line); border-radius:20px; padding:28px; }
.brand { display:flex; gap:16px; align-items:center; margin-bottom:14px; }
.brand img { width:64px; height:64px; border-radius:15px; }
.brand h1 { margin:0; font-size:28px; letter-spacing:-0.3px; }
.brand p { margin:2px 0 0; color:var(--teal); font-weight:600; }
.pitch { margin:0 0 14px; font-size:16px; }
.chips { display:flex; flex-wrap:wrap; gap:8px; margin:0 0 18px; padding:0; list-style:none; }
.chips li { border:1px solid var(--line); background:rgba(255,255,255,.04); border-radius:999px; padding:3px 12px; font-size:13px; }
.cta { display:flex; flex-wrap:wrap; gap:14px; align-items:center; }
.cta img { height:48px; width:auto; display:block; }
.cta a.more { color:var(--teal); }
.price { color:var(--muted); font-size:13px; margin:12px 0 0; }
.qr { text-align:center; }
.qr a { display:block; background:#fff; padding:10px; border-radius:14px; }
.qr img { width:150px; height:150px; display:block; image-rendering:pixelated; }
.qr span { display:block; color:var(--muted); font-size:13px; margin-top:8px; }
.status { margin-top:20px; background:var(--card); border:1px solid var(--line); border-radius:16px; padding:20px 24px; }
.status h2 { margin:0 0 10px; font-size:17px; }
dl { display:grid; grid-template-columns: max-content 1fr; gap:6px 18px; margin:0 0 14px; }
dt { color:var(--muted); }
dd { margin:0; }
.ok { color:var(--teal); }
.bad { color:var(--bad); }
.hint { margin:6px 0 0; color:var(--muted); font-size:14px; }
.hint a { color:var(--teal); }
.now { display:flex; gap:16px; align-items:center; margin:0 0 12px; }
.now:last-child { margin-bottom:0; }
.now img, .now .nocover { width:64px; height:64px; border-radius:10px; object-fit:cover; flex:none; background:var(--line); }
.now .nocover { display:grid; place-items:center; font-size:26px; color:var(--muted); }
.now div { min-width:0; }
.now p { margin:0; overflow-wrap:anywhere; }
.now .song { font-weight:600; font-size:16px; }
.now .on { color:var(--teal); font-size:13px; }
.now .artist { color:var(--muted); }
.now .text { flex:1 1 180px; }
.now .keys { display:flex; gap:4px; flex:none; }
.keys button { width:44px; height:44px; padding:0; border:0; border-radius:50%; background:none; color:var(--text); cursor:pointer;
               display:grid; place-items:center; font:600 13px/1 inherit; }
.keys button:hover { background:rgba(255,255,255,.08); }
.keys button:focus-visible { outline:2px solid var(--teal); }
.keys button:disabled { opacity:.4; }
.keys svg { width:22px; height:22px; fill:currentColor; }
.keys .unfavorite { color:var(--teal); }
#failed { color:var(--bad); font-size:14px; margin:10px 0 0; }
footer { color:var(--muted); font-size:12px; margin-top:14px; }
.alarms { list-style:none; margin:0; padding:0; }
.alarms li { display:flex; gap:18px; align-items:flex-start; padding:12px 0; border-top:1px solid var(--line); }
.alarms li:first-child { border-top:0; padding-top:0; }
.alarms li:last-child { padding-bottom:0; }
.alarms .clock { flex:none; width:92px; }
.alarms .clock strong { display:block; font-size:24px; font-weight:600; letter-spacing:-0.3px; line-height:1.15;
                        font-variant-numeric: tabular-nums; }
.alarms .clock span { color:var(--muted); font-size:13px; }
.alarms .what { min-width:0; flex:1; }
.alarms p { margin:0; overflow-wrap:anywhere; }
.alarms .title { font-weight:600; }
.alarms .meta { color:var(--muted); font-size:14px; }
.alarms .next { color:var(--teal); font-size:14px; }
.alarms .last { font-size:13px; color:var(--muted); }
.alarms .last.bad { color:var(--bad); }
.alarms .off { opacity:.55; }
.alarms .badge { display:inline-block; border:1px solid var(--line); border-radius:999px; padding:0 8px; font-size:12px;
                 color:var(--muted); margin-left:6px; vertical-align:2px; }
@media (max-width: 640px) { .now { flex-wrap:wrap; } .now .keys { width:100%; justify-content:center; } .hero { grid-template-columns: 1fr; } .qr { display:none; } }
"""


def language(accept_language: str | None) -> str:
    """'de', wenn der Browser Deutsch an erster Stelle nennt, sonst 'en'."""
    first = (accept_language or "").split(",")[0].strip().lower()
    return "de" if first.startswith("de") else "en"


def asset(name: str) -> tuple[bytes, str] | None:
    """Inhalt und Typ einer festen Datei der Seite; andere Namen gibt es nicht."""
    if name not in ASSETS:
        return None
    try:
        return (WWW / name).read_bytes(), ASSETS[name]
    except OSError:
        return None


_HEART = "M12 21C5 15.5 2 12.3 2 8.3 2 5.3 4.3 3 7.2 3c1.9 0 3.7 1 4.8 2.6C13.1 4 14.9 3 16.8 3 19.7 3 22 5.3 22 8.3c0 4-3 7.2-10 12.7z"
ICONS = {
    "favorite": f'<path d="{_HEART}" fill="none" stroke="currentColor" stroke-width="2"/>',
    "unfavorite": f'<path d="{_HEART}"/>',
    "previous": '<path d="M12 5v14L2 12zM22 5v14l-10-7z"/>',
    "next": '<path d="M2 5v14l10-7zM12 5v14l10-7z"/>',
    "play": '<path d="M6 3.5v17L21 12z"/>',
    "pause": '<path d="M5 4h5v16H5zM14 4h5v16h-5z"/>',
}


def keys(t: dict, item: dict) -> str:
    """Dieselben Tasten wie auf der Karte der App."""
    e = html.escape
    wanted = []
    if item.get("favorite") is not None:
        wanted.append("unfavorite" if item["favorite"] else "favorite")
    middle = "pause" if item.get("playing") else "play"
    if item.get("radio"):
        wanted.append(middle)
    elif item.get("spoken"):
        wanted += ["back", middle, "forward"]
    else:
        wanted += ["previous", middle, "next"]
    out = []
    for action in wanted:
        face = f'<svg viewBox="0 0 24 24" aria-hidden="true">{ICONS[action]}</svg>' if action in ICONS else \
            {"back": "−15", "forward": "+30"}[action]
        label = e(t["buttons"][action])
        out.append(f'<button type="button" class="{action}" data-do="{action}" data-player="{e(item["player_id"])}" '
                   f'title="{label}" aria-label="{label}">{face}</button>')
    return f'<div class="keys">{"".join(out)}</div>'


def now_playing(t: dict, entries: list[dict], controls: bool = False) -> str:
    """Block „Läuft gerade“. Titel und Namen kommen vom Server und werden maskiert."""
    e = html.escape
    rows = []
    for item in entries:
        thumb = item.get("thumb")
        cover = f'<img src="data:image/jpeg;base64,{e(thumb)}" alt="">' if thumb else '<span class="nocover" aria-hidden="true">♪</span>'
        artist = f'<p class="artist">{e(item["artist"])}</p>' if item.get("artist") else ""
        where = f'{t["on"]} {", ".join(item["speakers"])}'
        if not item.get("playing"):
            where = f'{t["paused"]} {where}'
        rows.append(f'<div class="now">{cover}<div class="text"><p class="song">{e(item["title"])}</p>{artist}'
                    f'<p class="on">{e(where)}</p></div>{keys(t, item) if controls else ""}</div>')
    return "".join(rows) or f'<p class="hint">{e(t["nothing"])}</p>'


def facts(t: dict, status: dict) -> str:
    """Block „Status“."""
    e = html.escape
    if status.get("connected"):
        sv = status.get("server_version")
        ma = f'<span class="ok">{e(t["ma_ok"])}</span>' + (f" ({e(str(sv))})" if sv else "")
    else:
        ma = f'<span class="bad">{e(t["ma_bad"])}</span>'
    start = t["yes"] if status.get("start") else t["no"]
    hint = "" if status.get("start") else f'<p class="hint">{e(t["setup"])}</p>'
    return f"""<dl>
      <dt>{e(t["version"])}</dt><dd>{e(str(status.get("version", "")))}</dd>
      <dt>{e(t["ma"])}</dt><dd>{ma}</dd>
      <dt>{e(t["players"])}</dt><dd>{int(status.get("players") or 0)}</dd>
      <dt>{e(t["sessions"])}</dt><dd>{int(status.get("sessions") or 0)}</dd>
      <dt>{e(t["start"])}</dt><dd>{e(start)}</dd>{alarm_line(t, status)}
    </dl>
    {hint}"""


def alarm_line(t: dict, status: dict) -> str:
    """Zeile „Wecker“ (#361), nur wenn es Wecker gibt: nur die Anzahl. Die
    Termine stehen in der Liste darüber, und die gibt es nur über Home
    Assistant (`alarm_list`)."""
    info = status.get("alarms")
    if not info:
        return ""
    text = t["alarms_active"].format(n=int(info.get("active") or 0))
    return f'\n      <dt>{html.escape(t["alarms"])}</dt><dd>{html.escape(text)}</dd>'


def _moment(t: dict, ts: float, tz_name: str | None, with_weekday: bool = True) -> str:
    """„Mo 22.12. 06:30“ bzw. „Mon, Dec 22, 06:30“ in der Zeitzone des Weckers."""
    try:
        tz = ZoneInfo(tz_name or "UTC")
    except Exception:
        tz = ZoneInfo("UTC")
    at = datetime.fromtimestamp(float(ts), tz)
    day = t["weekday_names"][at.weekday()]
    if not t["months"]:
        return (f"{day} " if with_weekday else "") + f"{at.day}.{at.month}. {at:%H:%M}"
    return (f"{day}, " if with_weekday else "") + f"{t['months'][at.month - 1]} {at.day}, {at:%H:%M}"


def _occurrence(t: dict, result: dict, tz_name: str | None) -> str:
    """Der Termin des letzten Ergebnisses. `occurrence` ist der lokale Termin
    (2026-12-19T07:30), `at` nur der Zeitpunkt des Aufschreibens — bei
    „verpasst“ erst beim nächsten Start der Brücke."""
    key = result.get("occurrence")
    try:
        day, clock = str(key).split("T")
        moment = datetime.fromisoformat(f"{day}T{clock}")
        name = t["weekday_names"][moment.weekday()]
        if not t["months"]:
            return f"{name} {moment.day}.{moment.month}. {moment:%H:%M}"
        return f"{name}, {t['months'][moment.month - 1]} {moment.day}, {moment:%H:%M}"
    except Exception:
        pass
    try:
        return _moment(t, result["at"], tz_name) if result.get("at") else ""
    except Exception:
        return ""


def _days(t: dict, alarm: dict) -> str:
    """„Einmalig“, „Täglich“, „Wochentags“, „Wochenende“ oder die Tage (Montag zuerst)."""
    raw = alarm.get("weekdays")
    days = sorted({d for d in raw if isinstance(d, int) and not isinstance(d, bool) and 1 <= d <= 7}) \
        if isinstance(raw, list) else []
    if not days:
        return t["once"]
    if days == [1, 2, 3, 4, 5, 6, 7]:
        return t["daily"]
    if days == [1, 2, 3, 4, 5]:
        return t["weekdays"]
    if days == [6, 7]:
        return t["weekends"]
    return ", ".join(t["weekday_names"][d - 1] for d in days)


def _source(t: dict, alarm: dict) -> str:
    """„Playlist „Morgen““ bzw. „Lieblingslieder gemischt“."""
    source = alarm.get("source") if isinstance(alarm.get("source"), dict) else {}
    kind = t["kinds"].get(source.get("kind"), "") if isinstance(source.get("kind"), str) else ""
    name = str(source.get("name") or "").strip()
    if source.get("kind") == "favorite_tracks" or not name:
        return kind
    return t["source_named"].format(kind=kind, name=name)


def _volume(t: dict, alarm: dict) -> str:
    volume = alarm.get("volume")
    if not isinstance(volume, dict):
        return ""
    start, target, seconds = volume.get("start"), volume.get("target"), volume.get("ramp_seconds") or 0
    if not isinstance(start, int):
        return ""
    # Wie `perform()`: angehoben wird nur mit Dauer und anderem Ziel, sonst
    # bleibt es bei der Startlautstärke (App: „The alarm plays at the start volume.“).
    if isinstance(target, int) and isinstance(seconds, int) and seconds > 0 and start != target:
        minutes = max(1, round(seconds / 60))
        return t["alarm_ramp"].format(start=start, target=target, minutes=minutes)
    return t["alarm_volume"].format(target=start)


def _result(t: dict, result: dict) -> tuple[str, bool]:
    """Satz zum letzten Termin und ob er schiefging. Dieselben Sätze wie in der App."""
    texts = t["results"]
    status = result.get("status")
    if status in ("ok", "skipped", "missed"):
        return texts[status], status != "ok" and status != "skipped"
    detail = str(result.get("detail") or "").replace("; marker not saved", "")
    if detail == "bridge was not running":
        return texts["missed"], True
    if detail == "cancelled":
        return texts["cancelled"], True
    if detail.startswith("did not start playing"):
        return texts["did not start playing"], True
    if detail in texts:
        return texts[detail], True
    return texts["other"].format(detail=detail or status or "?"), True


def _order(alarm: dict) -> tuple:
    """Aktive nach nächstem Termin, danach die ausgeschalteten nach Uhrzeit,
    unlesbare Einträge ganz unten."""
    try:
        upcoming = alarm.get("next_fire") if alarm.get("enabled") else None
        if upcoming:
            return (0, float(upcoming), 0, 0)
        return (1, 0.0, int(alarm.get("hour") or 0), int(alarm.get("minute") or 0))
    except Exception:
        return (2, 0.0, 0, 0)


def _row(t: dict, alarm: dict, owners: set) -> str:
    """Eine Zeile der Liste. Werte von Nutzern und Server werden maskiert."""
    e = html.escape
    on = alarm.get("enabled") is True
    source = _source(t, alarm)
    label = str(alarm.get("label") or "").strip()
    title = label or source
    # Aktueller Name aus MA (`player_shown`), sonst der beim Speichern abgelegte.
    meta = [str(alarm.get("player_shown") or alarm.get("player_name") or alarm.get("player_id") or "")]
    if label and source:
        meta.append(source)
    meta.append(_volume(t, alarm))
    if len(owners) > 1 and alarm.get("user_name"):
        meta.append(t["alarm_by"].format(name=str(alarm["user_name"])))
    lines = [f'<p class="title">{e(title)}' + ("" if on else f'<span class="badge">{e(t["alarm_off"])}</span>') + "</p>",
             f'<p class="meta">{e(" · ".join(m for m in meta if m))}</p>']
    if on and alarm.get("next_fire"):
        when = _moment(t, alarm["next_fire"], alarm.get("timezone"))
        lines.append(f'<p class="next">{e(t["alarm_next"].format(when=when))}</p>')
    result = alarm.get("last_result")
    if isinstance(result, dict) and result.get("status"):
        text, bad = _result(t, result)
        when = _occurrence(t, result, alarm.get("timezone"))
        if when:
            lines.append(f'<p class="last">{e(t["alarm_last"].format(when=when))}</p>')
        lines.append(f'<p class="last{" bad" if bad else ""}">{e(text)}</p>')
    clock = f'{int(alarm["hour"]):02d}:{int(alarm["minute"]):02d}'
    return (f'<li class="{"" if on else "off"}"><div class="clock"><strong>{clock}</strong>'
            f'<span>{e(_days(t, alarm))}</span></div><div class="what">{"".join(lines)}</div></li>')


def alarm_list(t: dict, status: dict) -> str:
    """Abschnitt „Wecker“ mit allen Weckern der Brücke (#361), nur zum Ansehen.
    Nur über Home Assistant (`controls`): Port 8090 hat keine Anmeldung, und
    wann jemand aufsteht, geht das Heimnetz nichts an. Ohne Wecker leer, damit
    die Seite für Nutzer ohne Wecker aussieht wie bisher. Namen, Bezeichnungen
    und Quellen kommen von den Nutzern und werden maskiert."""
    alarms = status.get("alarm_list")
    if not status.get("controls") or not alarms:
        return ""
    e = html.escape
    alarms = [a for a in alarms if isinstance(a, dict)]
    owners = {u for a in alarms if isinstance(u := a.get("user_id"), str) and u}
    rows = []
    for alarm in sorted(alarms, key=_order):
        # Ein unlesbarer Eintrag (von Hand bearbeitet, beschädigt) darf die
        # Seite samt Tasten nicht mitreißen: er fehlt dann nur in der Liste.
        try:
            rows.append(_row(t, alarm, owners))
        except Exception as err:
            log.warning("Wecker %s nicht darstellbar: %s", alarm.get("id"), type(err).__name__)
    if not rows:
        return ""
    return (f'<section class="status"><h2>{e(t["alarms"])}</h2>'
            f'<ul class="alarms">{"".join(rows)}</ul></section>')


def live(lang: str, status: dict) -> dict:
    """Die beiden Blöcke, die sich ändern; die Seite tauscht nur sie aus."""
    t = TEXT.get(lang, TEXT["en"])
    return {"now": now_playing(t, status.get("now") or [], bool(status.get("controls"))), "facts": facts(t, status),
            "alarms": alarm_list(t, status)}


# Holt nur die veränderlichen Blöcke und setzt sie nur bei einer Änderung ein.
SCRIPT = """
const seen = {};
async function refresh() {
  if (document.hidden) return;
  try {
    const r = await fetch("live", { cache: "no-store" });
    if (!r.ok) return;
    const blocks = await r.json();
    for (const id of ["now", "facts", "alarms"]) {
      if (seen[id] === blocks[id]) continue;
      seen[id] = blocks[id];
      const box = document.getElementById(id), old = document.activeElement;
      const key = box.contains(old) ? old.dataset : null;
      box.innerHTML = blocks[id];
      if (key) focusAgain(box, key);
    }
  } catch (e) { /* Brücke startet gerade neu: beim nächsten Mal */ }
}
// Tastatur: nach dem Tausch auf derselben Taste stehen bleiben (Play wird zu Pause).
const twins = { play: "pause", pause: "play", favorite: "unfavorite", unfavorite: "favorite" };
function focusAgain(box, key) {
  const mine = [...box.querySelectorAll("button")].filter(b => b.dataset.player === key.player);
  (mine.find(b => b.dataset.do === key.do) || mine.find(b => b.dataset.do === twins[key.do]))?.focus();
}
document.getElementById("now").addEventListener("click", async event => {
  const key = event.target.closest("button[data-do]");
  if (!key) return;
  const failed = document.getElementById("failed");
  key.disabled = true;
  try {
    const r = await fetch("control", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ player_id: key.dataset.player, action: key.dataset.do }) });
    failed.hidden = r.ok;
  } catch (e) { failed.hidden = false; }
  key.disabled = false;
  for (const wait of [300, 1500, 3000]) setTimeout(refresh, wait);
});
setInterval(refresh, 5000);
document.addEventListener("visibilitychange", refresh);
"""


def render(lang: str, status: dict) -> str:
    """HTML der Seite. `status`: version, connected, server_version, players,
    sessions (Anzahl), start (bool), now (Liste: title, artist, speakers,
    playing, thumb, player_id, radio, spoken, favorite), controls (bool),
    alarms (None oder active, next, timezone), alarm_list (nur über Ingress:
    die Wecker wie `/v1/alarms` sie zeigt, mit next_fire)."""
    t = TEXT.get(lang, TEXT["en"])
    e = html.escape
    store = e(APP_STORE.format(ct="HA-Bridge-panel"))
    store_qr = e(APP_STORE.format(ct="HA-Bridge-panel-qr"))
    chips = "".join(f"<li>{e(c)}</li>" for c in t["chips"])
    blocks = live(lang, status)
    return f"""<!DOCTYPE html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<noscript><meta http-equiv="refresh" content="30"></noscript>
<title>{e(t["title"])}</title>
<style>{CSS}</style>
</head>
<body>
<main>
  <p class="unofficial">{e(t["unofficial"])}</p>
  <section class="hero">
    <div>
      <div class="brand">
        <img src="appicon.png" alt="">
        <div><h1>Mobile MA</h1><p>{e(t["headline"])}</p></div>
      </div>
      <p class="pitch">{e(t["pitch"])}</p>
      <ul class="chips">{chips}</ul>
      <div class="cta">
        <a href="{store}" target="_blank" rel="noopener"><img src="appstore-badge-{lang}.svg" alt="{e(t["badge_alt"])}"></a>
        <a class="more" href="{e(SITE.format(lang=lang))}" target="_blank" rel="noopener">{e(t["more"])}</a>
      </div>
      <p class="price">{e(t["price"])}</p>
    </div>
    <div class="qr">
      <a href="{store_qr}" target="_blank" rel="noopener"><img src="appstore-qr.svg" alt="{e(t["badge_alt"])}"></a>
      <span>{e(t["scan"])}</span>
    </div>
  </section>
  <section class="status">
    <h2>{e(t["now"])}</h2>
    <div id="now">{blocks["now"]}</div>
    <p id="failed" role="alert" hidden>{e(t["failed"])}</p>
  </section>
  <div id="alarms">{blocks["alarms"]}</div>
  <section class="status">
    <h2>{e(t["status"])}</h2>
    <div id="facts">{blocks["facts"]}</div>
    <p class="hint">{e(t["needs"])} <a href="{e(GUIDE.format(lang=lang))}" target="_blank" rel="noopener">{e(t["guide"])}</a></p>
    <footer>{e(t["refresh"])}</footer>
  </section>
</main>
<script>{SCRIPT}</script>
</body>
</html>
"""
