"""Langzeitdaten aus einer CSV-Datei als Importquelle: ein festes Format mit den Spaltennamen der Langzeitstatistik von Home Assistant.

Heraus kommt eine kleine Datenbank mit statistics und statistics_meta, der weitere Weg ist derselbe wie bei einem Backup.
Ist eine Zeile fehlerhaft, wird die ganze Datei abgelehnt: Fehlt bei einem Zähler unbemerkt eine Stunde, stimmt der Verbrauch der nächsten nicht.
Zwei Schreibweisen: Komma als Trennzeichen mit Dezimalpunkt, Semikolon mit Dezimalkomma (deutsches Excel).
"""
from __future__ import annotations

import contextlib
import csv
from dataclasses import dataclass, field
from datetime import datetime
import logging
import math
import os
import re
import sqlite3
import time
from typing import Any, Callable, Iterator

import rettung

_LOG = logging.getLogger("csvquelle")

STUNDE = 3600
VOLLES_GEWICHT = 3600.0     # HA zählt bei Winkeln Sekunden; so viel hat eine ganze Stunde mit gleichbleibender Richtung
PFLICHT = ("statistic_id", "unit", "start")
MESSWERT = ("mean", "min", "max", "mean_weight")
ZAEHLER = ("state", "sum", "delta")
ERLAUBT = (*PFLICHT, *MESSWERT, *ZAEHLER, "last_reset")
WERTE = (*MESSWERT, *ZAEHLER, "last_reset")
VON_HA = {("entity_id", "state", "last_changed"): "Verlaufsexport von Home Assistant, darin fehlen Einheit und Stundenmittel",
          ("entity_id", "type", "unit"): "Export aus dem Energie-Dashboard, die App braucht eine Zeile je Stunde",
          ("time", "entity_id", "state"): "Export der Aktivitäten, er enthält keine Langzeitdaten"}
GROESSE_MAX = 1 << 30
NAME_MAX = 255
MELDUNGEN_MAX = 10
PAKET = 20_000
ZAHL = {".": re.compile(r"[+-]?\d+(\.\d+)?([eE][+-]?\d+)?"), ",": re.compile(r"[+-]?\d+(,\d+)?([eE][+-]?\d+)?")}
DEUTSCH = re.compile(r"(\d{1,2})\.(\d{1,2})\.(\d{4}) (\d{1,2}):(\d{2})(?::(\d{2}))?")


class CsvFehler(Exception):
    """Datei entspricht nicht dem Format; der Text erscheint in der Oberfläche."""


class Abgebrochen(Exception):
    """Vom User abgebrochen."""


class _Zeilenfehler(Exception):
    pass


@dataclass
class _Reihe:
    nr: int
    einheit: str
    zaehler: bool
    zeilen: int = 0
    gefuellt: dict[str, int] = field(default_factory=lambda: dict.fromkeys(WERTE, 0))


def _kopf(zeile: str) -> tuple[list[str], str]:
    """(Spaltennamen, Trennzeichen) der ersten Zeile"""
    trenner = ";" if zeile.count(";") > zeile.count(",") else ","
    return [s.strip().strip('"').strip().lower() for s in zeile.lstrip("\ufeff").strip().split(trenner)], trenner


def befund(pfad: str) -> tuple[bool, str | None]:
    """(gehört in die Auswahl, warum nicht verwendbar) nach der Kopfzeile. Fremde CSV-Dateien sind beides nicht."""
    with open(pfad, "rb") as f:
        spalten, _ = _kopf(f.readline(4096).decode("utf-8", "replace"))
    if "statistic_id" in spalten:
        return True, _kopf_fehler(spalten)
    return next(((True, grund) for anfang, grund in VON_HA.items() if tuple(spalten[:3]) == anfang), (False, "die Kopfzeile passt nicht zum CSV-Format der App"))


