"""Prüft, ob eine SQLite-Datei beschädigt ist (kaputte Seiten, Zeilen oder Indizes). Nur lesend, sagt nichts über die Werte selbst.

Teilprüfung (quick_check) liest die ganze Datei einmal; sie ist für Läufe gedacht, auf die jemand wartet. Vollprüfung (integrity_check)
gleicht zusätzlich jede Zeile mit jedem Index ab, dauert um ein Vielfaches länger und findet auch Schäden, die nur einen Index betreffen.
Ein gefundener Schaden bleibt gemerkt und sperrt alle Änderungen, bis eine Vollprüfung gut ausgeht.
"""
from __future__ import annotations

import json
import logging
import os
import re
import sqlite3
import time
from typing import Any, Callable

import analyse
import bericht

_LOG = logging.getLogger("db_pruefung")

FRUEHERKENNUNG_S = 86400    # so lange nach der Vollprüfung eines Löschlaufs braucht es nachts keine eigene
GUT_S = 3600                # so lange erspart eine gute Prüfung den nächsten Übernahmen eine eigene
MELDUNGEN = 10000           # mehr als die 100 der Vorgabe, sonst könnten Meldungen ohne Schaden einen echten verdecken
SCHRITTE = 1000             # so oft (in Prüfschritten von SQLite) wird nach einem Abbruch gefragt
CACHE_KIB = 65536           # der Abgleich mit den Indizes springt in der Datei hin und her
KEIN_SCHADEN = re.compile(r"(NULL|NUMERIC|TEXT|non-\w+) value in |CHECK constraint failed")     # Inhalt statt Datei


_GUT: dict[str, tuple[tuple[Any, ...], float]] = {}     # Datei: (Kennung, Zeitpunkt); nur im Speicher, ein Neustart der App vergisst es


class DbSchaden(Exception):
    """Datei beschädigt; der Text erscheint in der Oberfläche."""


class Abgebrochen(Exception):
    """Vom User abgebrochen."""

    def __init__(self) -> None:
        super().__init__("abgebrochen")


def befund(con: sqlite3.Connection, tabellen: tuple[str, ...] = (), abbruch: Callable[[], bool] = lambda: False, voll: bool = False) -> str | None:
    """Erste Meldung von SQLite zu einem Schaden, sonst None. Mit `tabellen` gründlich, aber nur diese; mit `voll` gründlich die ganze Datei."""
    con.set_progress_handler(lambda: int(abbruch()), SCHRITTE)
    try:
        con.execute(f"PRAGMA cache_size = -{CACHE_KIB}")
        for befehl in [f"PRAGMA integrity_check({t})" for t in tabellen] or [f"PRAGMA {'integrity_check' if voll else 'quick_check'}({MELDUNGEN})"]:
            for (text,) in con.execute(befehl):
                if text != "ok" and not KEIN_SCHADEN.match(text):
                    return " ".join(text.split())[:300]
    except sqlite3.OperationalError:        # gesperrt, nicht lesbar oder unterbrochen: kein Beleg für einen Schaden
        if abbruch():
            raise Abgebrochen from None
        raise
    except sqlite3.DatabaseError as e:      # so stark beschädigt, dass schon das Lesen scheitert
        return str(e)
    finally:
        con.set_progress_handler(None, 0)
    return None


def _lies(merker: str) -> dict[str, Any]:
    try:
        with open(merker, encoding="utf-8") as f:
            stand = json.load(f)
    except (OSError, ValueError):
        return {}
    return stand if isinstance(stand, dict) else {}


def schaden(merker: str) -> dict[str, Any] | None:
    """Gemerkter Schaden {"text", "zeit", "seit"}, sonst None. zeit = letzte Prüfung mit Befund, seit = erster Fund."""
    return _lies(merker).get("schaden")


