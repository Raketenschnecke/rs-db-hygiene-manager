"""Verlauf, den Dashboard-Karten anzeigen: je Kartenstelle Entität und Zeitraum in Tagen (liest nur).

Ausgewertet werden die in der Oberfläche angelegten Dashboards (.storage/lovelace*). Nicht erkennbar sind YAML-Dashboards und Karten,
die Entität oder Zeitraum nur in ihrem Programmcode festlegen.

Woher eine Karte ihre Werte nimmt (Feld quelle):
  roh        States
  verlauf    States, ältere Zeit füllt HA mit Stundenwerten der Langzeitstatistik auf
  kurz       5-Minuten-Statistik (wird wie die States mit der Kurzzeit gelöscht)
  langzeit   Stundenstatistik
Fremdkarten nennen ihre Quelle nicht; sie gelten als „verlauf“ und als nicht sicher.
"""
from __future__ import annotations

import os
import re
from collections.abc import Iterator
from typing import Any, NamedTuple
from urllib.parse import quote

import herkunft

STUNDEN_VORGABE = 24
TAGE_VORGABE = 30
KALENDER_TAGE = {"hour": 1, "day": 1, "week": 7, "month": 31, "year": 366}
OHNE_VERLAUF = ("calendar", "weather", "todo", "camera", "image")


class Bedarf(NamedTuple):
    """Eine Entität und der Zeitraum, den eine Karte, ein Helfer oder eine Abfrage von ihr braucht."""

    entity_id: str
    tage: float
    quelle: str
    sicher: bool
    name: str                                      # Karte, Helfer oder Automation
    ort: str                                       # Dashboard bzw. Datei
    art: str = "karte"                             # karte, helfer, abfrage
    auswahl: tuple[tuple[str, str, str], ...] = ()  # statt entity_id: (Feld, Vergleich, Wert)
    link: str = ""                                 # Pfad in HA: Dashboard-Ansicht, Helfer oder Editor


def _zahl(x: Any) -> float | None:
    if isinstance(x, bool) or not isinstance(x, (int, float, str)):
        return None
    try:
        wert = float(x)
    except ValueError:
        return None
    return wert if 0 < wert < 1e6 else None


def _entitaeten(karte: dict[str, Any]) -> list[str]:
    eintraege = karte.get("entities")
    roh = list(eintraege) if isinstance(eintraege, list) else []
    roh.append(karte.get("entity"))
    ziel = karte.get("target")
    if isinstance(ziel, dict):
        ids = ziel.get("entity_id")
        roh.extend(ids if isinstance(ids, list) else [ids])
    out: dict[str, None] = {}
    for x in roh:
        eid = x.get("entity") if isinstance(x, dict) else x
        if isinstance(eid, str) and "." in eid:
            out[eid.strip().lower()] = None
    return list(out)


def _statistik_tage(karte: dict[str, Any]) -> float | None:
    """Zeitraum der Karte „statistic“; None bei festem oder vom Energie-Datum abhängigem Zeitraum."""
    zeitraum = karte.get("period")
    if not isinstance(zeitraum, dict):
        return None
    kalender, fenster = zeitraum.get("calendar"), zeitraum.get("rolling_window")
    if isinstance(kalender, dict):
        tage = KALENDER_TAGE.get(str(kalender.get("period")))
        zurueck = kalender.get("offset")
        return tage * (1 + abs(zurueck)) if tage and isinstance(zurueck, int) else tage
    if isinstance(fenster, dict):
        tage = 0.0
        for block in (fenster.get("duration"), fenster.get("offset")):
            if isinstance(block, dict):
                tage += sum(abs(float(v)) / teiler for name, teiler in (("days", 1), ("hours", 24), ("minutes", 1440))
                            if isinstance(v := block.get(name), (int, float)))
        return tage or None
    return None


def _zeitraum(karte: dict[str, Any], typ: str) -> tuple[float, str, bool] | None:
    """(Tage, Quelle, sicher) einer Karte, None ohne erkennbaren Zeitraum."""
    stunden = _zahl(karte.get("hours_to_show"))
    if typ == "history-graph":
        return (stunden or STUNDEN_VORGABE) / 24, "verlauf", True
    if typ == "logbook" or (typ == "sensor" and karte.get("graph") == "line"):
        return (stunden or STUNDEN_VORGABE) / 24, "roh", True
    if typ == "map":
        return (stunden / 24, "roh", True) if stunden else None
    if typ == "statistics-graph":
        if karte.get("energy_date_selection"):
            return None
        return _zahl(karte.get("days_to_show")) or TAGE_VORGABE, "kurz" if karte.get("period") == "5minute" else "langzeit", True
    if typ == "statistic":
        tage = _statistik_tage(karte)
        return (tage, "langzeit", True) if tage else None
    if typ.startswith("custom:"):
        tage = stunden / 24 if stunden else _zahl(karte.get("days_to_show")) or _zahl(karte.get("days"))
        return (tage, "verlauf", False) if tage else None
    return None


def _titel(karte: dict[str, Any], typ: str) -> str:
    for name in ("title", "name", "header"):
        if isinstance(karte.get(name), str) and karte[name].strip():
            return karte[name].strip()
    return typ.removeprefix("custom:")