def _kopf_fehler(spalten: list[str]) -> str | None:
    if fehlt := [s for s in PFLICHT if s not in spalten]:
        return f"in der Kopfzeile fehlt: {', '.join(fehlt)}"
    if fremd := [s for s in spalten if s not in ERLAUBT]:
        return f"unbekannte Spalte in der Kopfzeile: {', '.join(s or '(leer)' for s in fremd[:3])}"
    if len(set(spalten)) != len(spalten):
        return "in der Kopfzeile steht eine Spalte doppelt"
    if not {"mean", *ZAEHLER} & set(spalten):
        return "in der Kopfzeile fehlt eine Spalte mit Werten (mean, state, sum oder delta)"
    return None


def _zahl(text: str, spalte: str, dezimal: str) -> float | None:
    if not text:
        return None
    if not ZAHL[dezimal].fullmatch(text) or not math.isfinite(wert := float(text.replace(",", "."))):
        raise _Zeilenfehler(f"Der Wert „{text[:40]}“ in der Spalte „{spalte}“ ist keine gültige Zahl. Bei Komma als Trennzeichen gehört ein Punkt vor die Nachkommastellen, ohne Tausendertrennung." if dezimal == "."
                            else f"Der Wert „{text[:40]}“ in der Spalte „{spalte}“ ist keine gültige Zahl. Bei Semikolon als Trennzeichen gehört ein Komma vor die Nachkommastellen, ohne Tausendertrennung.")
    return wert


def _zeit(text: str, spalte: str) -> tuple[float, bool, bool]:
    """(Zeitpunkt, Zeitzone angegeben, Ortszeit doppelt vorhanden)"""
    try:
        if m := DEUTSCH.fullmatch(text):
            tag, monat, jahr, stunde, minute, sekunde = (int(x or 0) for x in m.groups())
            z = datetime(jahr, monat, tag, stunde, minute, sekunde)
        elif len(text) < 13:
            raise ValueError
        else:
            z = datetime.fromisoformat(text)
        if z.year < 1970:
            raise ValueError
        ts = z.timestamp()
    except (ValueError, OverflowError) as e:
        raise _Zeilenfehler(f"Der Wert „{text[:40]}“ in der Spalte „{spalte}“ ist kein gültiger Zeitpunkt. Erwartet wird zum Beispiel 2024-07-01T14:00:00+02:00.") from e
    if z.tzinfo:
        return ts, True, False
    if datetime.fromtimestamp(ts) != z:
        raise _Zeilenfehler(f"„{text[:40]}“ in der Spalte „{spalte}“ gibt es nicht, in dieser Nacht begann die Sommerzeit.")
    return ts, False, z.replace(fold=1).timestamp() != ts


