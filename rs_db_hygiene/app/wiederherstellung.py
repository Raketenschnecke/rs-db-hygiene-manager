"""Wiederherstellung und Datenumzug: fehlende Stunden der Langzeitstatistik aus einer Quelle in eine vorhandene Entität übernehmen.

Quelle ist die laufende Datenbank (Umzug von einer anderen Entität) oder eine aus einem Backup oder einer Datei geholte (backupquelle.py).
Vorhandene Stunden bleiben unverändert, außer der User lässt sie für eine Entität ausdrücklich ersetzen; dann sichert die App sie vorher.
Die App liest nur; Home Assistant schreibt selbst, über den WebSocket-Befehl recorder/import_statistics. Er überschreibt vorhandene
Stunden und übernähme eine fremde Einheit, deshalb schickt die App nur die gewünschten Stunden und immer die Metadaten des Ziels.
Führt HA für einen Messwert-Sensor noch keine Statistik, legt es sie beim Import an.
Bei Zählern (Strom, Gas, Wasser) passt zaehler.py die Summen an; beginnt die Statistik des Ziels neu, hebt HA zuerst dessen spätere Summen an.
"""
from __future__ import annotations

import asyncio
from datetime import date, datetime, timezone
import difflib
import gzip
import json
import logging
import math
import os
import sqlite3
import time
from typing import Any, Callable, Collection
from urllib.parse import quote

import aiohttp

import analyse
import aufzeichnung
import bericht
import db_pruefung
import zaehler

_LOG = logging.getLogger("wiederherstellung")

STUNDE = 3600
PAKET = 5000            # Stunden je Aufruf: rund 0,6 MB, HA nimmt höchstens 4 MB je Nachricht an
TIMEOUT_S = 60          # Antwort auf einen Aufruf; geschrieben wird erst danach in der Warteschlange des Recorders
WARTEN_S = 900          # So lange darf der Recorder zum Schreiben brauchen (z. B. während eines Repack)
PROTOKOLL_S = 2         # so oft kommt der Stand einer laufenden Übernahme höchstens ins Protokoll
SUCHE_MAX = 50
AEHNLICH = 0.75         # ab dieser Ähnlichkeit (0 bis 1) schlägt die App einen anderen Namen vor
PUNKTE = 400
AUSSCHNITT_MIN = 2 * 86400     # weiter hinein lässt sich die Vorschau nicht zoomen
LUECKE_ANTEIL = .1      # kürzere Lücken der Quelle beschriftet die Vorschau nicht, gemessen am gezeigten Ausschnitt
LAEUFE_MAX = 20         # so viele Übernahmen zeigt die Oberfläche; so lange bleiben auch die gesicherten Werte
SPERRE_ZAEHLER = "Zähler ohne Langzeitdaten: Home Assistant legt sie wenige Minuten nach dem ersten Wert an, danach geht die Übernahme."
SPERRE_GEMISCHT = "Zähler und Messwerte lassen sich nicht mischen: Importquelle und Ziel müssen beide Zähler oder beide Messwerte sein."
SPERRE_ANSCHLUSS = "Der Zähler hat in Home Assistant nach diesem Zeitraum noch keinen eigenen Wert. Warte, bis er etwa fünf Minuten läuft."
SPERRE_WINKEL = "Winkel wie die Windrichtung werden nicht unterstützt: Home Assistant nimmt ihre Gewichtung beim Import nicht an."
SPERRE_OHNE_MITTEL = "Zu dieser Entität gibt es nur Statistik ohne Mittelwerte. Übernehmen lassen sich nur Mittelwerte."
ARITHMETISCH = 1        # mean_type: 0 = ohne Mittelwert, 1 = normaler Mittelwert, 2 = Winkel
FELDER = {False: ("mean", "min", "max"), True: ("state", "sum", "last_reset_ts")}      # was HA beim Import je Stunde annimmt, Messwerte und Zähler


class QuelleFehler(Exception):
    """Quelle nicht nutzbar; der Text erscheint in der Oberfläche."""


class StatistikVeraendert(QuelleFehler):
    """Die Zeile, ab der sich die Summen verschieben sollten, fehlt oder hat inzwischen eine andere Summe."""


class QuelleBeschaedigt(QuelleFehler):
    """Quelle beschädigt; ihre Langzeitdaten lassen sich vielleicht noch retten."""


def oeffne_auszug(pfad: str) -> sqlite3.Connection:
    """Öffnet die aus Backup oder Datei geholte Datenbank; ihr Aufbau kann älter sein als der heutige."""
    con = sqlite3.connect(f"file:{quote(str(pfad))}?mode=ro&immutable=1", uri=True)
    try:
        spalten = _spalten(con, "statistics")
    except sqlite3.DatabaseError as e:
        con.close()
        raise QuelleBeschaedigt("Die Datenbank ist beschädigt.") from e
    if not {"metadata_id", "start_ts", "mean"} <= spalten:
        con.close()
        raise QuelleFehler("Die Datenbank hat einen zu alten Aufbau. Lesbar sind Datenbanken ab Home Assistant 2023.3.")
    return con


def _spalten(con: sqlite3.Connection, tabelle: str) -> set[str]:
    return {z[1] for z in con.execute(f"PRAGMA table_info({tabelle})")}


def _meta(con: sqlite3.Connection, statistic_id: str) -> dict[str, Any] | None:
    """Einheit und Art der Statistik; mean_type gibt es erst in neueren Datenbanken, davor nur has_mean."""
    art = "mean_type" if "mean_type" in _spalten(con, "statistics_meta") else "has_mean"
    z = con.execute(f"SELECT id, unit_of_measurement, has_sum, {art} FROM statistics_meta WHERE statistic_id = ? AND source = 'recorder'",
                    (statistic_id,)).fetchone()
    return z and {"id": z[0], "einheit": z[1], "zaehler": bool(z[2]), "mittelwertart": int(z[3] or 0)}


def _ziel_meta(con: sqlite3.Connection, ziel: str, ha: dict[str, Any] | None) -> dict[str, Any] | None:
    """Wie _meta(); führt HA für einen Messwert-Sensor noch keine Statistik, dann die, die es beim Import anlegt (id None, also keine Stunden)."""
    z = _meta(con, ziel)
    if z is None and ha and ziel.startswith("sensor.") and ha.get("state_class") == "measurement":
        return {"id": None, "einheit": ha.get("einheit"), "zaehler": False, "mittelwertart": ARITHMETISCH}
    return z


def hat_statistik(con: sqlite3.Connection, entity_id: str) -> bool:
    return _meta(con, entity_id) is not None


