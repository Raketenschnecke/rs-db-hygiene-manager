"""Wiederherstellung und Datenumzug: fehlende Stunden der Langzeitstatistik aus einer Quelle in eine vorhandene Entität übernehmen.

Quelle ist die laufende Datenbank (Umzug von einer anderen Entität) oder eine aus einem Backup herausgezogene (backupquelle.py).
Vorhandene Stunden bleiben immer unverändert. Die App liest nur; geschrieben wird über die Aktion import_statistics der Integration.
"""
from __future__ import annotations

import json
import logging
import math
import os
import sqlite3
import time
from typing import Any, Callable
import urllib.request

import analyse
import bericht

_LOG = logging.getLogger("wiederherstellung")

DIENST_URL = "http://supervisor/core/api/services/rs_db_hygiene/import_statistics?return_response"
STUNDE = 3600
PAKET = 5000            # Stunden je Aufruf (Obergrenze der Integration)
PAARE_MAX = 500
SUCHE_MAX = 50
PUNKTE = 400
SPERRE_ZAEHLER = "Zähler (Strom, Gas, Wasser …) werden noch nicht unterstützt: Alte und neue Zählerstände passen nicht zusammen."


class QuelleFehler(Exception):
    """Quelle nicht nutzbar; der Text erscheint in der Oberfläche."""


def oeffne_auszug(pfad: str) -> sqlite3.Connection:
    """Öffnet die aus einem Backup herausgezogene Datenbank; ihr Aufbau kann älter sein als der heutige."""
    con = sqlite3.connect(f"file:{pfad}?mode=ro&immutable=1", uri=True)
    try:
        spalten = _spalten(con, "statistics")
    except sqlite3.DatabaseError as e:
        con.close()
        raise QuelleFehler("Die Datenbank im Backup ist beschädigt.") from e
    if not {"metadata_id", "start_ts", "mean"} <= spalten:
        con.close()
        raise QuelleFehler("Die Datenbank im Backup hat einen zu alten Aufbau. Lesbar sind Backups ab Home Assistant 2023.3.")
    return con


def _spalten(con: sqlite3.Connection, tabelle: str) -> set[str]:
    return {z[1] for z in con.execute(f"PRAGMA table_info({tabelle})")}


def _meta(con: sqlite3.Connection, statistic_id: str) -> dict[str, Any] | None:
    """Einheit und Art der Statistik; mean_type gibt es erst in neueren Datenbanken, davor nur has_mean."""
    art = "mean_type" if "mean_type" in _spalten(con, "statistics_meta") else "has_mean"
    z = con.execute(f"SELECT id, unit_of_measurement, has_sum, {art} FROM statistics_meta WHERE statistic_id = ? AND source = 'recorder'",
                    (statistic_id,)).fetchone()
    return z and {"id": z[0], "einheit": z[1], "zaehler": bool(z[2]), "mittelwertart": int(z[3] or 0)}


def _stunden(con: sqlite3.Connection, meta_id: int) -> list[int]:
    return [int(t) for (t,) in con.execute("SELECT start_ts FROM statistics WHERE metadata_id = ? AND start_ts IS NOT NULL ORDER BY start_ts", (meta_id,))]


def _werte(con: sqlite3.Connection, meta_id: int, von: float, bis: float) -> list[list[float | None]]:
    """Übernehmbare Stunden [Beginn, Mittel, Minimum, Maximum, Gewicht] von `von` bis `bis` (Beginn der letzten Stunde)."""
    gewicht = "mean_weight" if "mean_weight" in _spalten(con, "statistics") else "NULL"
    return [list(z) for z in con.execute(
        f"SELECT start_ts, mean, min, max, {gewicht} FROM statistics WHERE metadata_id = ? AND start_ts BETWEEN ? AND ? ORDER BY start_ts",
        (meta_id, von, bis)) if z[1] is not None and z[0] % STUNDE == 0 and all(v is None or math.isfinite(v) for v in z)]