class _Leser:
    """Prüft die Zeilen und sammelt, was über jede Statistik bekannt ist."""

    def __init__(self, spalten: list[str], dezimal: str, jetzt: float) -> None:
        self.spalten, self.dezimal, self.jetzt = spalten, dezimal, jetzt
        self.reihen: dict[str, _Reihe] = {}
        self.ohne_zeitzone = 0

    def _name(self, sid: str) -> str:
        if not sid:
            raise _Zeilenfehler("Die Spalte „statistic_id“ ist leer.")
        if len(sid) > NAME_MAX:
            raise _Zeilenfehler(f"statistic_id ist länger als {NAME_MAX} Zeichen.")
        if ":" in sid and not rettung.NAME.fullmatch(sid):
            raise _Zeilenfehler(f"„{sid[:40]}“: Ein Doppelpunkt ist nur bei externen Statistiken erlaubt, zum Beispiel tibber:verbrauch.")
        return sid

    def zeile(self, felder: list[str]) -> tuple[Any, ...]:
        """(Statistik, Beginn, doppelte Ortszeit, *WERTE)"""
        if len(felder) != len(self.spalten):
            raise _Zeilenfehler(f"Die Zeile hat {len(felder)} statt {len(self.spalten)} Spalten.")
        z = dict(zip(self.spalten, (f.strip() for f in felder)))
        sid = self._name(z["statistic_id"])
        if not z["start"]:
            raise _Zeilenfehler("Die Spalte „start“ ist leer.")
        start, zone, doppelt = _zeit(z["start"], "start")
        if start % STUNDE:
            raise _Zeilenfehler(f"Der Zeitpunkt „{z['start'][:40]}“ muss auf der vollen Stunde liegen.")
        if start > self.jetzt:
            raise _Zeilenfehler(f"„{z['start'][:40]}“ liegt in der Zukunft.")
        werte = {s: _zahl(z.get(s, ""), s, self.dezimal) for s in (*MESSWERT, *ZAEHLER)}
        werte["last_reset"] = _zeit(z["last_reset"], "last_reset")[0] if z.get("last_reset") else None
        misst, zaehlt = (any(werte[s] is not None for s in gruppe) for gruppe in (MESSWERT, (*ZAEHLER, "last_reset")))
        if misst and zaehlt:
            raise _Zeilenfehler("Messwert (mean, min, max) und Zähler (state, sum, delta) stehen in derselben Zeile.")
        if misst and werte["mean"] is None:
            raise _Zeilenfehler("Die Spalte „mean“ ist leer.")
        if not misst and all(werte[s] is None for s in ZAEHLER):
            raise _Zeilenfehler("Die Zeile enthält keinen Wert.")
        if werte["mean_weight"] is not None and werte["mean_weight"] < 0:
            raise _Zeilenfehler("Der Wert in der Spalte „mean_weight“ ist negativ.")
        r = self.reihen.setdefault(sid, _Reihe(len(self.reihen) + 1, z["unit"], zaehlt))
        if r.einheit != z["unit"]:
            raise _Zeilenfehler(f"Die Statistik „{sid}“ hat hier eine andere Einheit als weiter oben.")
        if r.zaehler != zaehlt:
            raise _Zeilenfehler(f"Die Statistik „{sid}“ hat hier einen Zählerwert (state, sum, delta), weiter oben aber einen Messwert (mean)." if zaehlt
                                else f"Die Statistik „{sid}“ hat hier einen Messwert (mean), weiter oben aber einen Zählerwert (state, sum, delta).")
        r.zeilen += 1
        for s, w in werte.items():
            r.gefuellt[s] += w is not None
        self.ohne_zeitzone += not zone
        return r.nr, start, doppelt, *(werte[s] for s in WERTE)


def _lies_zeilen(quelle: str, con: sqlite3.Connection, melde: Callable[[int], None], abbruch: Callable[[], bool], pruefe_platz: Callable[[], None]) -> _Leser:
    """Schreibt alle Zeilen geprüft nach roh. Fehler werden gesammelt und zusammen gemeldet."""
    fehler: list[str] = []
    puffer: list[tuple[Any, ...]] = []

    def leere() -> None:
        con.executemany(f"INSERT INTO roh VALUES ({','.join('?' * (len(WERTE) + 4))})", puffer)
        puffer.clear()
        pruefe_platz()

    with open(quelle, encoding="utf-8-sig", newline="") as f:
        try:
            spalten, trenner = _kopf(f.readline())
            if grund := _kopf_fehler(spalten):
                raise CsvFehler(f"Diese Datei lässt sich nicht verwenden: {grund}.")
            leser = _Leser(spalten, "." if trenner == "," else ",", time.time())
            zeilen = csv.reader(f, delimiter=trenner, strict=True)
            for felder in zeilen:
                nr = zeilen.line_num + 1
                if not any(x.strip() for x in felder):       # Excel hängt gern Leerzeilen an
                    continue
                try:
                    puffer.append((nr, *leser.zeile(felder)))
                except _Zeilenfehler as e:
                    fehler.append(f"Fehler in Zeile {nr}: {e}")
                    if len(fehler) >= MELDUNGEN_MAX:
                        break
                if len(puffer) >= PAKET:
                    if abbruch():
                        raise Abgebrochen
                    leere()
                    melde(f.buffer.tell())
            leere()
        except UnicodeDecodeError as e:
            raise CsvFehler("Die Datei ist nicht in UTF-8 gespeichert. Speichere sie mit der Zeichenkodierung UTF-8 neu.") from e
        except csv.Error as e:
            raise CsvFehler("Die Datei ließ sich nicht lesen. Vermutlich ist ein Anführungszeichen nicht geschlossen.") from e
    if fehler:
        raise CsvFehler("\n".join(["Die Datei enthält Fehler und kann nicht importiert werden.", *fehler, *(["Weitere Zeilen sind nicht geprüft."] if len(fehler) >= MELDUNGEN_MAX else [])]))
    if not leser.reihen:
        raise CsvFehler("Die Datei enthält keine Werte.")
    return leser