def aus_konfiguration(konfiguration: Any, dashboard: str, link: str = "") -> Iterator[Bedarf]:
    """Alle Kartenstellen mit erkennbarem Zeitraum, auch in verschachtelten Karten."""
    stapel = [konfiguration]
    while stapel:
        x = stapel.pop()
        if isinstance(x, list):
            stapel.extend(reversed(x))
            continue
        if not isinstance(x, dict):
            continue
        stapel.extend(reversed(list(x.values())))
        typ = x.get("type")
        if not isinstance(typ, str):
            continue
        ids, titel = _entitaeten(x), _titel(x, typ)
        if ids and (z := _zeitraum(x, typ)):
            for eid in ids:
                if z[2] or eid.split(".", 1)[0] not in OHNE_VERLAUF:
                    yield Bedarf(eid, z[0], z[1], z[2], titel, dashboard, link=link)
        funktionen = x.get("features")
        for f in funktionen if ids and isinstance(funktionen, list) else ():
            if isinstance(f, dict) and f.get("type") == "trend-graph":
                yield Bedarf(ids[0], (_zahl(f.get("hours_to_show")) or STUNDEN_VORGABE) / 24, "roh", True, titel, dashboard, link=link)


def aus_dashboard(konfiguration: Any, dashboard: str, url: str) -> Iterator[Bedarf]:
    """Kartenstellen eines Dashboards, je Ansicht mit deren Adresse. Ohne eigenen Pfad zählt HA die Ansichten ab 0."""
    ansichten = konfiguration.get("views") if isinstance(konfiguration, dict) else None
    if not isinstance(ansichten, list):
        yield from aus_konfiguration(konfiguration, dashboard, f"/{quote(url)}")
        return
    for i, ansicht in enumerate(ansichten):
        pfad = (ansicht.get("path") if isinstance(ansicht, dict) else None) or i
        yield from aus_konfiguration(ansicht, dashboard, f"/{quote(url)}/{quote(str(pfad), safe='')}")


def _dashboards(speicher: str) -> list[tuple[str, str, str]]:
    """(Datei, Titel, Adresse) der angelegten Dashboards. Andere lovelace.*-Dateien sind Sicherungen oder Reste gelöschter Dashboards."""
    out = [("lovelace", "Übersicht", "lovelace"), ("lovelace.lovelace", "Übersicht", "lovelace")]
    daten = herkunft.json_lesen(os.path.join(speicher, "lovelace_dashboards")).get("data") or {}
    for d in daten.get("items") or []:
        if d.get("id") and d["id"] != "lovelace":
            out.append((f"lovelace.{d['id']}", str(d.get("title") or d.get("url_path") or d["id"]), str(d.get("url_path") or d["id"])))
    return [(os.path.join(speicher, datei), titel, url) for datei, titel, url in out]


_STAND: dict[str, Any] = {"schluessel": None, "bedarf": ()}


def lies(config: str) -> tuple[Bedarf, ...]:
    """Bedarf aller Dashboards; neu gelesen nur, wenn sich eine der Dateien geändert hat."""
    speicher = os.path.join(config, ".storage")
    dateien = [d for d in _dashboards(speicher) if os.path.isfile(d[0])]
    schluessel = tuple((*d, os.stat(d[0]).st_mtime_ns) for d in dateien)
    if _STAND["schluessel"] != schluessel:
        bedarf: dict[Bedarf, None] = {}
        for pfad, titel, url in dateien:
            daten = herkunft.json_lesen(pfad).get("data") or {}
            bedarf.update(dict.fromkeys(aus_dashboard(daten.get("config"), titel, url)))
        _STAND.update(schluessel=schluessel, bedarf=tuple(bedarf))
    return _STAND["bedarf"]


def reicht_bis(entitaet: dict[str, Any], quelle: str) -> tuple[str, int | None] | None:
    """(Wert, Tage), der für diese Quelle zählt; Tage None = unbegrenzt. None, wenn die Karte unabhängig von den Regeln leer bleibt."""
    werte = entitaet["werte"]
    kurz, lang = werte["kurzzeit"]["tage"], werte["langzeit"]["tage"]
    hat_langzeit = bool(entitaet.get("lts_rows"))
    if quelle == "langzeit":
        return ("langzeit", lang) if hat_langzeit else None
    if quelle == "verlauf" and hat_langzeit and (lang is None or lang > kurz):
        return "langzeit", lang
    return "kurzzeit", kurz


def _passt(entitaet: dict[str, Any], auswahl: tuple[tuple[str, str, str], ...]) -> bool:
    """Trifft eine Template-Auswahl die Entität? Bedingungen auf Zustände wechseln laufend und bleiben außen vor."""
    felder = {"entity_id": entitaet["entity_id"].lower(), "domain": entitaet.get("domain") or "",
              "attributes.device_class": entitaet.get("device_class") or ""}
    for feld, vergleich, wert in auswahl:
        if feld not in felder:
            continue
        try:
            treffer = {"search": re.search, "match": re.match}[vergleich](wert, felder[feld]) if vergleich in ("search", "match") else felder[feld] == wert
        except re.error:
            return False
        if not treffer:
            return False
    return True


def zu_kurz(bedarf: tuple[Bedarf, ...], entitaeten: list[dict[str, Any]]) -> dict[str | None, list[tuple[Bedarf, str, int]]]:
    """{Regel: [(Bedarf, Wert, Tage)]}: Stellen, für die die geltende Regel kürzer hält, als sie brauchen."""
    nach_id = {e["entity_id"].lower(): e for e in entitaeten if e.get("status") == "aktiv" and e.get("werte") and not e.get("nicht_aufgezeichnet")}
    out: dict[str | None, list[tuple[Bedarf, str, int]]] = {}
    einzeln = (b._replace(entity_id=eid, auswahl=()) if b.auswahl else b
               for b in bedarf for eid in ([i for i, e in nach_id.items() if _passt(e, b.auswahl)] if b.auswahl else [b.entity_id]))
    for b in einzeln:
        e = nach_id.get(b.entity_id)
        stand = reicht_bis(e, b.quelle) if e else None
        if e is None or stand is None or stand[1] is None or stand[1] >= b.tage:
            continue
        out.setdefault(e["werte"][stand[0]]["regel"], []).append((b, stand[0], stand[1]))
    return out
