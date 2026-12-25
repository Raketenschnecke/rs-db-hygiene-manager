"""Wiederherstellung und Datenumzug: fehlende Stunden der Langzeitstatistik aus einer Quelle in eine vorhandene Entität übernehmen.

Quelle ist die laufende Datenbank (Umzug von einer anderen Entität) oder eine aus einem Backup herausgezogene (backupquelle.py).
Vorhandene Stunden bleiben immer unverändert. Die App liest nur; Home Assistant schreibt selbst, über den WebSocket-Befehl
recorder/import_statistics. Er würde vorhandene Stunden überschreiben und eine fremde Einheit übernehmen, deshalb schickt die App nur
fehlende Stunden und immer die Metadaten des Ziels.
"""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
import difflib
import json
import logging
import math
import os
import sqlite3
import time
from typing import Any, Callable

import aiohttp

import analyse
import aufzeichnung
import bericht

_LOG = logging.getLogger("wiederherstellung")

STUNDE = 3600
PAKET = 5000            # Stunden je Aufruf: rund 0,6 MB, HA nimmt höchstens 4 MB je Nachricht an
TIMEOUT_S = 60          # Antwort auf einen Aufruf; geschrieben wird erst danach in der Warteschlange des Recorders
WARTEN_S = 900          # So lange darf der Recorder zum Schreiben brauchen (z. B. während eines Repack)
PAARE_MAX = 500
SUCHE_MAX = 50
AEHNLICH = 0.75         # ab dieser Ähnlichkeit (0 bis 1) schlägt die App einen anderen Namen vor
PUNKTE = 400
SPERRE_ZAEHLER = "Zähler (Strom, Gas, Wasser …) werden noch nicht unterstützt: Alte und neue Zählerstände passen nicht zusammen."
SPERRE_WINKEL = "Winkel wie die Windrichtung werden nicht unterstützt: Home Assistant nimmt ihre Gewichtung beim Import nicht an."
ARITHMETISCH = 1        # mean_type: 0 = ohne Mittelwert, 1 = normaler Mittelwert, 2 = Winkel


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
    """Übernehmbare Stunden [Beginn, Mittel, Minimum, Maximum] von `von` bis `bis` (Beginn der letzten Stunde)."""
    return [list(z) for z in con.execute(
        "SELECT start_ts, mean, min, max FROM statistics WHERE metadata_id = ? AND start_ts BETWEEN ? AND ? ORDER BY start_ts",
        (meta_id, von, bis)) if z[1] is not None and z[0] % STUNDE == 0 and all(v is None or math.isfinite(v) for v in z)]


def einheit_gleich(a: str | None, b: str | None) -> bool:
    """Gleiche Einheit? Das Mikro-Zeichen gibt es zweimal in Unicode, ältere Statistiken nutzen die andere Form."""
    return (a or "").replace("\u00b5", "\u03bc") == (b or "").replace("\u00b5", "\u03bc")


def _spanne(meta: dict[str, Any] | None, stunden: list[int]) -> dict[str, Any] | None:
    if not stunden:
        return None
    return {"von": stunden[0], "bis": stunden[-1], "stunden": len(stunden), "einheit": meta["einheit"]}


def ziel_sperre(z: dict[str, Any] | None, ziel_da: bool) -> str | None:
    """Warum für dieses Ziel keine Quelle passen kann, egal welche."""
    if not ziel_da:
        return "Diese Entität gibt es in Home Assistant nicht. Lege sie zuerst wieder an, dann lassen sich ihre Daten übernehmen."
    if z is None:
        return "Für diese Entität führt Home Assistant keine Langzeitdaten (z. B. Schalter, Texte oder ganz neue Sensoren). Eine Übernahme ist nicht möglich."
    if z["zaehler"]:
        return SPERRE_ZAEHLER
    if z["mittelwertart"] != ARITHMETISCH:
        return SPERRE_WINKEL
    return None