def suche(con: sqlite3.Connection, text: str) -> list[dict[str, Any]]:
    """Entitäten der Quelle mit Mittelwerten, deren ID den Text enthält (höchstens SUCHE_MAX)."""
    art = "mean_type" if "mean_type" in _spalten(con, "statistics_meta") else "has_mean"
    out = []
    for mid, sid, einheit in con.execute(f"SELECT id, statistic_id, unit_of_measurement FROM statistics_meta WHERE source = 'recorder' AND {art} > 0 "
                                         "AND instr(statistic_id, ?) > 0 ORDER BY statistic_id LIMIT ?", (text.strip().lower(), SUCHE_MAX)).fetchall():
        von, bis = (con.execute(f"SELECT {f}(start_ts) FROM statistics WHERE metadata_id = ?", (mid,)).fetchone()[0] for f in ("MIN", "MAX"))
        if von is not None:
            out.append({"entity_id": sid, "einheit": einheit, "von": von, "bis": bis})
    return out


def einheit_gleich(a: str | None, b: str | None) -> bool:
    """Wie kern.einheit_gleich der Integration: zwei Unicode-Formen des Mikro-Zeichens gelten als gleich."""
    return (a or "").replace("\u00b5", "\u03bc") == (b or "").replace("\u00b5", "\u03bc")


def _spanne(meta: dict[str, Any] | None, stunden: list[int]) -> dict[str, Any] | None:
    if not stunden:
        return None
    return {"von": stunden[0], "bis": stunden[-1], "stunden": len(stunden), "einheit": meta["einheit"]}


def _sperre(q: dict[str, Any] | None, z: dict[str, Any] | None, ziel_da: bool) -> str | None:
    """Erster Grund, der die Übernahme ausschließt. HA prüft das beim Import nicht und übernähme sogar die fremde Einheit."""
    if not ziel_da:
        return "Diese Entität gibt es in Home Assistant nicht. Lege sie zuerst wieder an, dann lassen sich ihre Daten übernehmen."
    if z is None:
        return "Diese Entität hat keine Langzeitdaten (z. B. Schalter, Texte oder ganz neue Sensoren)."
    if q is None:
        return "In der Quelle gibt es zu dieser Entität keine Langzeitdaten."
    if q["zaehler"] or z["zaehler"]:
        return SPERRE_ZAEHLER
    if q["mittelwertart"] != z["mittelwertart"]:
        return "Quelle und Ziel bilden den Mittelwert verschieden (Winkel wie Windrichtung oder normaler Mittelwert)."
    if not einheit_gleich(q["einheit"], z["einheit"]):
        return f"Die Einheiten passen nicht zusammen: Quelle {q['einheit'] or 'ohne'}, Ziel {z['einheit'] or 'ohne'}."
    return None


def vergleiche(q_con: sqlite3.Connection, z_con: sqlite3.Connection, paar: dict[str, Any], ziel_da: bool, grenze_ts: float | None,
               klassen: dict[str, str], jetzt: float) -> dict[str, Any]:
    """Was die Quelle für das Ziel hat, was davon fehlt und was dagegen spricht.

    paar: {ziel, quelle, von?, bis?}. grenze_ts: ältere Stunden löscht die geltende Regel gleich wieder, sie werden ausgelassen."""
    ziel, quelle = paar["ziel"], paar["quelle"]
    q, z = _meta(q_con, quelle), _meta(z_con, ziel)
    qs, zs = _stunden(q_con, q["id"]) if q else [], _stunden(z_con, z["id"]) if z else []
    erg = {"ziel": ziel, "quelle": quelle, "q": _spanne(q, qs), "z": _spanne(z, zs), "fehlend": 0, "von": None, "bis": None, "zu_alt": 0,
           "parallel": 0, "klassen": None, "sperre": _sperre(q if qs else None, z, ziel_da)}
    if erg["sperre"]:
        return erg
    da, spaet = set(zs), jetzt - 2 * STUNDE           # die letzten beiden Stunden schreibt HA selbst
    offen = [int(w[0]) for w in _werte(q_con, q["id"], paar.get("von") or 0, min(paar.get("bis") or spaet, spaet)) if w[0] not in da]
    neu = [t for t in offen if grenze_ts is None or t >= grenze_ts]
    erg.update(fehlend=len(neu), zu_alt=len(offen) - len(neu), parallel=len(da.intersection(qs)))
    if neu:
        erg.update(von=neu[0], bis=neu[-1])
    else:
        erg["sperre"] = ("Alle fehlenden Stunden sind älter, als die Regel dieser Entität erlaubt. Der nächste Löschlauf würde sie gleich wieder entfernen."
                         if erg["zu_alt"] else "Es fehlt nichts: Alle Stunden der Quelle sind schon vorhanden.")
    kq, kz = klassen.get(quelle), klassen.get(ziel)
    if kq and kz and kq != kz:
        erg["klassen"] = [kq, kz]
    return erg