def _in_reihenfolge(con: sqlite3.Connection, sid: str, r: _Reihe) -> Iterator[dict[str, Any]]:
    """Zeilen einer Statistik nach Zeit. Steht eine Stunde ohne Zeitzone doppelt da, weil die Sommerzeit endete, ist die zweite eine Stunde später."""
    vorige, verschoben = None, False
    for nr, start, doppelt, *werte in con.execute(f"SELECT zeile, start, doppelt, {', '.join(WERTE)} FROM roh WHERE reihe = ? ORDER BY start, zeile", (r.nr,)):
        if start == vorige and doppelt and not verschoben:
            start, verschoben = start + STUNDE, True
        elif vorige is not None and start <= vorige:
            raise CsvFehler(f"Fehler in Zeile {nr}: Pro Statistik und Stunde darf nur ein Datensatz vorhanden sein.")
        else:
            verschoben = False
        vorige = start
        yield {"start": start, **dict(zip(WERTE, werte))}


def _zaehlerstunden(con: sqlite3.Connection, sid: str, r: _Reihe, info: dict[str, Any]) -> Iterator[tuple[Any, ...]]:
    """(Beginn, last_reset, Stand, Summe, bekannter Verbrauch der Stunde). Die Summe kommt aus sum, sonst aus delta, sonst aus dem Zählerstand."""
    aus = next((s for s in ("sum", "delta", "state") if r.gefuellt[s] == r.zeilen), None)
    if aus is None:
        raise CsvFehler(f"Zähler „{sid}“: Eine der Spalten sum, delta oder state muss in jeder Zeile dieses Zählers gefüllt sein.")
    stand_da, extern = r.gefuellt["state"] == r.zeilen, ":" in sid
    saldo = con.execute("SELECT MIN(state) < 0 FROM roh WHERE reihe = ?", (r.nr,)).fetchone()[0]       # einen Stand unter null hat nur, was rückwärts läuft
    summe, vorher = 0.0, None
    for z in _in_reihenfolge(con, sid, r):
        stand = z["state"]
        if aus == "sum":
            if vorher and z["delta"] is not None and z["start"] - vorher["start"] == STUNDE and abs(z["sum"] - vorher["sum"] - z["delta"]) > max(.01, abs(z["delta"]) * .01):
                info["widerspruch"] += 1
            summe = z["sum"]
        elif aus == "delta":
            summe += z["delta"]
        elif vorher:
            # wie in Home Assistant: mit last_reset zählt nur dessen Wechsel als Neubeginn, sonst ein Rückgang um mehr als ein Zehntel
            neu = z["last_reset"] != vorher["last_reset"] if r.gefuellt["last_reset"] else not saldo and stand < .9 * vorher["state"]
            summe += stand if neu else stand - vorher["state"]
            info["neubeginn"] += neu
        vorher = z
        yield z["start"], z["last_reset"], stand if stand_da or extern else summe, summe, z["delta"] if aus == "delta" else None


