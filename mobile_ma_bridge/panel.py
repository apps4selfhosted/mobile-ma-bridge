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
from pathlib import Path

WWW = Path(__file__).with_name("www")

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
      <dt>{e(t["start"])}</dt><dd>{e(start)}</dd>
    </dl>
    {hint}"""


def live(lang: str, status: dict) -> dict:
    """Die beiden Blöcke, die sich ändern; die Seite tauscht nur sie aus."""
    t = TEXT.get(lang, TEXT["en"])
    return {"now": now_playing(t, status.get("now") or [], bool(status.get("controls"))), "facts": facts(t, status)}


# Holt nur die veränderlichen Blöcke und setzt sie nur bei einer Änderung ein.
SCRIPT = """
const seen = {};
async function refresh() {
  if (document.hidden) return;
  try {
    const r = await fetch("live", { cache: "no-store" });
    if (!r.ok) return;
    const blocks = await r.json();
    for (const id of ["now", "facts"]) {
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
    playing, thumb, player_id, radio, spoken, favorite), controls (bool)."""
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
