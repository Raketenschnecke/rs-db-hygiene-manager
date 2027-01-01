"""Verlauf, den Helfer sowie Automationen und Skripte aus der Datenbank lesen (liest nur).

Helfer: statistics (max_age), history_stats (start/end/duration) und filter (gleitendes Zeitfenster) lesen States.
Automationen und Skripte: Aktionen recorder.get_statistics und recorder.get_history.

Das App-Image enthält keinen YAML-Parser. Gelesen werden deshalb nur die Blöcke der gesuchten Aktionen und Plattformen, über ihre
Einrückung. Templates werden nicht ausgeführt: Erkannt werden feste Zeiträume (timedelta mit Zahl oder fester Variable) und
Entitätslisten aus festen IDs oder selectattr-Filtern. Alles andere ergibt keinen Hinweis statt eines geratenen.
"""
from __future__ import annotations

import os
import re
from collections.abc import Iterator
from typing import Any
from urllib.parse import quote, urlencode

import herkunft
from kartenbedarf import Bedarf

ENTITAET = re.compile(r"\b[a-z_]+\.[a-z0-9_]+\b")
AKTION = re.compile(r"^\s*(?:- +)*(?:action|service): +['\"]?recorder\.(get_statistics|get_history)\b")
PLATTFORM = re.compile(r"^\s*(?:- +)?platform: +['\"]?(statistics|history_stats|filter)\b")
EINBINDUNG = re.compile(r"^[^#\n]*!include(?:_dir_\w+)? +['\"]?([^\s'\"#]+)", re.M)
SCHLUESSEL = re.compile(r"((?:- +)*)([A-Za-z_][\w ]*):(?: +(.*))?$")
VARIABLE = re.compile(r"^\s*(?:- +)?(\w+): +['\"]?(\d+(?:\.\d+)?)['\"]?\s*$", re.M)
ABZUG = re.compile(r"-\s*timedelta\(([^()]*)\)")
SELECTATTR = re.compile(r"selectattr\(\s*'([\w.]+)'\s*,\s*'(search|match|eq|equalto|==)'\s*,\s*'([^']*)'")
QUELLE = re.compile(r"\bstates\.([a-z_]+)\b(?!\.)")
JE_TAG = {"weeks": 1 / 7, "days": 1, "hours": 24, "minutes": 1440, "seconds": 86400}


def _einzug(zeile: str) -> int:
    return len(zeile) - len(zeile.lstrip(" "))


def _spalte(zeile: str) -> int:
    """Spalte des ersten Schlüssels einer Zeile, Listenstriche nicht mitgezählt."""
    return len(zeile) - len(re.sub(r"^\s*(?:- +)*", "", zeile))


def _wert(teile: list[str]) -> str:
    text = " ".join(t.strip() for t in teile if t.strip())
    if len(text) > 1 and text[0] == text[-1] and text[0] in "'\"":
        text = text[1:-1].replace("''", "'") if text[0] == "'" else text[1:-1].replace('\\"', '"')
    return text


def _block(zeilen: list[str], i: int) -> dict[str, str]:
    """Schlüssel und Werte der YAML-Zuordnung, zu der Zeile i gehört. Verschachteltes bleibt als Text im Wert."""
    spalte = _spalte(zeilen[i])

    def fremd(z: str) -> bool:
        return bool(z.strip()) and (_einzug(z) < spalte or (_einzug(z) == spalte and z.lstrip().startswith("- ")))

    anfang = i
    while _einzug(zeilen[anfang]) == spalte and anfang > 0 and (not zeilen[anfang - 1].strip() or _einzug(zeilen[anfang - 1]) >= spalte
                                                                or _spalte(zeilen[anfang - 1]) == spalte):
        anfang -= 1
    ende = i + 1
    while ende < len(zeilen) and (not fremd(zeilen[ende]) or (zeilen[ende].lstrip().startswith("- ") and _einzug(zeilen[ende]) == spalte)):
        ende += 1
    out: dict[str, list[str]] = {}
    name = ""
    for z in zeilen[anfang:ende]:
        m = SCHLUESSEL.match(z.strip()) if z.strip() and _spalte(z) == spalte and (z is zeilen[anfang] or not z.lstrip().startswith("- ")) else None
        if m:
            name = m.group(2)
            out[name] = [m.group(3) or ""]
        elif name:
            out[name].append(z)
    return {k: _wert(v) if v[0].strip() else "\n".join(v[1:]) for k, v in out.items()}


def _unterblock(text: str) -> dict[str, str]:
    zeilen = [z for z in text.split("\n") if z.strip()]
    return _block(zeilen, 0) if zeilen else {}