def _schreibe(con: sqlite3.Connection, leser: _Leser, arten: dict[str, int], abbruch: Callable[[], bool], pruefe_platz: Callable[[], None]) -> dict[str, Any]:
    info: dict[str, Any] = {"ohne_zeitzone": leser.ohne_zeitzone, "ohne_gewicht": 0, "neubeginn": 0, "widerspruch": 0}
    con.execute("CREATE INDEX ix_roh ON roh (reihe, start, zeile)")
    for sid, r in leser.reihen.items():
        if abbruch():
            raise Abgebrochen
        winkel = not r.zaehler and (r.gefuellt["mean_weight"] > 0 or arten.get(sid, 2 if r.einheit == "°" else 1) == 2)
        ohne_stand = r.zaehler and r.gefuellt["state"] != r.zeilen
        con.execute("INSERT INTO statistics_meta (id, statistic_id, source, unit_of_measurement, has_mean, has_sum, mean_type, ohne_stand) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (r.nr, sid, sid.partition(":")[0] if ":" in sid else "recorder", r.einheit or None, not r.zaehler, r.zaehler, 0 if r.zaehler else 2 if winkel else 1, ohne_stand))
        if r.zaehler:
            con.executemany(f"INSERT INTO statistics (metadata_id, start_ts, last_reset_ts, state, sum, verbrauch) VALUES ({r.nr}, ?, ?, ?, ?, ?)", _zaehlerstunden(con, sid, r, info))
        else:
            if winkel:
                info["ohne_gewicht"] += r.zeilen - r.gefuellt["mean_weight"]
            con.executemany(f"INSERT INTO statistics (metadata_id, start_ts, mean, min, max, mean_weight) VALUES ({r.nr}, ?, ?, ?, ?, ?)",
                            ((z["start"], z["mean"], z["min"], z["max"], (VOLLES_GEWICHT if z["mean_weight"] is None else z["mean_weight"]) if winkel else None)
                             for z in _in_reihenfolge(con, sid, r)))
        pruefe_platz()
    return info


def lies(quelle: str, ziel: str, arten: dict[str, int], melde: Callable[[int], None] = lambda _n: None, abbruch: Callable[[], bool] = lambda: False,
         pruefe_platz: Callable[[], None] = lambda: None) -> dict[str, Any]:
    """Liest `quelle` und legt die Werte als Datenbank unter `ziel` ab. Bei einem Fehler bleibt eine dort schon vorhandene Datei unverändert.

    arten: {statistic_id: mean_type} der Statistiken, die Home Assistant schon kennt; danach entscheidet sich, ob Grad ein Winkel ist.
    Zurück kommen Zahl der Statistiken und Stunden, Zeitraum und was der User wissen sollte: ohne_zeitzone, ohne_gewicht, neubeginn, widerspruch."""
    if os.path.getsize(quelle) > GROESSE_MAX:
        raise CsvFehler("Die Datei ist größer als 1 GB. Bitte teile sie auf.")
    beginn, teil = time.time(), ziel + ".csv.teil"
    os.makedirs(os.path.dirname(ziel), exist_ok=True)
    try:
        if os.path.exists(teil):
            os.remove(teil)
        with contextlib.closing(sqlite3.connect(teil, isolation_level=None)) as con:
            con.execute("PRAGMA journal_mode = OFF")
            con.execute("PRAGMA synchronous = OFF")
            con.executescript(f"""CREATE TABLE statistics_meta (id INTEGER PRIMARY KEY, {', '.join(rettung.META)}, ohne_stand INTEGER);
                CREATE TABLE statistics (id INTEGER PRIMARY KEY, metadata_id INTEGER, start_ts FLOAT, {', '.join(f'{s} FLOAT' for s in rettung.WERTE)}, verbrauch FLOAT);
                CREATE TABLE roh (zeile INTEGER, reihe INTEGER, start FLOAT, doppelt INTEGER, {', '.join(f'{s} FLOAT' for s in WERTE)});
                BEGIN;""")
            info = _schreibe(con, _lies_zeilen(quelle, con, melde, abbruch, pruefe_platz), arten, abbruch, pruefe_platz)
            con.execute("DROP TABLE roh")
            con.execute("CREATE UNIQUE INDEX ix_statistics_statistic_id_start_ts ON statistics (metadata_id, start_ts)")
            con.execute("COMMIT")
            stunden, anzahl, von, bis = con.execute("SELECT COUNT(*), COUNT(DISTINCT metadata_id), MIN(start_ts), MAX(start_ts) FROM statistics").fetchone()
        os.chmod(teil, 0o600)
        os.replace(teil, ziel)
    finally:
        if os.path.exists(teil):
            os.remove(teil)
    erg = {"entitaeten": anzahl, "stunden": stunden, "von": von, "bis": bis, **info}
    _LOG.info("CSV-Datei gelesen in %.0f s: %s", time.time() - beginn, erg)
    return erg