def _bestand(con: sqlite3.Connection, meta_id: int | None, von: float, bis: float, ist_zaehler: bool = False) -> dict[int, tuple[float | None, ...]]:
    """{Beginn: Werte wie in FELDER} aller Zeilen des Zeitraums, auch solcher ohne Werte"""
    return {int(t): tuple(w) for t, *w in con.execute(
        f"SELECT start_ts, {', '.join(FELDER[ist_zaehler])} FROM statistics WHERE metadata_id = ? AND start_ts BETWEEN ? AND ?", (meta_id, von, bis))}


def _stunden(con: sqlite3.Connection, meta_id: int | None) -> list[int]:
    return [int(t) for (t,) in con.execute("SELECT start_ts FROM statistics WHERE metadata_id = ? AND start_ts IS NOT NULL ORDER BY start_ts", (meta_id,))]


def _werte(con: sqlite3.Connection, meta_id: int | None, von: float, bis: float) -> list[list[float | None]]:
    """Übernehmbare Stunden [Beginn, Mittel, Minimum, Maximum] von `von` bis `bis` (Beginn der letzten Stunde)."""
    return [list(z) for z in con.execute(
        "SELECT start_ts, mean, min, max FROM statistics WHERE metadata_id = ? AND start_ts BETWEEN ? AND ? ORDER BY start_ts",
        (meta_id, von, bis)) if z[1] is not None and z[0] % STUNDE == 0 and all(v is None or math.isfinite(v) for v in z)]


def _zaehlerzeilen(con: sqlite3.Connection, meta_id: int | None) -> list[zaehler.Zeile]:
    """Alle Stunden mit Zählerstand und Summe."""
    return [(int(t), stand, summe, reset) for t, stand, summe, reset in con.execute(
        "SELECT start_ts, state, sum, last_reset_ts FROM statistics WHERE metadata_id = ? AND start_ts IS NOT NULL ORDER BY start_ts", (meta_id,))
        if stand is not None and summe is not None and t % STUNDE == 0 and math.isfinite(stand) and math.isfinite(summe)]


def _zaehlerplan(q: list[zaehler.Zeile], z_con: sqlite3.Connection, ziel_id: int, wahl: set[int], gleich: bool,
                 ersetzt: Collection[int] = ()) -> tuple[list[zaehler.Zeile], zaehler.Plan]:
    """Vorhandene Stunden des Ziels und wie sich die gewählten der Quelle einreihen."""
    zeilen = _zaehlerzeilen(z_con, ziel_id)
    ab = zeilen[-1][0] + STUNDE if zeilen else 0
    danach = z_con.execute("SELECT start_ts, state, sum, last_reset_ts FROM statistics_short_term WHERE metadata_id = ? AND start_ts >= ? "
                           "AND state IS NOT NULL AND sum IS NOT NULL ORDER BY start_ts LIMIT 1", (ziel_id, ab)).fetchone()
    return zeilen, zaehler.plane(q, zeilen, danach and (int(danach[0]), *danach[1:]), wahl, gleich, ersetzt)


def einheit_gleich(a: str | None, b: str | None) -> bool:
    """Gleiche Einheit? Das Mikro-Zeichen gibt es zweimal in Unicode, ältere Statistiken nutzen die andere Form."""
    return (a or "").replace("\u00b5", "\u03bc") == (b or "").replace("\u00b5", "\u03bc")


def _spanne(meta: dict[str, Any] | None, stunden: list[int]) -> dict[str, Any] | None:
    if not stunden:
        return None
    return {"von": stunden[0], "bis": stunden[-1], "stunden": len(stunden), "einheit": meta["einheit"]}


def _art_sperre(meta: dict[str, Any]) -> str | None:
    """Warum sich diese Art Statistik nicht übernehmen lässt."""
    if meta["zaehler"] or meta["mittelwertart"] == ARITHMETISCH:
        return None
    return SPERRE_WINKEL if meta["mittelwertart"] else SPERRE_OHNE_MITTEL


def _ohne_statistik(ziel: str, ha: dict[str, Any], aufgezeichnet: bool) -> str | None:
    """Warum HA für diese Entität auch nach einem Import keine Langzeitdaten führen würde. None: Messwert-Sensor, HA legt sie beim Import an."""
    if ha.get("deaktiviert"):
        return "Die Entität ist in Home Assistant deaktiviert und hat keine Langzeitdaten. Aktiviere sie zuerst."
    klasse, zustand = ha.get("state_class"), ha.get("zustand")
    if not ziel.startswith("sensor.") or (zustand is not None and not klasse):
        if not aufgezeichnet:
            return ("Für diese Entität führt Home Assistant keine Langzeitdaten, das gibt es nur bei Sensoren mit Messwerten (Attribut state_class). "
                    "Außerdem ist sie von der Aufzeichnung ausgeschlossen.")
        return "Für diese Entität führt Home Assistant keine Langzeitdaten, das gibt es nur bei Sensoren mit Messwerten (Attribut state_class)."
    if klasse == "measurement_angle":
        return SPERRE_WINKEL
    if not aufgezeichnet:
        return "Die Entität ist von der Aufzeichnung ausgeschlossen. Deshalb führt Home Assistant keine Langzeitdaten für sie."
    if klasse in ("total", "total_increasing"):
        return SPERRE_ZAEHLER
    if zustand is None:
        return "Die Entität hat gerade keinen Zustand und keine Langzeitdaten. Deshalb ist ihre Einheit nicht bekannt."
    return None


def ziel_sperre(ziel: str, z: dict[str, Any] | None, ha: dict[str, Any] | None, aufgezeichnet: bool = True) -> str | None:
    """Warum für dieses Ziel keine Quelle passen kann, egal welche. ha: Stand der Entität in HA, None = gibt es dort nicht."""
    if ha is None:
        return "Diese Entität gibt es in Home Assistant nicht. Lege sie zuerst wieder an, dann lassen sich ihre Daten übernehmen."
    return _ohne_statistik(ziel, ha, aufgezeichnet) if z is None else _art_sperre(z)


def _kennt(con: sqlite3.Connection, entity_id: str) -> bool:
    """Hat die Datenbank zu dieser Entität wenigstens einzelne Zustände?"""
    return bool(_spalten(con, "states_meta")) and con.execute("SELECT 1 FROM states_meta WHERE entity_id = ?", (entity_id,)).fetchone() is not None