def _sperre(q: dict[str, Any] | None, z: dict[str, Any] | None, ziel_da: bool) -> str | None:
    """Erster Grund, der die Übernahme ausschließt. HA prüft das beim Import nicht und übernähme sogar die fremde Einheit."""
    if grund := ziel_sperre(z, ziel_da):
        return grund
    if q is None:
        return "In der Importquelle gibt es zu dieser Entität keine Langzeitdaten."
    if q["zaehler"]:
        return SPERRE_ZAEHLER
    if q["mittelwertart"] != ARITHMETISCH:
        return SPERRE_WINKEL
    if not einheit_gleich(q["einheit"], z["einheit"]):
        return f"Die Einheiten passen nicht zusammen: Importquelle {q['einheit'] or 'ohne'}, Ziel {z['einheit'] or 'ohne'}."
    return None


def ziele(con: sqlite3.Connection, ids: list[str], in_ha: set[str]) -> dict[str, str | None]:
    """{Entität: Grund, warum sie als Ziel ausscheidet, oder None}"""
    return {i: ziel_sperre(_meta(con, i), i in in_ha) for i in ids}


def _aehnlich(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()


def _passende(q_con: sqlite3.Connection, einheit: str | None, text: str = "") -> list[tuple[int, str]]:
    """[(id, statistic_id)] der Quelle, die sich übernehmen lassen: normaler Mittelwert, kein Zähler, gleiche Einheit."""
    art = "mean_type" if "mean_type" in _spalten(q_con, "statistics_meta") else "has_mean"
    return [(mid, sid) for mid, sid, e in q_con.execute(
        f"SELECT id, statistic_id, unit_of_measurement FROM statistics_meta WHERE source = 'recorder' AND {art} = ? AND COALESCE(has_sum, 0) = 0 "
        "AND instr(statistic_id, ?) > 0", (ARITHMETISCH, text)) if einheit_gleich(e, einheit)]


def _zeitraum(con: sqlite3.Connection, meta_id: int) -> tuple[float | None, float | None]:
    return tuple(con.execute(f"SELECT {f}(start_ts) FROM statistics WHERE metadata_id = ?", (meta_id,)).fetchone()[0] for f in ("MIN", "MAX"))


def quellen(q_con: sqlite3.Connection, z_con: sqlite3.Connection, ziel: str, text: str, klassen: dict[str, str], selbst: bool) -> dict[str, Any]:
    """Vorschläge für „Daten von“, beste zuerst, höchstens SUCHE_MAX. selbst: Das Ziel darf seine eigene Quelle sein (Backup)."""
    z, text = _meta(z_con, ziel), text.strip().lower()
    if z is None:
        return {"treffer": [], "mehr": False, "einheit": None}
    klasse = klassen.get(ziel)

    def rang(kandidat: tuple[int, str]) -> tuple[Any, ...]:
        sid = kandidat[1]
        name = sid.partition(".")[2]
        stelle = 0 if sid.startswith(text) or name.startswith(text) else 1 if f"_{text}" in name else 2
        return sid != ziel, stelle, bool(klasse and klassen.get(sid)) and klassen[sid] != klasse, -_aehnlich(ziel, sid), sid

    treffer: list[dict[str, Any]] = []
    for mid, sid in sorted((k for k in _passende(q_con, z["einheit"], text) if selbst or k[1] != ziel), key=rang):
        von, bis = _zeitraum(q_con, mid)
        if von is None:
            continue
        if len(treffer) == SUCHE_MAX:
            return {"treffer": treffer, "mehr": True, "einheit": z["einheit"]}
        treffer.append({"entity_id": sid, "von": von, "bis": bis})
    return {"treffer": treffer, "mehr": False, "einheit": z["einheit"]}


def aehnliche(q_con: sqlite3.Connection, z_con: sqlite3.Connection, ziel: str) -> list[str]:
    """Bis zu drei ähnlich heißende Entitäten der Quelle, falls das Ziel dort unter anderem Namen steht."""
    z = _meta(z_con, ziel)
    nah = sorted(((_aehnlich(ziel, sid), sid, mid) for mid, sid in _passende(q_con, z["einheit"])), reverse=True) if z else []
    return [sid for wert, sid, mid in nah[:10] if wert >= AEHNLICH and _zeitraum(q_con, mid)[0] is not None][:3]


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
        erg["vollstaendig"] = not erg["zu_alt"]
        erg["sperre"] = ("Alle fehlenden Stunden sind älter, als die Regel dieser Entität erlaubt. Der nächste Löschlauf würde sie gleich wieder entfernen."
                         if erg["zu_alt"] else "Es fehlt nichts: Alle Stunden der Importquelle sind schon vorhanden.")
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


async def importiere(ws: Any, token: str, ziel: str, einheit: str | None, werte: list[list[float | None]]) -> None:
    """Übergibt fehlende Stunden an HA. Die Metadaten des Ziels kommen frisch von HA und gehen unverändert zurück."""
    async def befehl(nr: int, art: str, **daten: Any) -> Any:
        await ws.send_json({"id": nr, "type": art, **daten})
        antwort = await ws.receive_json()
        if not antwort["success"]:
            raise QuelleFehler(f"Home Assistant hat die Übernahme abgelehnt: {antwort['error']['message']}")
        return antwort["result"]

    await aufzeichnung.melde_an(ws, token)
    meta = next((m for m in await befehl(1, "recorder/get_statistics_metadata", statistic_ids=[ziel]) if m["statistic_id"] == ziel), None)
    if (meta is None or meta["source"] != "recorder" or meta["has_sum"] or meta["mean_type"] != ARITHMETISCH
            or not einheit_gleich(meta["statistics_unit_of_measurement"], einheit)):
        raise QuelleFehler(f"Die Statistik von {ziel} hat sich seit der Prüfung geändert. Bitte neu prüfen.")
    await befehl(2, "recorder/import_statistics",
                 metadata={**{k: meta[k] for k in ("statistic_id", "source", "name", "has_sum", "mean_type", "unit_class")},
                           "unit_of_measurement": meta["statistics_unit_of_measurement"]},
                 stats=[{"start": datetime.fromtimestamp(w[0], tz=timezone.utc).isoformat(),
                         **{k: v for k, v in zip(("mean", "min", "max"), w[1:], strict=True) if v is not None}} for w in werte])


def rufe_import(token: str, ziel: str, einheit: str | None, werte: list[list[float | None]]) -> None:
    """Ein Aufruf an HA. Läuft in einem Arbeitsthread ohne Event-Loop."""
    async def rufe() -> None:
        async with asyncio.timeout(TIMEOUT_S), aiohttp.ClientSession() as sitzung, sitzung.ws_connect(aufzeichnung.URL) as ws:
            await importiere(ws, token, ziel, einheit, werte)
    asyncio.run(rufe())


def lade(pfad: str) -> dict[str, Any]:
    """Zuletzt gelesenes Backup und Protokoll der Übernahmen."""
    if not os.path.exists(pfad):
        return {"ordner": None, "datei": None, "laeufe": []}
    with open(pfad, encoding="utf-8") as f:
        return json.load(f)


class Uebernahme:
    """Übernimmt geprüfte Paare und zählt danach in der Datenbank nach. Ein abgebrochener Lauf lässt sich gefahrlos wiederholen,
    weil immer nur fehlende Stunden dazukommen."""

    def __init__(self, paare: list[dict[str, Any]], oeffne_quelle: Callable[[], sqlite3.Connection], db_pfad: str, protokoll: str, token: str,
                 herkunft: dict[str, Any], dienst: Callable[..., None] = rufe_import) -> None:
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

    def _warte(self, ziel: str, stunden: set[int]) -> None:
        """Wartet, bis der Recorder alle Stunden geschrieben hat: HA bestätigt nur die Annahme, nicht das Schreiben."""
        ende = time.monotonic() + WARTEN_S
        while fehlt := stunden - self._vorhanden(ziel):
            if time.monotonic() > ende:
                raise QuelleFehler(f"Nach der Übernahme fehlen bei {ziel} noch {len(fehlt)} Stunden. Bitte die Übernahme wiederholen.")
            time.sleep(.5)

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
            da = self._vorhanden(p["ziel"])         # unmittelbar vor dem Schreiben, HA würde Vorhandenes überschreiben
            teil = [w for w in werte[i:i + PAKET] if w[0] not in da]
            if teil:
                self.dienst(self.token, p["ziel"], q["einheit"], teil)
                self._warte(p["ziel"], {int(w[0]) for w in teil})
            eintrag["ergaenzt"] += len(teil)
            self.fortschritt["stunden"] += len(teil)
        eintrag["geprueft"] = True
        _LOG.info("Übernahme %s → %s: %d Stunden ergänzt", p["quelle"], p["ziel"], eintrag["ergaenzt"])