def _dauer_tage(wert: Any) -> float | None:
    """Tage einer HA-Dauer: Zuordnung (days, hours …), „HH:MM[:SS]“ oder Sekunden."""
    if isinstance(wert, dict):
        teile = [(k, wert[k]) for k in JE_TAG if isinstance(wert.get(k), (int, float))]
        return sum(v / JE_TAG[k] for k, v in teile) or None
    text = str(wert or "").strip()
    if m := re.fullmatch(r"(\d+):(\d+)(?::(\d+))?", text):
        return (int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3) or 0)) / 86400 or None
    if re.fullmatch(r"\d+", text):
        return int(text) / 86400 or None
    teile = re.findall(r"\b(weeks|days|hours|minutes|seconds): *['\"]?(\d+(?:\.\d+)?)", text)
    return sum(float(v) / JE_TAG[k] for k, v in teile) or None


def beginn_tage(text: str, variablen: dict[str, float]) -> float | None:
    """Wie viele Tage der Startzeitpunkt zurückliegt; None, wenn er nicht fest erkennbar ist."""
    if "timedelta" in text:
        abzuege = ABZUG.findall(text)
        if not abzuege or len(abzuege) != text.count("timedelta"):
            return None
        tage = 0.0
        for argumente in abzuege:
            for a in filter(None, (x.strip() for x in argumente.split(","))):
                einheit, _, wert = (x.strip() for x in a.partition("="))
                zahl = variablen.get(wert) if re.fullmatch(r"[A-Za-z_]\w*", wert) else float(wert) if re.fullmatch(r"\d+(\.\d+)?", wert) else None
                if einheit not in JE_TAG or zahl is None:
                    return None
                tage += zahl / JE_TAG[einheit]
        return tage or None
    if re.search(r"\bday *= *1\b", text):
        return 366 if re.search(r"\bmonth *= *1\b", text) else 31
    if "today_at(" in text or re.search(r"\bhour *= *0\b", text):
        return 1
    return None


def _entitaeten(text: str) -> tuple[list[str], tuple[tuple[str, str, str], ...]]:
    """(feste IDs, Auswahlfilter) einer Entitätsangabe; beides leer, wenn sie nicht erkennbar ist."""
    if "{{" not in text and "{%" not in text:
        return list(dict.fromkeys(ENTITAET.findall(text))), ()
    domains = QUELLE.findall(text)
    if len(domains) == 1 and "reject" not in text:
        filter_ = tuple(("domain", "eq", domains[0]) if f is None else f for f in (None, *SELECTATTR.findall(text)))
        return ([], filter_) if any(f[0] in ("entity_id", "attributes.device_class") for f in filter_) else ([], ())
    if domains:
        return [], ()
    return list(dict.fromkeys(x for q in re.findall(r"'([^']*)'", text) if ENTITAET.fullmatch(x := q))), ()


def _eintrag(zeilen: list[str], i: int) -> tuple[int, int]:
    """Zeilenbereich des obersten Eintrags (Automation, Skript oder Abschnitt), in dem Zeile i steht."""
    a, e = i, i + 1
    while a > 0 and (not zeilen[a].strip() or zeilen[a][0] == " "):
        a -= 1
    while e < len(zeilen) and (not zeilen[e].strip() or zeilen[e][0] == " "):
        e += 1
    return a, e


def _name(zeilen: list[str], a: int, i: int) -> str:
    alias = [(_spalte(z), n) for n, z in enumerate(zeilen[a:i + 1]) if re.match(r"\s*(?:- +)?alias: ", z)]
    if alias:
        oberste = min(s for s, _ in alias)
        z = zeilen[a + max(n for s, n in alias if s == oberste)]
        return _wert([z.split("alias:", 1)[1]])
    return zeilen[a].strip().rstrip(":").removeprefix("- ")


def _editor_link(zeilen: list[str], a: int, datei: str) -> str:
    """Adresse des Editors. Er bearbeitet nur automations.yaml (Einträge mit id) und scripts.yaml."""
    if datei == "automations.yaml" and (kennung := _block(zeilen, a).get("id")):
        return f"/config/automation/edit/{quote(kennung, safe='')}"
    if datei == "scripts.yaml" and (m := re.match(r"['\"]?([a-z0-9_]+)['\"]?:\s*$", zeilen[a])):
        return f"/config/script/edit/{m.group(1)}"
    return ""