def _sperre(q: dict[str, Any] | None, z: dict[str, Any] | None, ziel_grund: str | None, bekannt: bool) -> str | None:
    """Erster Grund, der die Übernahme ausschließt. HA prüft das beim Import nicht und übernähme sogar die fremde Einheit."""
    if ziel_grund:
        return ziel_grund
    if q is None:
        return ("Die Importquelle kennt diese Entität, hat aber keine Stundenwerte von ihr." if bekannt
                else "Diese Entität kommt in der Importquelle nicht vor.")
    if grund := _art_sperre(q):
        return grund
    if q["zaehler"] != z["zaehler"]:
        return SPERRE_GEMISCHT
    if not einheit_gleich(q["einheit"], z["einheit"]):
        return f"Die Einheiten passen nicht zusammen: Importquelle {q['einheit'] or 'ohne'}, Ziel {z['einheit'] or 'ohne'}."
    return None


def ziele(con: sqlite3.Connection, ids: list[str], in_ha: dict[str, dict[str, Any]], ausgeschlossen: Collection[str] = ()) -> dict[str, str | None]:
    """{Entität: Grund, warum sie als Ziel ausscheidet, oder None}. ausgeschlossen: zeichnet der Recorder nicht auf."""
    return {i: ziel_sperre(i, _meta(con, i), in_ha.get(i), i not in ausgeschlossen) for i in ids}


