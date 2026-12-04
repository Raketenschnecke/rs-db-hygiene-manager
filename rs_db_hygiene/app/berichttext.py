"""Sprache des Statusberichts (Punkt 400, 0.7.1b12): Texte, Zahlen und Datum auf Deutsch oder Englisch.

Wie die Oberfläche ist der deutsche Text der Schlüssel. Das englische Wörterbuch liegt in bericht_en.json neben diesem Modul
(nicht in static/i18n/en.json: der Bericht erscheint nie in der Oberfläche und würde dort nur die Ladezeit erhöhen).
Eingesetzte Werte stehen im Schlüssel als {n} (Zahl) oder {x} (sonstiger Wert) und werden in ihrer Reihenfolge eingesetzt, wie
in en.json der Oberfläche. Die Werte kommen schon fertig formatiert (zahl, vz, datum mit derselben Sprache).
tools/i18n_pruefen.py prüft, dass jeder Text aus tr(…) und t_(…) in bericht.py und bericht_mail.py einen Eintrag hat und dass
kein Eintrag übrig ist.

Deutsch bleibt genau wie bisher (Komma, kein Tausenderpunkt, 01.12.2026). Englisch: Punkt als Dezimalzeichen, Komma als
Tausendertrenner, Datum ohne Verwechslungsgefahr zwischen Tag und Monat („Dec 1, 2026“), 24-Stunden-Uhr.
Fehlt ein englischer Eintrag, bleibt der deutsche Text stehen (der Bericht scheitert nie an einer Übersetzung).
"""
import datetime
import json
import math
import os
import re

PFAD_EN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bericht_en.json")
MONATE = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
_PLATZ = re.compile(r"\{[nx]\}")
_EN = {}


def sprache_norm(s):
    """„en“, „en-GB“, „fr“ … → „en“; „de“, „de-CH“, leer oder ungültig → „de“ (wie main.sprache)."""
    if not isinstance(s, str) or not s.strip():
        return "de"
    return "de" if s.strip().lower().split("-")[0] == "de" else "en"


def _woerter():
    if not _EN:
        try:
            with open(PFAD_EN, encoding="utf-8") as f:
                d = json.load(f)
            _EN.update({k: v for k, v in d.items() if isinstance(v, str) and v and not k.startswith("_")})
        except (OSError, ValueError, AttributeError):
            _EN["\x00"] = ""          # nicht lesbar: nicht bei jedem Text erneut versuchen, Deutsch bleibt stehen
    return _EN


def t_(text):
    """Markiert einen festen Text für das Prüfskript (Übersetzung erst beim Einsetzen mit tr)."""
    return text


def tr(sprache, text, *werte):
    """Text in der Sprache, Platzhalter {n}/{x} der Reihe nach durch werte ersetzt (fehlende Werte: „–“)."""
    if sprache == "en":
        text = _woerter().get(text, text)
    return einsetzen(text, *werte)


def einsetzen(text, *werte):
    """Platzhalter {n}/{x} in text der Reihe nach durch werte ersetzen (ohne werte: text unverändert)."""
    if not werte:
        return text
    it = iter(werte)
    return _PLATZ.sub(lambda _m: str(next(it, "–")), text)


def zahl_ok(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def zahl(sprache, x, n=None):
    """Zahl formatiert; n = Nachkommastellen. Deutsch: 1.234,5 (Tausenderpunkt seit Punkt 437, Andreas 04.12.2026). Englisch: 1,234.5."""
    if not zahl_ok(x):
        return "–"
    if n is not None:
        t = f"{x:,.{n}f}"
    elif isinstance(x, float):              # ohne feste Stellen: bis 6 Nachkommastellen, Nullen weg, nie Exponent (statt :g)
        t = f"{x:,.6f}".rstrip("0").rstrip(".")
    else:
        t = f"{x:,}"
    if sprache == "en":
        return t
    return t.translate(str.maketrans(",.", ".,"))


def vz(sprache, x, n=None):
    """Mit Vorzeichen (+, −, ±0)."""
    if not zahl_ok(x):
        return "–"
    if x == 0:
        return "±0"
    return ("+" if x > 0 else "−") + zahl(sprache, abs(x), n)


def datum(sprache, ts, art="datum"):
    """art: „datum“ 01.12.2026 / Dec 1, 2026 · „kurz“ 01.12. / Dec 1 · „zeit“ 01.12.2026 05:30 / Dec 1, 2026, 05:30.
    ts: Zeitstempel (Ortszeit) oder datetime.date; unbrauchbar → „–“."""
    try:
        d = ts if isinstance(ts, datetime.date) else datetime.datetime.fromtimestamp(ts) if zahl_ok(ts) else None
        if d is None:
            return "–"
        if sprache == "en":
            t = f"{MONATE[d.month - 1]} {d.day}"
            if art != "kurz":
                t += f", {d.year}"
            if art == "zeit" and isinstance(d, datetime.datetime):
                t += f", {d:%H:%M}"
            return t
        return d.strftime({"kurz": "%d.%m.", "zeit": "%d.%m.%Y %H:%M"}.get(art, "%d.%m.%Y"))
    except (OverflowError, OSError, ValueError):
        return "–"