def _mittel(werte: list[list[float | None]]) -> float | None:
    return round(sum(w[1] for w in werte) / len(werte), 4) if werte else None


def vorschau(q_con: sqlite3.Connection, z_con: sqlite3.Connection, erg: dict[str, Any]) -> dict[str, Any]:
    """Zwei Reihen für das Diagramm: vorhandene und zu übernehmende Werte, je Zeitfenster gemittelt. Dazu die Mittelwerte
    24 h vor und nach der Nahtstelle, damit ein Versatz zwischen altem und neuem Sensor auffällt."""
    q, z = _meta(q_con, erg["quelle"]), _meta(z_con, erg["ziel"])
    alt = _werte(z_con, z["id"], 0, time.time())
    da = {w[0] for w in alt}
    neu = [w for w in _werte(q_con, q["id"], erg["von"], erg["bis"]) if w[0] not in da]
    alle = [w[0] for w in alt[:1] + alt[-1:] + neu[:1] + neu[-1:]]
    von, bis = min(alle), max(alle) + STUNDE
    stunden = max(1, math.ceil((bis - von) / PUNKTE / STUNDE))
    fenster = (stunden if stunden <= 6 else math.ceil(stunden / 24) * 24) * STUNDE      # ganze Tage, sonst zackt der Tagesgang

    def reihe(werte: list[list[float | None]]) -> list[list[float]]:
        je: dict[int, list[float]] = {}
        for w in werte:
            je.setdefault(int((w[0] - von) // fenster), []).append(w[1])
        return [[round(von + (f + .5) * fenster), round(sum(v) / len(v), 4)] for f, v in sorted(je.items())]

    danach = [w for w in alt if neu and w[0] > neu[-1][0]]
    naht = None
    if danach and danach[0][0] - neu[-1][0] <= 7 * 86400:      # weit auseinander sagt der Vergleich nichts
        naht = {"zeit": danach[0][0], "vorher": _mittel([w for w in neu if w[0] > neu[-1][0] - 86400]),
                "nachher": _mittel([w for w in danach if w[0] < danach[0][0] + 86400])}
    return {"einheit": z["einheit"], "von": von, "bis": bis, "fenster": fenster, "alt": reihe(alt), "neu": reihe(neu), "naht": naht}


def rufe_import(daten: dict[str, Any], token: str, url: str = DIENST_URL) -> dict[str, Any]:
    """Ein Aufruf der Aktion import_statistics; liefert {ergaenzt, vorhanden}."""
    req = urllib.request.Request(url, data=json.dumps(daten).encode(), method="POST",
                                 headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=960) as r:
        return json.load(r)["service_response"]


def lade(pfad: str) -> dict[str, Any]:
    """Gemerkter Backup-Ordner und Protokoll der Übernahmen."""
    if not os.path.exists(pfad):
        return {"ordner": None, "laeufe": []}
    with open(pfad, encoding="utf-8") as f:
        return json.load(f)


class Uebernahme:
    """Übernimmt geprüfte Paare und zählt danach in der Datenbank nach. Ein abgebrochener Lauf lässt sich gefahrlos wiederholen,
    weil immer nur fehlende Stunden dazukommen."""

    def __init__(self, paare: list[dict[str, Any]], oeffne_quelle: Callable[[], sqlite3.Connection], db_pfad: str, protokoll: str, token: str,
                 herkunft: dict[str, Any], dienst: Callable[..., dict[str, Any]] = rufe_import) -> None:
        self.paare, self.oeffne_quelle, self.db, self.protokoll, self.token, self.dienst = paare, oeffne_quelle, db_pfad, protokoll, token, dienst
        self.abbruch = False
        self.lauf = {"start": time.time(), "ende": None, "status": "läuft", "fehler": None, **herkunft, "paare": []}
        self.fortschritt = {"stunden": 0, "geplant": sum(p["fehlend"] for p in paare), "aktuell": ""}

    def _speichere(self) -> None:
        """Stand des Laufs ins Protokoll; nach einem Absturz bleibt so sichtbar, was schon übernommen war."""
        stand = lade(self.protokoll)
        bericht.schreibe_json(self.protokoll, {**stand, "laeufe": [self.lauf, *(x for x in stand["laeufe"] if x["start"] != self.lauf["start"])]})

    def fuehre_aus(self) -> dict[str, Any]:
        q_con = self.oeffne_quelle()
        try:
            for p in self.paare:
                if self.abbruch:
                    break
                self._ein_paar(q_con, p)
                self._speichere()
            self.lauf["status"] = "abgebrochen" if self.abbruch else "fertig"
        except Exception as e:  # noqa: BLE001 – Fehler ins Protokoll, schon Übernommenes bleibt dort nachvollziehbar
            _LOG.exception("Übernahme abgebrochen")
            self.lauf.update(status="Fehler", fehler=str(e))
            raise
        finally:
            q_con.close()
            self.lauf["ende"] = time.time()
            self._speichere()
        return {"stunden": self.fortschritt["stunden"], "entitaeten": len(self.lauf["paare"])}

    def _vorhanden(self, ziel: str) -> set[int]:
        con = analyse.oeffne_ha_db(self.db)
        try:
            return set(_stunden(con, _meta(con, ziel)["id"]))
        finally:
            con.close()

    def _ein_paar(self, q_con: sqlite3.Connection, p: dict[str, Any]) -> None:
        self.fortschritt["aktuell"] = p["ziel"]
        q = _meta(q_con, p["quelle"])
        da = self._vorhanden(p["ziel"])
        werte = [w for w in _werte(q_con, q["id"], p["von"], p["bis"]) if w[0] not in da]
        eintrag = {"ziel": p["ziel"], "quelle": p["quelle"], "von": p["von"], "bis": p["bis"], "geplant": len(werte), "ergaenzt": 0, "geprueft": False}
        self.lauf["paare"].append(eintrag)
        for i in range(0, len(werte), PAKET):
            if self.abbruch:
                return
            teil = werte[i:i + PAKET]
            antwort = self.dienst({"statistic_id": p["ziel"], "einheit": q["einheit"], "mittelwertart": q["mittelwertart"], "werte": teil}, self.token)
            eintrag["ergaenzt"] += antwort["ergaenzt"]
            self.fortschritt["stunden"] += antwort["ergaenzt"]
        fehlt = {int(w[0]) for w in werte} - self._vorhanden(p["ziel"])
        if fehlt:
            raise QuelleFehler(f"Nach der Übernahme fehlen bei {p['ziel']} noch {len(fehlt)} Stunden. Bitte die Übernahme wiederholen.")
        eintrag["geprueft"] = True
        _LOG.info("Übernahme %s → %s: %d Stunden ergänzt", p["quelle"], p["ziel"], eintrag["ergaenzt"])