def _aehnlich(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()


def _passende(q_con: sqlite3.Connection, z: dict[str, Any], text: str = "") -> list[tuple[int, str]]:
    """[(id, statistic_id)] der Quelle, die zum Ziel passen: beide Zähler oder beide normale Mittelwerte, gleiche Einheit."""
    art = "mean_type" if "mean_type" in _spalten(q_con, "statistics_meta") else "has_mean"
    return [(mid, sid) for mid, sid, e in q_con.execute(
        f"SELECT id, statistic_id, unit_of_measurement FROM statistics_meta WHERE source = 'recorder' AND COALESCE(has_sum, 0) = ? "
        f"AND (has_sum = 1 OR {art} = ?) AND instr(statistic_id, ?) > 0", (int(z["zaehler"]), ARITHMETISCH, text)) if einheit_gleich(e, z["einheit"])]


def _zeitraum(con: sqlite3.Connection, meta_id: int) -> tuple[float | None, float | None]:
    return tuple(con.execute(f"SELECT {f}(start_ts) FROM statistics WHERE metadata_id = ?", (meta_id,)).fetchone()[0] for f in ("MIN", "MAX"))


def quellen(q_con: sqlite3.Connection, z_con: sqlite3.Connection, ziel: str, text: str, klassen: dict[str, str], selbst: bool,
            ha: dict[str, Any] | None = None) -> dict[str, Any]:
    """Vorschläge für „Daten von“, beste zuerst, höchstens SUCHE_MAX. selbst: Das Ziel darf seine eigene Quelle sein (Backup).
    ha: Stand des Ziels in HA, nur nötig, wenn es noch keine Statistik hat."""
    z, text = _ziel_meta(z_con, ziel, ha), text.strip().lower()
    if z is None:
        return {"treffer": [], "mehr": False, "einheit": None}
    klasse = klassen.get(ziel)

    def rang(kandidat: tuple[int, str]) -> tuple[Any, ...]:
        sid = kandidat[1]
        name = sid.partition(".")[2]
        stelle = 0 if sid.startswith(text) or name.startswith(text) else 1 if f"_{text}" in name else 2
        return sid != ziel, stelle, bool(klasse and klassen.get(sid)) and klassen[sid] != klasse, -_aehnlich(ziel, sid), sid

    treffer: list[dict[str, Any]] = []
    for mid, sid in sorted((k for k in _passende(q_con, z, text) if selbst or k[1] != ziel), key=rang):
        von, bis = _zeitraum(q_con, mid)
        if von is None:
            continue
        if len(treffer) == SUCHE_MAX:
            return {"treffer": treffer, "mehr": True, "einheit": z["einheit"]}
        treffer.append({"entity_id": sid, "von": von, "bis": bis})
    return {"treffer": treffer, "mehr": False, "einheit": z["einheit"]}


def aehnliche(q_con: sqlite3.Connection, z_con: sqlite3.Connection, ziel: str, ha: dict[str, Any] | None = None) -> list[str]:
    """Bis zu drei ähnlich heißende Entitäten der Quelle, falls das Ziel dort unter anderem Namen steht."""
    z = _ziel_meta(z_con, ziel, ha)
    nah = sorted(((_aehnlich(ziel, sid), sid, mid) for mid, sid in _passende(q_con, z)), reverse=True) if z else []
    return [sid for wert, sid, mid in nah[:10] if wert >= AEHNLICH and _zeitraum(q_con, mid)[0] is not None][:3]


def vergleiche(q_con: sqlite3.Connection, z_con: sqlite3.Connection, paar: dict[str, Any], ha: dict[str, Any] | None, grenze_ts: float | None,
               klassen: dict[str, str], jetzt: float, aufgezeichnet: bool = True) -> dict[str, Any]:
    """Was die Quelle für das Ziel hat, was davon fehlt und was dagegen spricht.

    paar: {ziel, quelle, von?, bis?, ersetzen?}. ha: Stand des Ziels in HA, None = gibt es dort nicht. grenze_ts: ältere Stunden löscht die geltende Regel beim nächsten Löschlauf wieder. Übernommen werden sie trotzdem, zu_alt zählt sie.
    rahmen: erste und letzte Stunde, die sich aus der Quelle überhaupt übernehmen lässt, unabhängig vom gewählten Zeitraum."""
    ziel, quelle = paar["ziel"], paar["quelle"]
    q, vorhanden = _meta(q_con, quelle), _meta(z_con, ziel)
    z = _ziel_meta(z_con, ziel, ha)
    qs, zs = _stunden(q_con, q["id"]) if q else [], _stunden(z_con, z["id"]) if z else []
    erg = {"ziel": ziel, "quelle": quelle, "q": _spanne(q, qs), "z": _spanne(z, zs), "fehlend": 0, "von": None, "bis": None, "zu_alt": 0,
           "parallel": 0, "ersetzt": 0, "rahmen": None, "klassen": None,
           "zaehler": bool(z and z["zaehler"]), "angehoben": 0,
           "sperre": _sperre(q if qs else None, z, ziel_sperre(ziel, vorhanden, ha, aufgezeichnet), q is not None or _kennt(q_con, quelle))}
    if erg["sperre"]:
        return erg
    da, spaet = set(zs), jetzt - 2 * STUNDE           # die letzten beiden Stunden schreibt HA selbst
    zeilen = _zaehlerzeilen(q_con, q["id"]) if z["zaehler"] else []
    alle = [w[0] for w in zeilen if w[0] <= spaet] if z["zaehler"] else [int(w[0]) for w in _werte(q_con, q["id"], 0, spaet)]
    von, bis = paar.get("von") or 0, paar.get("bis") or spaet
    wahl = [t for t in alle if von <= t <= bis]
    neu = [t for t in wahl if t not in da]
    ersetzt = [t for t in wahl if t in da] if paar.get("ersetzen") else []
    if z["zaehler"] and (neu or ersetzt):
        _, plan = _zaehlerplan(zeilen, z_con, z["id"], {*neu, *ersetzt}, ziel == quelle, set(ersetzt))
        geht = {w[0] for w in plan.neu}
        neu, ersetzt = [t for t in neu if t in geht], [t for t in ersetzt if t in geht]
        erg["angehoben"] = math.fsum(betrag for _, betrag in plan.anheben)
        if not geht:
            erg.update(sperre=SPERRE_ANSCHLUSS, rahmen=[alle[0], alle[-1]])
            return erg
    erg.update(fehlend=len(neu), zu_alt=sum(t < (grenze_ts or 0) for t in neu + ersetzt), parallel=len(da.intersection(qs)), ersetzt=len(ersetzt))
    if alle:
        erg["rahmen"] = [alle[0], alle[-1]]
    if neu or ersetzt:
        erg.update(von=min(neu[:1] + ersetzt[:1]), bis=max(neu[-1:] + ersetzt[-1:]))
    elif not alle:
        erg["sperre"] = ("Die Importquelle hat nur Werte der letzten beiden Stunden. Diese schreibt Home Assistant noch selbst." if qs[0] > spaet
                         else "Die Stunden der Importquelle enthalten keine Zählerstände, die sich übernehmen lassen." if z["zaehler"]
                         else "Die Stunden der Importquelle enthalten keine Mittelwerte, die sich übernehmen lassen.")
    elif not wahl:
        erg["sperre"] = "Die Importquelle hat in diesem Zeitraum keine Werte."
    else:
        erg["vollstaendig"] = True
        erg["sperre"] = ("In diesem Zeitraum fehlt nichts." if paar.get("von") or paar.get("bis") else "Es fehlt nichts: Alle Stunden der Importquelle sind schon vorhanden.")
    kq, kz = klassen.get(quelle), klassen.get(ziel)
    if kq and kz and kq != kz:
        erg["klassen"] = [kq, kz]
    return erg


def _mittel(werte: list[list[float | None]]) -> float | None:
    return round(sum(w[1] for w in werte) / len(werte), 4) if werte else None


def _gesamt(werte: list[list[float | None]]) -> float | None:
    return round(math.fsum(w[1] for w in werte), 4) if werte else None


def _verbrauch(q_con: sqlite3.Connection, z_con: sqlite3.Connection, erg: dict[str, Any], quelle_id: int, ziel_id: int,
               da: set[int]) -> tuple[list[list[float | None]], list[list[float | None]], list[int]]:
    """Für die Vorschau eines Zählers: [Beginn, Verbrauch] der vorhandenen und der neuen Stunden, wie HA sie nach der Übernahme zeigt, und die Stunden der Quelle."""
    q = _zaehlerzeilen(q_con, quelle_id)
    wahl = {w[0] for w in q if erg["von"] <= w[0] <= erg["bis"] and (erg["ersetzt"] or w[0] not in da)} if erg["von"] else set()
    zeilen, plan = _zaehlerplan(q, z_con, ziel_id, wahl, erg["ziel"] == erg["quelle"], wahl & da)
    menge, neue = zaehler.verbrauch(zeilen, plan), {w[0] for w in plan.neu}
    bisher = [[t, m] for t, m in zaehler.verbrauch(zeilen).items() if t in neue]
    return sorted([[t, m] for t, m in menge.items() if t not in neue] + bisher), [[t, m] for t, m in menge.items() if t in neue], [w[0] for w in q if w[0] <= erg["rahmen"][1]]


def vorschau(q_con: sqlite3.Connection, z_con: sqlite3.Connection, erg: dict[str, Any],
             ausschnitt: tuple[float, float] | None = None) -> dict[str, Any]:
    """Drei Reihen für das Diagramm, je Zeitfenster gemittelt: bleibende (alt), zu übernehmende (neu) und zu ersetzende Werte (weg).
    Dazu die Mittelwerte 24 h vor und nach der Nahtstelle, damit ein Versatz zwischen altem und neuem Sensor auffällt.
    Bei Zählern steht statt des Mittelwerts der Verbrauch je Zeitfenster.
    Die Zeitachse umfasst immer alles, was die Quelle hergibt, damit sie beim Verschieben des Zeitraums stehen bleibt.
    ausschnitt: (von, bis) beim Hineinzoomen; dann feinere Zeitfenster und zusätzlich dieselben Reihen grob über den ganzen Verlauf."""
    q = _meta(q_con, erg["quelle"])
    z = _meta(z_con, erg["ziel"]) or {"id": None, "einheit": q["einheit"]}
    da = set(_stunden(z_con, z["id"]))
    if erg["zaehler"]:
        bestand, neu, stunden_q = _verbrauch(q_con, z_con, erg, q["id"], z["id"], da)
    else:
        bestand = _werte(z_con, z["id"], 0, time.time())
        neu = [w for w in _werte(q_con, q["id"], erg["von"], erg["bis"]) if erg["ersetzt"] or w[0] not in da] if erg["von"] else []
        stunden_q = [w[0] for w in _werte(q_con, q["id"], *erg["rahmen"])]
    ersetzt = {w[0] for w in neu} & da
    alt, weg = [w for w in bestand if w[0] not in ersetzt], [w for w in bestand if w[0] in ersetzt]
    alle = [w[0] for w in bestand[:1] + bestand[-1:]] + erg["rahmen"]
    gesamt = (min(alle), max(alle) + STUNDE)
    von, bis = gesamt
    if ausschnitt:
        von = max(gesamt[0], min(ausschnitt[0], gesamt[1] - AUSSCHNITT_MIN))
        bis = min(gesamt[1], max(ausschnitt[1], von + AUSSCHNITT_MIN))
    beginn = datetime.fromtimestamp(gesamt[0]).replace(hour=0, minute=0)       # die Zeitfenster liegen in jedem Ausschnitt gleich

    def fenster_fuer(dauer: float) -> int:
        stunden = max(1, math.ceil(dauer / PUNKTE / STUNDE))
        return (stunden if stunden <= 6 else math.ceil(stunden / 24) * 24) * STUNDE      # ganze Tage, sonst zackt der Tagesgang

    def nummer(zeit: float, fenster: int) -> int:
        """Zeitfenster ab Mitternacht Ortszeit, auch über die Zeitumstellung: Der Zeitraum beginnt und endet um Mitternacht, und ein
        Fenster aus wenigen Stunden läge wegen des Tagesgangs weit neben der Linie."""
        if fenster < 86400:
            return int((zeit - beginn.timestamp()) // fenster)
        return (date.fromtimestamp(zeit) - beginn.date()).days // (fenster // 86400)

    def reihe(werte: list[list[float | None]], fenster: int) -> list[list[float]]:
        je: dict[int, list[float]] = {}
        for w in werte:
            je.setdefault(nummer(w[0], fenster), []).append(w[1])
        return [[round(beginn.timestamp() + (f + .5) * fenster), round(sum(v) / (1 if erg["zaehler"] else len(v)), 4)] for f, v in sorted(je.items())]

    fenster = fenster_fuer(bis - von)

    def sichtbar(werte: list[list[float | None]]) -> list[list[float]]:
        """Beim Ausschnitt mit zwei Zeitfenstern Rand, damit die Linien bis zur Kante reichen."""
        return reihe([w for w in werte if von - 2 * fenster <= w[0] <= bis + 2 * fenster] if ausschnitt else werte, fenster)

    ganz = fenster_fuer(gesamt[1] - gesamt[0])
    danach = [w for w in alt if neu and w[0] > neu[-1][0]]
    kennwert = _gesamt if erg["zaehler"] else _mittel
    naht = None
    if danach and danach[0][0] - neu[-1][0] <= 7 * 86400:      # weit auseinander sagt der Vergleich nichts
        naht = {"zeit": danach[0][0], "vorher": kennwert([w for w in neu if w[0] > neu[-1][0] - 86400]),
                "nachher": kennwert([w for w in danach if w[0] < danach[0][0] + 86400])}
    luecken = [[a + STUNDE, b] for a, b in zip(stunden_q, stunden_q[1:]) if b - a - STUNDE >= (bis - von) * LUECKE_ANTEIL]
    return {"einheit": z["einheit"], "zaehler": erg["zaehler"], "luecken": luecken, "von": von, "bis": bis, "gesamt": list(gesamt), "fenster": fenster,
            "alt": sichtbar(alt), "neu": sichtbar(neu), "weg": sichtbar(weg), "naht": naht,
            "uebersicht": reihe(sorted(alt + neu), ganz) if ausschnitt else None,
            "grob": {"fenster": ganz, "alt": reihe(alt, ganz), "neu": reihe(neu, ganz), "weg": reihe(weg, ganz)} if ausschnitt else None}


def _feld(name: str, wert: float) -> tuple[str, Any]:
    return ("last_reset", _zeitpunkt(wert)) if name == "last_reset_ts" else (name, wert)


def _zeitpunkt(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()


async def importiere(ws: Any, token: str, ziel: str, einheit: str | None, werte: list[list[float | None]], ist_zaehler: bool = False,
                     anheben: tuple[int, float] | None = None) -> None:
    """Übergibt Stunden an HA, vorhandene überschreibt es dabei. Die Metadaten des Ziels kommen frisch von HA und gehen unverändert zurück.
    anheben: (ab, Betrag) erhöht stattdessen alle Summen des Zählers ab diesem Zeitpunkt, Stunden und 5-Minuten-Werte gemeinsam."""
    async def befehl(nr: int, art: str, **daten: Any) -> Any:
        await ws.send_json({"id": nr, "type": art, **daten})
        antwort = await ws.receive_json()
        if not antwort["success"]:
            raise QuelleFehler(f"Home Assistant hat die Übernahme abgelehnt: {antwort['error']['message']}")
        return antwort["result"]

    await aufzeichnung.melde_an(ws, token)
    meta = next((m for m in await befehl(1, "recorder/get_statistics_metadata", statistic_ids=[ziel]) if m["statistic_id"] == ziel), None)
    if (meta is None or meta["source"] != "recorder" or bool(meta["has_sum"]) != ist_zaehler
            or not (ist_zaehler or meta["mean_type"] == ARITHMETISCH)
            or not einheit_gleich(meta["statistics_unit_of_measurement"], einheit)):
        raise QuelleFehler(f"Die Statistik von {ziel} hat sich seit der Prüfung geändert. Bitte neu prüfen.")
    if anheben:
        await befehl(2, "recorder/adjust_sum_statistics", statistic_id=ziel, start_time=_zeitpunkt(anheben[0]), adjustment=anheben[1],
                     adjustment_unit_of_measurement=meta["statistics_unit_of_measurement"])
        return
    await befehl(2, "recorder/import_statistics",
                 metadata={**{k: meta[k] for k in ("statistic_id", "source", "name", "has_sum", "mean_type", "unit_class")},
                           "unit_of_measurement": meta["statistics_unit_of_measurement"]},
                 stats=[{"start": _zeitpunkt(w[0]), **dict(_feld(k, v) for k, v in zip(FELDER[ist_zaehler], w[1:], strict=True) if v is not None)}
                        for w in werte])


def rufe_import(token: str, ziel: str, einheit: str | None, werte: list[list[float | None]], ist_zaehler: bool = False,
                anheben: tuple[int, float] | None = None) -> None:
    """Ein Aufruf an HA. Läuft in einem Arbeitsthread ohne Event-Loop."""
    async def rufe() -> None:
        async with asyncio.timeout(TIMEOUT_S), aiohttp.ClientSession() as sitzung, sitzung.ws_connect(aufzeichnung.URL) as ws:
            await importiere(ws, token, ziel, einheit, werte, ist_zaehler, anheben)
    asyncio.run(rufe())


def lade(pfad: str) -> dict[str, Any]:
    """Zuletzt gelesenes Backup und Protokoll der Übernahmen."""
    if not os.path.exists(pfad):
        return {"ordner": None, "datei": None, "laeufe": []}
    with open(pfad, encoding="utf-8") as f:
        return json.load(f)


def laeufe(stand: dict[str, Any], aktuell: float | None = None) -> list[dict[str, Any]]:
    """Die letzten Übernahmen für die Oberfläche. aktuell: Beginn der laufenden; jede andere ohne Ende hat ein Neustart der App unterbrochen."""
    return [{**lauf, "status": "unterbrochen"} if lauf["status"] == "läuft" and lauf["start"] != aktuell else lauf for lauf in stand["laeufe"][:LAEUFE_MAX]]


def _gleiche_summe(a: float | None, b: float) -> bool:
    return a is not None and math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-6)


def _lies_sicherung(ordner: str, name: str) -> dict[str, Any]:
    with gzip.open(os.path.join(ordner, name), "rt", encoding="utf-8") as f:
        return json.load(f)


def _schreibe_sicherung(ordner: str, name: str, daten: dict[str, Any]) -> None:
    os.makedirs(ordner, exist_ok=True)
    pfad = os.path.join(ordner, name)
    with open(pfad + ".teil", "wb") as roh:
        with gzip.open(roh, "wt", encoding="utf-8") as f:
            json.dump(daten, f)
        roh.flush()
        os.fsync(roh.fileno())
    os.replace(pfad + ".teil", pfad)


class _Schreiber:
    """Übergibt Stunden paketweise an HA und wartet, bis sie in der Datenbank stehen. Läuft als Job der App."""

    def __init__(self, db_pfad: str, protokoll: str, sicherungen: str, token: str, geplant: int, pruefe_db: Callable[[Callable[[], bool]], None],
                 dienst: Callable[..., None]) -> None:
        self.db, self.protokoll, self.sicherungen, self.token, self.pruefe_db, self.dienst = db_pfad, protokoll, sicherungen, token, pruefe_db, dienst
        self.abbruch = False
        self.fortschritt = {"stunden": 0, "geplant": geplant, "aktuell": ""}

    def _pruefe(self) -> None:
        self.fortschritt["aktuell"] = "Datenbankdatei wird auf Schäden geprüft"
        self.pruefe_db(lambda: self.abbruch)

    def _bestand(self, ziel: str, von: float, bis: float, ist_zaehler: bool = False) -> dict[int, tuple[float | None, ...]]:
        con = analyse.oeffne_ha_db(self.db)
        try:
            return _bestand(con, (_meta(con, ziel) or {"id": None})["id"], von, bis, ist_zaehler)
        finally:
            con.close()

    def _summe(self, ziel: str, tabelle: str, ab: int) -> float | None:
        con = analyse.oeffne_ha_db(self.db)
        try:
            z = con.execute(f"SELECT sum FROM {tabelle} WHERE metadata_id = ? AND start_ts = ?", (_meta(con, ziel)["id"], ab)).fetchone()
            return z and z[0]
        finally:
            con.close()

    def _hebe_an(self, ziel: str, einheit: str | None, ab: int, betrag: float) -> None:
        """Verschiebt alle Summen ab diesem Zeitpunkt. HA addiert und bestätigt nur die Annahme, deshalb wird gewartet, bis die neue Summe dasteht."""
        tabelle, vorher = self._anker(ziel, ab)
        self.dienst(self.token, ziel, einheit, [], True, (ab, betrag))
        ende = time.monotonic() + WARTEN_S
        while not _gleiche_summe(self._summe(ziel, tabelle, ab), vorher + betrag):
            if time.monotonic() > ende:
                raise QuelleFehler(f"Home Assistant hat die Summen von {ziel} noch nicht angepasst. Bitte einige Minuten warten und neu prüfen.")
            time.sleep(.05)

    def _anker(self, ziel: str, ab: int) -> tuple[str, float]:
        """Tabelle und Summe der Zeile, ab der sich die Summen verschieben."""
        for tabelle in ("statistics", "statistics_short_term"):
            if (summe := self._summe(ziel, tabelle, ab)) is not None:
                return tabelle, summe
        raise StatistikVeraendert(f"Die Statistik von {ziel} hat sich seit der Prüfung geändert. Bitte neu prüfen.")

    def _plan_festhalten(self, ziel: str, plan: zaehler.Plan) -> dict[str, Any]:
        """Beim Ersetzen lässt sich der Plan nach einem Absturz nicht neu berechnen. Er kommt deshalb vor dem ersten Schreiben in die Sicherung."""
        return {"neu": plan.neu, "anheben": [[ab, betrag, self._anker(ziel, ab)[1]] for ab, betrag in plan.anheben]}

    def _fuehre_plan_aus(self, ziel: str, einheit: str | None, plan: dict[str, Any]) -> None:
        """Führt einen festgehaltenen Plan aus oder zu Ende. Jede Verschiebung geschieht nur einmal, das zeigt die Summe an ihrer Ankerzeile."""
        hub = 0.0
        for ab, betrag, vorher in plan["anheben"]:
            summe = self._anker(ziel, ab)[1]
            if _gleiche_summe(summe, vorher + hub):
                self._hebe_an(ziel, einheit, ab, betrag)
            elif not _gleiche_summe(summe, vorher + hub + betrag):
                raise StatistikVeraendert(f"Die Statistik von {ziel} hat sich seit der Prüfung geändert. Bitte neu prüfen.")
            hub += betrag
        for i in range(0, len(plan["neu"]), PAKET):
            self._schreibe(ziel, einheit, [list(w) for w in plan["neu"][i:i + PAKET]], True)

    def _schliesse_ab(self, ziel: str) -> None:
        """Führt ein durch Absturz oder Fehler unterbrochenes Ersetzen dieses Zählers zu Ende, bevor neu gerechnet wird."""
        stand = lade(self.protokoll)
        for lauf in stand["laeufe"][:LAEUFE_MAX]:
            for p in lauf["paare"]:
                if p["ziel"] != ziel or not p.get("sicherung") or p.get("zurueck") or p.get("aufgegeben"):
                    continue
                daten = _lies_sicherung(self.sicherungen, p["sicherung"])
                merkmal = "zurueck" if "zurueck_plan" in daten else "geprueft"
                if "plan" not in daten or p.get(merkmal):
                    continue
                try:
                    self._fuehre_plan_aus(ziel, daten["einheit"], daten.get("zurueck_plan") or daten["plan"])
                except StatistikVeraendert:
                    _LOG.warning("Unterbrochenes Ersetzen bei %s lässt sich nicht fortsetzen, die Statistik hat sich seither geändert", ziel)
                    p["aufgegeben"] = True
                else:
                    p[merkmal] = time.time() if merkmal == "zurueck" else True
                    p.update(ersetzt=len(daten["werte"]), ergaenzt=len(daten["plan"]["neu"]) - len(daten["werte"]))
                bericht.schreibe_json(self.protokoll, stand)

    def _schreibe(self, ziel: str, einheit: str | None, werte: list[list[float | None]], ist_zaehler: bool = False) -> None:
        """Ein Paket. HA bestätigt nur die Annahme, deshalb wird gewartet, bis genau diese Werte in der Datenbank stehen."""
        if not werte:
            return
        self.dienst(self.token, ziel, einheit, werte, *([True] if ist_zaehler else []))
        ende, pause = time.monotonic() + WARTEN_S, .02
        soll = {int(w[0]): tuple(w[1:]) for w in werte}
        while True:
            ist = self._bestand(ziel, werte[0][0], werte[-1][0], ist_zaehler)
            if not (fehlt := sum(ist.get(t) != w for t, w in soll.items())):
                break
            if time.monotonic() > ende:
                raise QuelleFehler(f"Nach der Übernahme fehlen bei {ziel} noch {fehlt} Stunden. Bitte die Übernahme wiederholen.")
            time.sleep(pause)
            pause = min(.5, pause * 2)      # wenige Stunden stehen sofort da, bei vielen Entitäten zählt jede Wartezeit
        self.fortschritt["stunden"] += len(werte)


class Uebernahme(_Schreiber):
    """Übernimmt geprüfte Paare und liest danach in der Datenbank nach. Ein abgebrochener Lauf lässt sich gefahrlos wiederholen."""

    def __init__(self, paare: list[dict[str, Any]], oeffne_quelle: Callable[[], sqlite3.Connection], db_pfad: str, protokoll: str, sicherungen: str, token: str,
                 herkunft: dict[str, Any], pruefe_db: Callable[[Callable[[], bool]], None], dienst: Callable[..., None] = rufe_import) -> None:
        super().__init__(db_pfad, protokoll, sicherungen, token, sum(p["fehlend"] + p["ersetzt"] for p in paare), pruefe_db, dienst)
        self.paare, self.oeffne_quelle = paare, oeffne_quelle
        self.lauf = {"start": time.time(), "ende": None, "status": "läuft", "fehler": None, **herkunft,
                     "paare": [{"ziel": p["ziel"], "quelle": p["quelle"], "von": p["von"], "bis": p["bis"], "geplant": p["fehlend"] + p["ersetzt"],
                                "ergaenzt": 0, "ersetzt": 0, "geprueft": False} for p in paare]}
        self.gespeichert = -math.inf

    def _speichere(self) -> None:
        """Stand des Laufs ins Protokoll; nach einem Absturz bleibt so sichtbar, was schon übernommen war."""
        stand = lade(self.protokoll)
        bericht.schreibe_json(self.protokoll, {**stand, "laeufe": [self.lauf, *(x for x in stand["laeufe"] if x["start"] != self.lauf["start"])][:LAEUFE_MAX]})
        self.gespeichert = time.monotonic()

    def fuehre_aus(self) -> dict[str, Any]:
        q_con = self.oeffne_quelle()
        try:
            self._speichere()       # nach einem Absturz steht so auch da, was noch gar nicht an der Reihe war
            self._pruefe()
            for nr, p in enumerate(self.paare):
                if self.abbruch:
                    break
                self._ein_paar(q_con, p, nr)
            self.lauf["status"] = "abgebrochen" if self.abbruch else "fertig"
        except db_pruefung.Abgebrochen:
            self.lauf["status"] = "abgebrochen"
        except Exception as e:  # noqa: BLE001 – Fehler ins Protokoll, schon Übernommenes bleibt dort nachvollziehbar
            _LOG.exception("Übernahme abgebrochen")
            self.lauf.update(status="Fehler", fehler=str(e))
            raise
        finally:
            q_con.close()
            self.lauf["ende"] = time.time()
            self._speichere()
            raeume_sicherungen_auf(self.protokoll, self.sicherungen)
        return {"stunden": self.fortschritt["stunden"], "entitaeten": sum(p["geprueft"] for p in self.lauf["paare"])}

    def _sichere(self, nr: int, ziel: str, einheit: str | None, alte: dict[int, tuple[float | None, ...]], **weitere: Any) -> str:
        """Bisherige Werte festhalten, bevor HA sie überschreibt."""
        name = "_".join((str(int(self.lauf["start"] * 1000)), str(nr))) + ".json.gz"
        _schreibe_sicherung(self.sicherungen, name, {"ziel": ziel, "einheit": einheit, "werte": [[t, *w] for t, w in sorted(alte.items())], **weitere})
        return name

    def _ein_paar(self, q_con: sqlite3.Connection, p: dict[str, Any], nr: int) -> None:
        self.fortschritt["aktuell"] = p["ziel"]
        q = _meta(q_con, p["quelle"])
        if q["zaehler"]:
            self._ein_zaehler(q_con, p, nr, q)
            return
        werte = _werte(q_con, q["id"], p["von"], p["bis"])
        da = self._bestand(p["ziel"], p["von"], p["bis"])
        alte = {int(w[0]): da[int(w[0])] for w in werte if w[0] in da} if p["ersetzt"] else {}
        werte = [w for w in werte if w[0] in alte or w[0] not in da]
        eintrag = self.lauf["paare"][nr]
        eintrag["geplant"] = len(werte)
        if alte:
            eintrag["sicherung"] = self._sichere(nr, p["ziel"], q["einheit"], alte)
            self._speichere()       # die Sicherung muss auch nach einem Absturz auffindbar sein
        for i in range(0, len(werte), PAKET):
            if self.abbruch:
                return
            teil = werte[i:i + PAKET]
            da = self._bestand(p["ziel"], teil[0][0], teil[-1][0])      # unmittelbar vor dem Schreiben: nur Gesichertes überschreiben
            teil = [w for w in teil if w[0] in alte or w[0] not in da]
            self._schreibe(p["ziel"], q["einheit"], teil)
            ersetzt = sum(w[0] in alte for w in teil)
            eintrag["ersetzt"] += ersetzt
            eintrag["ergaenzt"] += len(teil) - ersetzt
            if time.monotonic() - self.gespeichert > PROTOKOLL_S:
                self._speichere()
        eintrag["geprueft"] = True
        _LOG.info("Übernahme %s → %s: %d Stunden ergänzt, %d ersetzt", p["quelle"], p["ziel"], eintrag["ergaenzt"], eintrag["ersetzt"])


    def _ein_zaehler(self, q_con: sqlite3.Connection, p: dict[str, Any], nr: int, q: dict[str, Any]) -> None:
        """Erst anheben, dann ergänzen: Nach einem Abbruch dazwischen sind die späteren Summen schon hoch genug, und der nächste Lauf hebt nicht noch einmal an."""
        ziel, eintrag = p["ziel"], self.lauf["paare"][nr]
        self._schliesse_ab(ziel)
        zeilen = _zaehlerzeilen(q_con, q["id"])
        con = analyse.oeffne_ha_db(self.db)
        try:
            z = _meta(con, ziel)
            da = set(_stunden(con, z["id"]))
            wahl = {w[0] for w in zeilen if p["von"] <= w[0] <= p["bis"] and (p["ersetzt"] or w[0] not in da)}
            bisher, plan = _zaehlerplan(zeilen, con, z["id"], wahl, ziel == p["quelle"], wahl & da)
            alte = _bestand(con, z["id"], p["von"], p["bis"], True) if p["ersetzt"] else {}
        finally:
            con.close()
        eintrag["geplant"] = len(plan.neu)
        if alte := {w[0]: alte[w[0]] for w in plan.neu if w[0] in alte}:
            umfeld = [w for w in bisher if w[0] < min(alte)][-1:] + [w for w in bisher if min(alte) < w[0] < max(alte) and w[0] not in alte] \
                + [w for w in bisher if w[0] > max(alte)][:1]
            eintrag["angehoben"] = [list(a) for a in plan.anheben]
            festgehalten = self._plan_festhalten(ziel, plan)
            eintrag["sicherung"] = self._sichere(nr, ziel, q["einheit"], alte, umfeld=umfeld, plan=festgehalten)
            self._speichere()
            self._fuehre_plan_aus(ziel, q["einheit"], festgehalten)
            eintrag.update(ergaenzt=len(plan.neu) - len(alte), ersetzt=len(alte), geprueft=True)
            _LOG.info("Übernahme %s → %s: %d Stunden Zähler ergänzt, %d ersetzt", p["quelle"], ziel, eintrag["ergaenzt"], eintrag["ersetzt"])
            return
        for ab, betrag in plan.anheben:
            if self.abbruch:
                return
            eintrag.setdefault("angehoben", []).append([ab, betrag])
            self._speichere()
            self._hebe_an(ziel, q["einheit"], ab, betrag)
        for i in range(0, len(plan.neu), PAKET):
            if self.abbruch:
                return
            teil = [list(w) for w in plan.neu[i:i + PAKET]]
            da = self._bestand(ziel, teil[0][0], teil[-1][0])
            teil = [w for w in teil if w[0] not in da]
            self._schreibe(ziel, q["einheit"], teil, True)
            eintrag["ergaenzt"] += len(teil)
            if time.monotonic() - self.gespeichert > PROTOKOLL_S:
                self._speichere()
        eintrag["geprueft"] = True
        _LOG.info("Übernahme %s → %s: %d Stunden Zähler ergänzt, spätere Summen %d-mal angehoben", p["quelle"], ziel, eintrag["ergaenzt"], len(plan.anheben))


def finde_eintrag(stand: dict[str, Any], start: float, ziel: str) -> dict[str, Any] | None:
    """Eintrag des Protokolls, dessen alte Werte noch gesichert sind."""
    return next((p for lauf in stand["laeufe"][:LAEUFE_MAX] if lauf["start"] == start for p in lauf["paare"]
                 if p["ziel"] == ziel and p.get("sicherung") and not p.get("zurueck")), None)


def raeume_sicherungen_auf(protokoll: str, ordner: str) -> None:
    """Gesicherte Werte zu Übernahmen löschen, die nicht mehr in der Liste stehen oder schon rückgängig gemacht sind."""
    if not os.path.isdir(ordner):
        return
    noetig = {p.get("sicherung") for lauf in lade(protokoll)["laeufe"][:LAEUFE_MAX] for p in lauf["paare"] if not p.get("zurueck")}
    for name in os.listdir(ordner):
        if name not in noetig:
            os.remove(os.path.join(ordner, name))


class Rueckgaengig(_Schreiber):
    """Schreibt die vor dem Ersetzen gesicherten Werte zurück. Ergänzte Stunden bleiben, HA bietet kein Löschen einzelner Stunden an."""

    def __init__(self, start: float, eintrag: dict[str, Any], db_pfad: str, protokoll: str, sicherungen: str, token: str,
                 pruefe_db: Callable[[Callable[[], bool]], None], dienst: Callable[..., None] = rufe_import) -> None:
        self.sicherung, self.name = _lies_sicherung(sicherungen, eintrag["sicherung"]), eintrag["sicherung"]
        super().__init__(db_pfad, protokoll, sicherungen, token, len(self.sicherung["werte"]), pruefe_db, dienst)
        self.start = start

    def fuehre_aus(self) -> dict[str, Any]:
        ziel, werte = self.sicherung["ziel"], self.sicherung["werte"]
        try:
            self._pruefe()
        except db_pruefung.Abgebrochen:
            return {"stunden": 0}
        self.fortschritt["aktuell"] = ziel
        if "plan" in self.sicherung:
            self._zaehler_zurueck(ziel)
            werte = []
        for i in range(0, len(werte), PAKET):
            if self.abbruch:
                return {"stunden": self.fortschritt["stunden"]}
            teil = werte[i:i + PAKET]
            da = self._bestand(ziel, teil[0][0], teil[-1][0])       # was ein Löschlauf inzwischen entfernt hat, kommt nicht wieder
            self._schreibe(ziel, self.sicherung["einheit"], [w for w in teil if w[0] in da])
        stand = lade(self.protokoll)
        if eintrag := finde_eintrag(stand, self.start, ziel):
            eintrag["zurueck"] = time.time()
            bericht.schreibe_json(self.protokoll, stand)
        raeume_sicherungen_auf(self.protokoll, self.sicherungen)
        _LOG.info("Übernahme bei %s rückgängig gemacht: %d Stunden", ziel, self.fortschritt["stunden"])
        return {"stunden": self.fortschritt["stunden"]}

    def _zaehler_zurueck(self, ziel: str) -> None:
        """Die alten Stunden laufen wie eine Importquelle durch dieselbe Rechnung: Der Verbrauch jeder Stunde wird der alte, auch wenn die Summen seither verschoben sind."""
        self._schliesse_ab(ziel)
        if finde_eintrag(lade(self.protokoll), self.start, ziel) is None:      # ein unterbrochenes Rückgängig ist damit schon erledigt
            return
        alte = [(int(t), stand, summe, reset) for t, stand, summe, reset in self.sicherung["werte"] if stand is not None and summe is not None]
        con = analyse.oeffne_ha_db(self.db)
        try:
            z = _meta(con, ziel)
            da = {w[0] for w in alte} & set(_stunden(con, z["id"]))
            quelle: list[Any] = sorted([*(tuple(w) for w in self.sicherung["umfeld"]), *alte])
            _, plan = _zaehlerplan(quelle, con, z["id"], da, True, da)
        finally:
            con.close()
        festgehalten = self._plan_festhalten(ziel, plan)
        _schreibe_sicherung(self.sicherungen, self.name, {**self.sicherung, "zurueck_plan": festgehalten})
        self._fuehre_plan_aus(ziel, self.sicherung["einheit"], festgehalten)
