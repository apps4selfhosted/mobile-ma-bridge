"""Seite der Brücke: Werbung für Mobile MA und Stand der Brücke (ab 0.2.0).

Home Assistant zeigt sie als Eintrag „Mobile MA“ in der Seitenleiste (Ingress),
Docker unter http://<host>:8090/. Alle Verweise sind relativ, weil Home
Assistant die Seite unter /api/hassio_ingress/<token>/ ausliefert. Die Seite
zeigt keine Geheimnisse (kein Token, kein Kanal-Secret) – sie ist wie /healthz
im Heimnetz offen.

Sprache (#1238): alle Sprachen der App (`panel_text.py`). In Home Assistant
gilt, was dort eingestellt ist: Die Brücke liefert die Seite gleich in der Sprache
von Home Assistant (`ha_language.py`); weicht das Profil des Nutzers ab, lädt die
Seite sich mit `?lang=` neu. Sonst gilt der Browser; Rückfall Englisch.
Arabisch läuft von rechts nach links, die Tasten bleiben links nach rechts.

Hell/Dunkel (#1238): In Home Assistant folgt die Seite dem Design des
HA-Profils (Hell, Dunkel oder Automatisch = wie das System). Die Ingress-Seite
hat denselben Ursprung wie Home Assistant und liest dort `hass.themes.darkMode`,
ersatzweise `selectedTheme` im localStorage. Außerhalb von Home Assistant
(Docker, Port 8090) gilt die Einstellung des Systems.

„Inoffiziell“ steht immer zuerst (Beanstandung 02.10.2026).
"""
from __future__ import annotations

import html
import json
import logging
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from panel_text import LANGUAGES, RTL, TEXT

WWW = Path(__file__).with_name("www")
log = logging.getLogger("bridge.panel")

# Store-Link mit Kampagnen-Kennung für App Store Connect (ASC Analytics).
APP_STORE = "https://apps.apple.com/app/mobile-ma/id6761258120?pt=128697224&ct={ct}&mt=8"
GUIDE = "https://www.mobile-ma.app/{lang}/remote-session/"
SITE = "https://www.mobile-ma.app/{lang}/"
# Die Landingpage gibt es in jeder Sprache der App (#1238); Pfade klein geschrieben.
# Japanisch (#1239) noch nicht: bis dahin führen die Links auf die englische Fassung.
SITE_LANGUAGES = {lang: lang.lower() for lang in LANGUAGES if lang != "ja"}
# App-Store-Plaketten, die als Datei vorliegen; sonst die englische.
BADGES = ("de", "en")

ASSETS = {
    "appicon.png": "image/png",
    "appstore-badge-en.svg": "image/svg+xml",
    "appstore-badge-de.svg": "image/svg+xml",
    "appstore-qr.svg": "image/svg+xml",
}

CSS = """
:root { color-scheme: light; LIGHT }
:root[data-scheme="dark"] { color-scheme: dark; DARK }
@media (prefers-color-scheme: dark) { :root:not([data-scheme]) { color-scheme: dark; DARK } }
* { box-sizing: border-box; }
body { margin:0; background:var(--bg); color:var(--text);
       font: 15px/1.5 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }
main { max-width: 920px; margin: 0 auto; padding: 24px 20px 40px; }
.unofficial { color:var(--muted); font-size:13px; margin:0 0 16px; }
.hero { display:grid; grid-template-columns: 1fr auto; gap:28px; align-items:center;
        background: var(--hero);
        border:1px solid var(--line); border-radius:20px; padding:28px; }
.brand { display:flex; gap:16px; align-items:center; margin-bottom:14px; }
.brand img { width:64px; height:64px; border-radius:15px; }
.brand h1 { margin:0; font-size:28px; letter-spacing:-0.3px; }
.brand p { margin:2px 0 0; color:var(--teal); font-weight:600; }
.pitch { margin:0 0 14px; font-size:16px; }
.chips { display:flex; flex-wrap:wrap; gap:8px; margin:0 0 18px; padding:0; list-style:none; }
.chips li { border:1px solid var(--line); background:var(--chip); border-radius:999px; padding:3px 12px; font-size:13px; }
.cta { display:flex; flex-wrap:wrap; gap:14px; align-items:center; }
.cta img { height:48px; width:auto; display:block; }
.cta a.more { color:var(--teal); }
.price { color:var(--muted); font-size:13px; margin:12px 0 0; }
.qr { text-align:center; }
.qr a { display:block; background:#fff; padding:10px; border-radius:14px; border:1px solid var(--line); }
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
.now .keys { display:flex; gap:4px; flex:none; direction:ltr; }
.keys button { width:44px; height:44px; padding:0; border:0; border-radius:50%; background:none; color:var(--text); cursor:pointer;
               display:grid; place-items:center; font:600 13px/1 inherit; }
.keys button:hover { background:var(--hover); }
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
                 color:var(--muted); margin-inline-start:6px; vertical-align:2px; }
@media (max-width: 640px) { .now { flex-wrap:wrap; } .now .keys { width:100%; justify-content:center; } .hero { grid-template-columns: 1fr; } .qr { display:none; } }
"""
# Dunkel = die bisherige Seite; Hell mit dunklerem Türkis (Kontrast ≥ 4,5:1 auf Weiß).
DARK = ("--bg:#0b111a; --card:#121b27; --line:#223042; --text:#e8eef5; --muted:#9fb0c2; --teal:#1fd1b2; "
        "--bad:#ff7a6b; --chip:rgba(255,255,255,.04); --hover:rgba(255,255,255,.08); "
        "--hero:radial-gradient(120% 140% at 0% 0%, #12403c 0%, #121b27 55%, #24183a 100%);")