def aus_yaml(text: str, datei: str) -> Iterator[Bedarf]:
    """Abfragen und YAML-Helfer einer Konfigurationsdatei."""
    zeilen = ["" if z.lstrip().startswith("#") else z.rstrip() for z in text.split("\n")]
    for i, z in enumerate(zeilen):
        if m := AKTION.match(z):
            schritt = _block(zeilen, i)
            daten = _unterblock(schritt.get("data", ""))
            if schritt.get("enabled") == "false" or not daten:
                continue
            a, e = _eintrag(zeilen, i)
            werte: dict[str, set[float]] = {}
            for name, wert in VARIABLE.findall("\n".join(zeilen[a:e])):
                werte.setdefault(name, set()).add(float(wert))
            tage = beginn_tage(daten.get("start_time", ""), {k: next(iter(v)) for k, v in werte.items() if len(v) == 1})
            ids, auswahl = _entitaeten(daten.get("statistic_ids") or daten.get("entity_id") or "")
            if not tage or not (ids or auswahl):
                continue
            quelle = "roh" if m.group(1) == "get_history" else "kurz" if daten.get("period") == "5minute" else "langzeit"
            for eid in ids or [""]:
                yield Bedarf(eid, tage, quelle, not auswahl, _name(zeilen, a, i), datei, "abfrage", auswahl, _editor_link(zeilen, a, datei))
        elif m := PLATTFORM.match(z):
            b = _block(zeilen, i)
            optionen: dict[str, Any] = dict(b)
            if m.group(1) == "filter":
                optionen = {"filter": "time_simple_moving_average" if "time_simple_moving_average" in b.get("filters", "") else "",
                            "window_size": next(iter(re.findall(r"window_size: *['\"]?(\d+:\d+(?::\d+)?)", b.get("filters", ""))), "")}
            tage = _helfer_tage(m.group(1), optionen)
            eid = b.get("entity_id", "").strip()
            if tage and ENTITAET.fullmatch(eid):
                yield Bedarf(eid, tage, "roh", True, b.get("name") or m.group(1), datei, "helfer")


def _helfer_tage(plattform: str, o: dict[str, Any]) -> float | None:
    if plattform == "statistics":
        return _dauer_tage(o.get("max_age"))
    if plattform == "filter":
        return _dauer_tage(o.get("window_size")) if o.get("filter") == "time_simple_moving_average" else None
    if o.get("start"):
        return beginn_tage(str(o["start"]), {})
    dauer = _dauer_tage(o.get("duration"))
    ende = str(o.get("end") or "")
    if dauer is None:
        return None
    zurueck = beginn_tage(ende, {}) if "timedelta" in ende else 0
    return None if zurueck is None else dauer + zurueck


def _helfer_link(entity_id: str) -> str:
    return "/?" + urlencode({"more-info-entity-id": entity_id, "more-info-view": "settings"}) if entity_id else ""


def aus_eintraegen(eintraege: list[dict[str, Any]], entitaeten: dict[str, str] | None = None) -> Iterator[Bedarf]:
    """In der Oberfläche angelegte Helfer (core.config_entries); entitaeten = {entry_id: Entität des Helfers}."""
    for e in eintraege:
        if e.get("domain") not in ("statistics", "history_stats", "filter") or e.get("disabled_by"):
            continue
        o = e.get("options") or {}
        tage = _helfer_tage(e["domain"], o)
        if tage and isinstance(o.get("entity_id"), str):
            yield Bedarf(o["entity_id"].lower(), tage, "roh", True, str(e.get("title") or o.get("name") or e["domain"]), "", "helfer",
                         link=_helfer_link((entitaeten or {}).get(e.get("entry_id") or "", "")))


def _lies_text(pfad: str) -> str:
    try:
        with open(pfad, encoding="utf-8", errors="ignore") as f:
            return f.read()
    except OSError:
        return ""


def geladene_dateien(config: str) -> list[str]:
    """configuration.yaml und alles, was sie einbindet. Abgelegte Kopien und Reste im Ordner lädt HA nicht."""
    offen, out = [os.path.join(config, "configuration.yaml")], []
    while offen:
        pfad = offen.pop()
        if os.path.isdir(pfad):
            offen += [os.path.join(w, d) for w, _o, dateien in os.walk(pfad) for d in dateien if d.endswith((".yaml", ".yml"))]
        elif os.path.isfile(pfad) and pfad not in out and os.path.basename(pfad) not in herkunft.VERWENDUNG_NIE:
            out.append(pfad)
            offen += [os.path.normpath(os.path.join(os.path.dirname(pfad), x)) for x in EINBINDUNG.findall(_lies_text(pfad))]
    return sorted(out)


_STAND: dict[str, Any] = {"schluessel": None, "bedarf": ()}


def lies(config: str) -> tuple[Bedarf, ...]:
    """Bedarf aller Helfer und Abfragen; ausgewertet nur, wenn sich eine der Dateien geändert hat."""
    eintraege = os.path.join(config, ".storage", "core.config_entries")
    registry = os.path.join(config, ".storage", "core.entity_registry")
    dateien = geladene_dateien(config)
    schluessel = tuple((p, os.stat(p).st_mtime_ns) for p in (*dateien, eintraege, registry) if os.path.isfile(p))
    if _STAND["schluessel"] != schluessel:
        reg = (herkunft.json_lesen(registry).get("data") or {}).get("entities") or []
        helfer = {e["config_entry_id"]: e["entity_id"] for e in reg if e.get("config_entry_id") and not e.get("disabled_by")}
        bedarf = dict.fromkeys(aus_eintraegen((herkunft.json_lesen(eintraege).get("data") or {}).get("entries") or [], helfer))
        for pfad in dateien:
            bedarf.update(dict.fromkeys(aus_yaml(_lies_text(pfad), os.path.relpath(pfad, config).replace(os.sep, "/"))))
        _STAND.update(schluessel=schluessel, bedarf=tuple(bedarf))
    return _STAND["bedarf"]
