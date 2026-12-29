"""Wie lange Karte (Live-Aktivität) und Fernsitzung stehen bleiben (#738).

Eine Regel für beide, ohne Zustand und ohne Netz. Vorgaben vom 29.12.2026:
gestoppt eine Minute, pausiert fünf, Verbindung zu Music Assistant weg zwei,
nicht zu Hause: gleich nach der Bestätigung.
"""
from __future__ import annotations

STOP_GRACE = 60.0
PAUSE_GRACE = 5 * 60.0
OFFLINE_GRACE = 2 * 60.0
# So lange muss Home Assistant „nicht zu Hause“ melden, damit ein kurzer
# Aussetzer der Ortung nichts beendet.
AWAY_GRACE = 60.0
# So lange nach „zu Hause“ öffnet die Brücke noch nichts: Die Ortung ist oft
# schneller als das WLAN. Ohne WLAN schließt die App die Karte gleich wieder,
# und ihr Token erreicht die Brücke nicht.
HOME_GRACE = 60.0
# Erst nach so langer Abwesenheit zählt „weggewischt“ nicht mehr. Kürzer wäre
# auch ein Aussetzer der Ortung zu Hause, und die Karte käme ungebeten zurück.
OUT_GRACE = 5 * 60.0
# So lange nach einem eigenen Start-Push gilt ein neues Token als Antwort darauf.
# Danach hat der Nutzer selbst geöffnet. Die Karte wartet auf „Erlauben“, die
# Fernsitzung meldet sich sofort.
CARD_ANSWER = 15 * 60.0
SESSION_ANSWER = 2 * 60.0


def opened_at(pushed_at: float | None, answer: float, now: float) -> float:
    return pushed_at if pushed_at is not None and now - pushed_at < answer else now


def is_stopped(player: dict | None, queue: dict | None) -> bool:
    """Eindeutig gestoppt. Pausiert, gerade nicht erreichbar oder ohne lesbaren
    Titel zählt nicht dazu und bekommt die längere Frist."""
    return player is not None and bool(player.get("available", True)) \
        and player.get("state") == "idle" and (queue or {}).get("state") != "paused"


def silence_over(since: float, held: bool, now: float) -> bool:
    """`held`: In dieser Stille war der Player nicht durchgehend gestoppt."""
    return now - since > (PAUSE_GRACE if held else STOP_GRACE)


def offline_over(offline_since: float | None, now: float) -> bool:
    return offline_since is not None and now - offline_since > OFFLINE_GRACE


def was_out(away_since: float | None, now: float) -> bool:
    """Lange genug weg, dass nach der Heimkehr alles wiederkommen darf."""
    return away_since is not None and now - away_since >= OUT_GRACE


def forgotten_when_out(started: dict[str, float], with_card: set[str], pushed: set[str], now: float) -> list[str]:
    """Player, die nach der Heimkehr wieder eine Karte bekommen dürfen. Ihre alte
    hat die App unterwegs geschlossen, was hier wie weggewischt aussieht.
    `pushed`: per Push geöffnet, ohne Token. Solange die Antwort noch kommen
    kann, steht die Karte vielleicht, und eine zweite käme daneben."""
    return [i for i, at in started.items() if i not in with_card and not (i in pushed and now - at < CARD_ANSWER)]


def end_reason(offline_since: float | None, away_since: float | None, opened_at: float,
               is_local: bool, now: float) -> str | None:
    """Grund, der unabhängig vom Player gilt. Was unterwegs geöffnet wurde, hat
    der Nutzer selbst geöffnet und bleibt; ebenso das iPhone als Player."""
    if offline_over(offline_since, now):
        return "keine Verbindung zu Music Assistant"
    if away_since is not None and not is_local and opened_at <= away_since:
        return "nicht zu Hause"
    return None