LIGHT = ("--bg:#f3f5f8; --card:#ffffff; --line:#d5dde6; --text:#14202e; --muted:#566578; --teal:#08786a; "
         "--bad:#c0392b; --chip:rgba(20,32,46,.04); --hover:rgba(20,32,46,.07); "
         "--hero:radial-gradient(120% 140% at 0% 0%, #d4f2ec 0%, #ffffff 55%, #ece4f8 100%);")
CSS = CSS.replace("DARK", DARK).replace("LIGHT", LIGHT)


_BY_LOWER = {code.lower(): code for code in LANGUAGES}
# Nur die Grundsprache genannt: Portugiesisch heißt im Browser meist Brasilien
# (CLDR „pt“ = pt-BR). Home Assistant nennt Portugal „pt“, das übersetzt die Seite selbst.
_BASE = {"pt": "pt-BR"}


def _supported(tag: str) -> str | None:
    tag = tag.strip().replace("_", "-").lower()
    if not tag or tag == "*":
        return None
    if tag in _BY_LOWER:
        return _BY_LOWER[tag]
    base = tag.split("-")[0]
    return _BY_LOWER.get(base) or _BASE.get(base)


def language(accept_language: str | None, wanted: str | None = None, home: str | None = None) -> str:
    """Sprache der Seite: `wanted` (`?lang=`, von der Seite aus dem HA-Profil
    gesetzt), sonst `home` (Einstellung von Home Assistant, dort heißt Portugal
    „pt“; ohne passende Übersetzung Englisch). Nur ohne beides zählt der
    Browser: die erste unterstützte nach Gewicht (q), sonst Englisch."""
    if wanted and wanted in LANGUAGES:
        return wanted
    if home:
        return "pt-PT" if home == "pt" else _supported(home) or "en"
    ranked = []
    for pos, part in enumerate((accept_language or "").split(",")):
        tag, _, params = part.partition(";")
        q = 1.0
        for param in params.split(";"):
            key, _, value = param.strip().partition("=")
            if key == "q":
                try:
                    q = float(value)
                except ValueError:
                    q = 0.0
        if q > 0:
            ranked.append((-q, pos, tag))
    for _, _, tag in sorted(ranked):
        found = _supported(tag)
        if found:
            return found
    return "en"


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
      <dt>{e(t["start"])}</dt><dd>{e(start)}</dd>{presence_line(t, status)}{alarm_line(t, status)}
    </dl>
    {hint}"""


def presence_line(t: dict, status: dict) -> str:
    """Zeile „Anwesenheit“, nur über Home Assistant und nur mit eingestellter Person."""
    who = status.get("presence")
    if not who:
        return ""
    mark = ' class="bad"' if who["state"] in ("not_found", "unreachable") else ""
    return (f'\n      <dt>{html.escape(t["presence"])}</dt><dd>{html.escape(who["name"])}: '
            f'<span{mark}>{html.escape(t["presence_states"][who["state"]])}</span></dd>')


def alarm_line(t: dict, status: dict) -> str:
    """Zeile „Wecker“ (#361), nur wenn es Wecker gibt: nur die Anzahl. Die
    Termine stehen in der Liste darüber, und die gibt es nur über Home
    Assistant (`alarm_list`)."""
    info = status.get("alarms")
    if not info:
        return ""
    n = int(info.get("active") or 0)
    form = t["alarms_active"]
    if isinstance(form, dict):
        form = form["one"] if n == 1 else form["other"]
    text = form.format(n=n)
    return f'\n      <dt>{html.escape(t["alarms"])}</dt><dd>{html.escape(text)}</dd>'


def _when(t: dict, at: datetime) -> str:
    """Termin in der Form der Sprache: „Mo 22.12. 06:30“, „Mon, Dec 22, 06:30“ …"""
    return t["moment"].format(wd=t["weekday_names"][at.weekday()], d=at.day, m=at.month, mm=f"{at.month:02d}",
                              mon=t["months"][at.month - 1], hm=f"{at:%H:%M}")


def _moment(t: dict, ts: float, tz_name: str | None) -> str:
    """Zeitpunkt `ts` in der Zeitzone des Weckers."""
    try:
        tz = ZoneInfo(tz_name or "UTC")
    except Exception:
        tz = ZoneInfo("UTC")
    return _when(t, datetime.fromtimestamp(float(ts), tz))


def _occurrence(t: dict, result: dict, tz_name: str | None) -> str:
    """Der Termin des letzten Ergebnisses. `occurrence` ist der lokale Termin
    (2026-12-19T07:30), `at` nur der Zeitpunkt des Aufschreibens — bei
    „verpasst“ erst beim nächsten Start der Brücke."""
    key = result.get("occurrence")
    try:
        day, clock = str(key).split("T")
        return _when(t, datetime.fromisoformat(f"{day}T{clock}"))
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
    return t.get("sep", ", ").join(t["weekday_names"][d - 1] for d in days)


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


# Läuft im Kopf, vor dem ersten Zeichnen (#1238). Liest im Ingress-Rahmen das
# Design und die Sprache des HA-Profils. Der Rahmen hat denselben Ursprung wie
# Home Assistant; außerhalb (Port 8090) wirft der Zugriff, dann gilt das System.
# `hass.themes.darkMode` ist das, was HA gerade zeigt (Automatisch schon
# aufgelöst); `selectedTheme.dark` fehlt bei Automatisch.
HEAD_SCRIPT = """
(() => {
  const root = document.documentElement, system = matchMedia("(prefers-color-scheme: dark)");
  function hass() {
    for (const win of [window.parent, window.top]) {
      try {
        if (win === window) continue;
        const h = win.document.querySelector("home-assistant")?.hass;
        if (h) return h;
      } catch (e) { /* anderer Ursprung: kein Home Assistant */ }
    }
    return null;
  }
  function dark() {
    const mode = hass()?.themes?.darkMode;
    if (typeof mode === "boolean") return mode;
    try {
      const saved = JSON.parse(localStorage.getItem("selectedTheme") || "null");
      if (typeof saved?.dark === "boolean") return saved.dark;
    } catch (e) { /* kein Zugriff oder kein JSON */ }
    return system.matches;
  }
  function apply() {
    const scheme = dark() ? "dark" : "light";
    if (root.dataset.scheme !== scheme) root.dataset.scheme = scheme;
  }
  apply();
  system.addEventListener("change", apply);
  addEventListener("storage", apply);
  setInterval(apply, 1000);
  // Sprache des HA-Profils; Portugal heißt dort „pt“. Ohne passende Übersetzung Englisch.
  const known = LANGS, wanted = { pt: "pt-PT" }, ha = hass()?.language;
  const code = ha && (wanted[ha] || known.find(c => c.toLowerCase() === ha.toLowerCase())
                      || known.find(c => c === ha.split("-")[0]) || "en");
  const url = new URL(location.href);
  if (code && code !== root.lang && url.searchParams.get("lang") !== code) {
    url.searchParams.set("lang", code);
    location.replace(url);
  }
})();
"""

# Holt nur die veränderlichen Blöcke und setzt sie nur bei einer Änderung ein.
SCRIPT = """
const seen = {};
// Beim ersten Abruf steht der Block meist schon genauso auf der Seite: dann nicht
// austauschen, sonst baut der Browser Cover und Tasten ohne Grund neu auf.
function shown(box, html) {
  const fresh = document.createElement("template");
  fresh.innerHTML = html;
  return fresh.innerHTML === box.innerHTML;
}
async function refresh() {
  if (document.hidden) return;
  try {
    const r = await fetch("live?lang=" + encodeURIComponent(document.documentElement.lang), { cache: "no-store" });
    if (!r.ok) return;
    const blocks = await r.json();
    for (const id of ["now", "facts", "alarms"]) {
      if (seen[id] === blocks[id]) continue;
      const first = !(id in seen), box = document.getElementById(id), old = document.activeElement;
      seen[id] = blocks[id];
      if (first && shown(box, blocks[id])) continue;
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
    lang = lang if lang in TEXT else "en"
    t = TEXT[lang]
    e = html.escape
    site = SITE_LANGUAGES.get(lang, "en")
    badge = lang if lang in BADGES else "en"
    head_script = HEAD_SCRIPT.replace("LANGS", json.dumps(list(LANGUAGES)))
    store = e(APP_STORE.format(ct="HA-Bridge-panel"))
    store_qr = e(APP_STORE.format(ct="HA-Bridge-panel-qr"))
    chips = "".join(f"<li>{e(c)}</li>" for c in t["chips"])
    blocks = live(lang, status)
    return f"""<!DOCTYPE html>
<html lang="{lang}" dir="{"rtl" if lang in RTL else "ltr"}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<noscript><meta http-equiv="refresh" content="30"></noscript>
<title>{e(t["title"])}</title>
<script>{head_script}</script>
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
        <a href="{store}" target="_blank" rel="noopener"><img src="appstore-badge-{badge}.svg" alt="{e(t["badge_alt"])}"></a>
        <a class="more" href="{e(SITE.format(lang=site))}" target="_blank" rel="noopener">{e(t["more"])}</a>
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
    <p class="hint">{e(t["needs"])} <a href="{e(GUIDE.format(lang=site))}" target="_blank" rel="noopener">{e(t["guide"])}</a></p>
    <footer>{e(t["refresh"])}</footer>
  </section>
</main>
<script>{SCRIPT}</script>
</body>
</html>
"""