def sperrtext(s: dict[str, Any]) -> str:
    return ("Die Datenbankdatei von Home Assistant ist beschädigt. Löschläufe und Übernahmen sind gestoppt. Hol die Datenbank am besten aus einem "
            f"Backup von vor dem Schaden zurück und klick danach in der App auf „Datenbank erneut prüfen“. Meldung von SQLite: {s['text']}")


def frueherkennung_faellig(merker: str) -> bool:
    """Nachts nur dann eine eigene Vollprüfung, wenn kurz zuvor kein Löschlauf schon eine gemacht hat. Nach einem Schaden immer,
    damit die Sperre nach dem Einspielen eines Backups auch ohne Zutun fällt."""
    stand = _lies(merker)
    return bool(stand.get("schaden")) or not 0 <= time.time() - stand.get("lauf_voll", 0) < FRUEHERKENNUNG_S


def _kennung(db: str) -> tuple[Any, ...] | None:
    """Ändert sich, wenn die Datei ausgetauscht wird oder Home Assistant neu startet. None: nicht feststellbar."""
    try:
        datei = os.stat(db)
        con = analyse.oeffne_ha_db(db)
        try:
            lauf = con.execute("SELECT run_id, start FROM recorder_runs ORDER BY run_id DESC LIMIT 1").fetchone()
        finally:
            con.close()
    except (OSError, sqlite3.Error):
        return None
    return lauf and (datei.st_dev, datei.st_ino, *lauf)


def pruefe_uebernahme(db: str, merker: str, abbruch: Callable[[], bool] = lambda: False) -> None:
    """Teilprüfung vor einer Übernahme. Eine gute gilt GUT_S lang für weitere Übernahmen, sonst wartet der User bei jeder erneut."""
    kennung, (bekannt, zeit) = _kennung(db), _GUT.get(db, (None, 0.0))
    if kennung and kennung == bekannt and time.monotonic() - zeit < GUT_S and not schaden(merker):
        _LOG.info("Datenbankdatei nicht erneut geprüft, die letzte gute Prüfung ist %.0f min her", (time.monotonic() - zeit) / 60)
        return
    pruefe(db, merker, False, abbruch)
    if kennung:
        _GUT[db] = kennung, time.monotonic()


def pruefe(db: str, merker: str, voll: bool, abbruch: Callable[[], bool] = lambda: False, lauf: bool = False) -> None:
    """Prüft immer, ein früheres gutes Ergebnis zählt nicht. Wirft DbSchaden und merkt ihn; nur eine gute Vollprüfung hebt ihn wieder auf.
    Eine gute Teilprüfung wirft bei gemerktem Schaden ebenfalls, sie kann ihn übersehen."""
    _GUT.pop(db, None)      # danach kann ein Löschlauf die Datei umbauen
    start = time.time()
    con = analyse.oeffne_ha_db(db)
    try:
        text = befund(con, abbruch=abbruch, voll=voll)
    finally:
        con.close()
    stand = {k: v for k, v in _lies(merker).items() if k in ("schaden", "lauf_voll")}
    if voll and lauf:
        stand["lauf_voll"] = start
    if text:
        vorher = stand.get("schaden", {})
        stand["schaden"] = {"text": text, "zeit": start, "seit": vorher.get("seit", vorher.get("zeit", start))}
    elif voll:
        stand.pop("schaden", None)
    art = "Vollprüfung" if voll else "Teilprüfung"
    if text:
        _LOG.error("Datenbankdatei beschädigt (%s): %s", art, text)
    try:
        bericht.schreibe_json(merker, stand)
    except OSError:         # der Schaden selbst muss trotzdem ankommen
        _LOG.exception("Ergebnis der Datenbankprüfung nicht gespeichert")
    if stand.get("schaden"):
        raise DbSchaden(sperrtext(stand["schaden"]))
    _LOG.info("Datenbankdatei geprüft (%s), kein Schaden gefunden (%.0f s)", art, time.time() - start)
