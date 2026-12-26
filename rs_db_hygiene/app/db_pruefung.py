"""Prüft, ob eine SQLite-Datei beschädigt ist (kaputte Seiten, Zeilen oder Indizes). Nur lesend, sagt nichts über die Werte selbst.

Vor dem Löschen und Übernehmen reicht quick_check: Es liest die ganze Datei einmal. integrity_check gleicht zusätzlich jede Zeile
mit jedem Index ab und dauert um ein Vielfaches länger; es ist nur für einzelne Tabellen gedacht.
"""
from __future__ import annotations

import json
import logging
import os
import re
import sqlite3
import time
from typing import Callable

import analyse
import bericht

_LOG = logging.getLogger("db_pruefung")

GUELTIG_S = 7 * 86400       # so lange gilt ein gutes Ergebnis; ein schlechtes wird nie gemerkt
SCHRITTE = 1000             # so oft (in Prüfschritten von SQLite) wird nach einem Abbruch gefragt
CACHE_KIB = 65536           # der Abgleich mit den Indizes springt in der Datei hin und her
KEIN_SCHADEN = re.compile(r"(NULL|NUMERIC|TEXT|non-\w+) value in |CHECK constraint failed")     # Inhalt statt Datei


class DbSchaden(Exception):
    """Datei beschädigt; der Text erscheint in der Oberfläche."""


class Abgebrochen(Exception):
    """Vom User abgebrochen."""

    def __init__(self) -> None:
        super().__init__("abgebrochen")


def befund(con: sqlite3.Connection, tabellen: tuple[str, ...] = (), abbruch: Callable[[], bool] = lambda: False) -> str | None:
    """Erste Meldung von SQLite zu einem Schaden, sonst None. Mit `tabellen` gründlich, aber nur diese."""
    con.set_progress_handler(lambda: int(abbruch()), SCHRITTE)
    try:
        con.execute(f"PRAGMA cache_size = -{CACHE_KIB}")
        for befehl in [f"PRAGMA integrity_check({t})" for t in tabellen] or ["PRAGMA quick_check"]:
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


def pruefe(db: str, merker: str, abbruch: Callable[[], bool] = lambda: False) -> None:
    """Vor jedem Lauf, der die HA-Datenbank ändert. Nach einem guten Ergebnis erst wieder in GUELTIG_S oder bei einer neuen Datei."""
    datei, jetzt = os.stat(db).st_ino, time.time()
    try:
        with open(merker, encoding="utf-8") as f:
            letzte = json.load(f)
    except (OSError, ValueError):
        letzte = {}
    if letzte.get("datei") == datei and 0 <= jetzt - letzte["zeit"] < GUELTIG_S:
        return
    con = analyse.oeffne_ha_db(db)
    try:
        schaden = befund(con, abbruch=abbruch)
    finally:
        con.close()
    if schaden:
        _LOG.error("Datenbankdatei beschädigt: %s", schaden)
        raise DbSchaden("Die Datenbankdatei von Home Assistant ist beschädigt. Die App ändert deshalb nichts daran. "
                        f"Hol die Datenbank am besten aus einem Backup zurück. Meldung von SQLite: {schaden}")
    _LOG.info("Datenbankdatei geprüft, kein Schaden gefunden (%.0f s). Nächste Prüfung in %d Tagen.", time.time() - jetzt, GUELTIG_S // 86400)
    bericht.schreibe_json(merker, {"zeit": jetzt, "datei": datei})
