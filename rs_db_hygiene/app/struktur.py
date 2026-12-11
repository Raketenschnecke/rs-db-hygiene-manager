"""Datenbank-Struktur: Tagesstand der Recorder-Tabellen für den Reiter Dashboard (struktur.db unter /data).

Je lokalem Kalendertag ein Stand als JSON (der letzte Lauf des Tages gewinnt):
  zeilen       Zeilen je Tabelle – states, statistics, statistics_short_term und events aus den Tageszahlen der Analyse
               (kein zweiter Durchlauf), die übrigen per COUNT(*) (kleine Tabellen, Bruchteile einer Sekunde)
  bytes        Platz je Tabelle, getrennt nach Daten und Indizes, aus der virtuellen Tabelle dbstat (ca. 12 s bei 11 GB)
  datei        Seitengröße, Seiten, freie Seiten, ungenutzte Bytes in belegten Seiten (dbstat unused; fehlt ohne dbstat)
  zeitraum     ältester und jüngster Zeitstempel der vier großen Tabellen (MIN/MAX über die Zeitindizes)
  details      Domains der Entitäten, häufigste Event-Typen und Einheiten, Attributlänge, Schema-Versionen, Läufe
  planer       Zeilenzahlen aus sqlite_stat1 (Statistik des Abfrageplaners) zum Vergleich mit den echten Zahlen

Wie zuwachs.db wird die Datei nur fortgeschrieben; Stände älter als die Speicherdauer der Zuwachsdaten entfallen.
Nur Standardbibliothek; die HA-Datenbank wird nur lesend benutzt (Verbindung kommt von der Analyse oder per --db).

Test ohne Add-on:  python3 struktur.py --db /homeassistant/home-assistant_v2.db --ziel /tmp/struktur.db
"""
import json
import logging
import os
import sqlite3
import time

import zuwachs

_LOG = logging.getLogger("struktur")
TABELLEN = ("states_meta", "states", "state_attributes", "event_types", "events", "event_data", "statistics_meta",
            "statistics", "statistics_short_term", "recorder_runs", "statistics_runs", "schema_changes", "migration_changes")
# Zeitspalte mit Index je großer Tabelle
ZEITSPALTE = {"states": "last_updated_ts", "events": "time_fired_ts", "statistics": "start_ts", "statistics_short_term": "start_ts"}

# Spalten, die die Kästen im Dashboard zeigen: Tabelle -> (Primärschlüssel, [(Anzeigename, [Spalten])]); Größe je Spalte
# wird aus einer Stichprobe der jüngsten Zeilen hochgerechnet (dbstat kennt nur Tabellen und Indizes, keine Spalten)
SPALTEN = {
    "states_meta": ("metadata_id", [("metadata_id", ["metadata_id"]), ("entity_id", ["entity_id"])]),
    "states": ("state_id", [(c, [c]) for c in ("state_id", "metadata_id", "attributes_id", "old_state_id", "state", "last_updated_ts",
                                                "last_changed_ts", "last_reported_ts", "context_id_bin")]),
    "state_attributes": ("attributes_id", [(c, [c]) for c in ("attributes_id", "hash", "shared_attrs")]),
    "event_types": ("event_type_id", [(c, [c]) for c in ("event_type_id", "event_type")]),
    "events": ("event_id", [(c, [c]) for c in ("event_id", "event_type_id", "data_id", "time_fired_ts", "origin_idx", "context_id_bin",
                                                "context_user_id_bin", "context_parent_id_bin")]),
    "event_data": ("data_id", [(c, [c]) for c in ("data_id", "hash", "shared_data")]),
    "statistics_meta": ("id", [("id", ["id"]), ("statistic_id", ["statistic_id"]), ("source", ["source"]),
                               ("unit_of_measurement", ["unit_of_measurement"]), ("mean_type", ["mean_type"]), ("has_sum", ["has_sum"]),
                               ("name, unit_class", ["name", "unit_class"])]),
}
for _t in ("statistics", "statistics_short_term"):
    SPALTEN[_t] = ("id", [("id", ["id"]), ("metadata_id", ["metadata_id"]), ("start_ts", ["start_ts"]),
                          ("mean / min / max", ["mean", "mean_weight", "min", "max"]), ("state", ["state"]), ("sum", ["sum"]),
                          ("last_reset_ts", ["last_reset_ts"])])
STICHPROBE = 100000      # jüngste Zeilen je Tabelle für die Spaltengrößen

SCHEMA = """
CREATE TABLE IF NOT EXISTS info (schluessel TEXT PRIMARY KEY, wert TEXT);
CREATE TABLE IF NOT EXISTS stand (tag INTEGER PRIMARY KEY, zeit REAL NOT NULL, daten TEXT NOT NULL);
"""


def _bytes(ha):
    """Platz je Tabelle aus dbstat: {tabelle: {daten, indizes, ungenutzt, index: {name: bytes}}} – Indizes ihrer Tabelle
    zugeordnet; ungenutzt = Lücken in den Seiten von Tabelle und Indizes, die erst ein Repack (VACUUM) freigibt."""
    zu = {n: t for n, t in ha.execute("SELECT name, tbl_name FROM sqlite_schema WHERE type IN ('table', 'index')")}
    out = {}
    for name, groesse, ungenutzt in ha.execute("SELECT name, SUM(pgsize), SUM(unused) FROM dbstat GROUP BY name"):
        tab = zu.get(name, name)
        e = out.setdefault(tab, {"daten": 0, "indizes": 0, "ungenutzt": 0, "index": {}})
        e["ungenutzt"] += ungenutzt or 0
        if name == tab:
            e["daten"] += groesse
        else:
            e["indizes"] += groesse
            e["index"][name] = groesse
    return out


def _feldgroesse(c):
    """SQL-Ausdruck: Bytes, die der Wert c im Datensatz belegt (SQLite-Serientypen; Text/Blob = Länge)."""
    return (f"CASE typeof({c}) WHEN 'null' THEN 0 WHEN 'real' THEN 8 WHEN 'integer' THEN CASE "
            f"WHEN {c} BETWEEN -128 AND 127 THEN 1 WHEN {c} BETWEEN -32768 AND 32767 THEN 2 "
            f"WHEN {c} BETWEEN -8388608 AND 8388607 THEN 3 WHEN {c} BETWEEN -2147483648 AND 2147483647 THEN 4 "
            f"WHEN {c} BETWEEN -140737488355328 AND 140737488355327 THEN 6 ELSE 8 END "
            f"ELSE LENGTH(CAST({c} AS BLOB)) END")


def _spalten(ha, zeilen):
    """Geschätzte Bytes je angezeigter Spalte: {tabelle: {name: bytes}}; Stichprobe der jüngsten Zeilen × Zeilenzahl der Tabelle.
    Ohne Index; die Summe liegt knapp unter dem Platz der Tabelle (Datensatzköpfe, Seitenreste, Indizes fehlen)."""
    out = {}
    for tab, (pk, felder) in SPALTEN.items():
        n = zeilen.get(tab)
        if not n:
            continue
        vorhanden = {r[1] for r in ha.execute(f"PRAGMA table_info({tab})")}
        auswahl = [(name, [c for c in cols if c in vorhanden]) for name, cols in felder]
        auswahl = [(name, cols) for name, cols in auswahl if cols]
        if not auswahl:
            continue
        summen = ", ".join("SUM(" + " + ".join(_feldgroesse(c) for c in cols) + ")" for _, cols in auswahl)
        grenze = ha.execute(f"SELECT MAX({pk}) FROM {tab}").fetchone()[0] - STICHPROBE
        row = ha.execute(f"SELECT COUNT(*), {summen} FROM {tab} WHERE {pk} > ?", (grenze,)).fetchone()
        if not row[0]:
            continue
        faktor = n / row[0]
        out[tab] = {name: int(round((row[1 + i] or 0) * faktor)) for i, (name, _) in enumerate(auswahl)}
    return out


def _planer(ha):
    """Zeilenzahl je Tabelle laut sqlite_stat1 (erste Zahl der Spalte stat); leer, wenn nie ANALYZE lief."""
    try:
        zeilen = ha.execute("SELECT tbl, MAX(CAST(stat AS INTEGER)) FROM sqlite_stat1 GROUP BY tbl").fetchall()
    except sqlite3.Error:
        return {}
    return {t: n for t, n in zeilen if n}


def erfasse(ha, ziel_pfad, zeilen=None, extra=None, monate=None, tag=None):
    """Stand der Datenbank erfassen und in ziel_pfad fortschreiben. ha: lesende Verbindung zur HA-Datenbank.

    zeilen: bereits bekannte Zeilenzahlen (z. B. aus der Analyse); fehlende Tabellen werden gezählt.
    extra: zusätzliche Werte für details (z. B. Zahl der Statistik-IDs mit 5-Min-Werten).
    tag: lokaler Kalendertag, unter dem der Stand gespeichert wird (der Tag, an dem die Analyse gestartet ist –
    die Analyse um 23:55 bleibt so beim alten Tag, auch wenn sie erst nach Mitternacht fertig wird); None = Tag beim Speichern.
    Liefert den Stand als dict."""
    start = time.time()
    zeilen = dict(zeilen or {})
    vorhanden = {n for (n,) in ha.execute("SELECT name FROM sqlite_schema WHERE type = 'table'")}
    for t in TABELLEN:
        if t in vorhanden and t not in zeilen:
            zeilen[t] = ha.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
    zeitraum = {}
    for t, sp in ZEITSPALTE.items():
        if t in vorhanden:
            zeitraum[t] = list(ha.execute(f"SELECT MIN({sp}), MAX({sp}) FROM {t}").fetchone())

    d = dict(extra or {})
    domains = {}
    for (eid,) in ha.execute("SELECT entity_id FROM states_meta"):
        dom = (eid or "").split(".", 1)[0]
        domains[dom] = domains.get(dom, 0) + 1
    d["domains"] = sorted(domains.items(), key=lambda x: -x[1])
    d["event_typen"] = ha.execute(
        "SELECT t.event_type, COUNT(e.event_id) n FROM event_types t LEFT JOIN events e ON e.event_type_id = t.event_type_id "
        "GROUP BY t.event_type_id ORDER BY n DESC").fetchall()
    d["einheiten"] = ha.execute("SELECT COALESCE(unit_of_measurement, ''), COUNT(*) FROM statistics_meta GROUP BY 1 "
                                "ORDER BY 2 DESC LIMIT 6").fetchall()
    d["mit_sum"] = ha.execute("SELECT COUNT(*) FROM statistics_meta WHERE has_sum").fetchone()[0]
    d["quellen"] = ha.execute("SELECT source, COUNT(*) FROM statistics_meta GROUP BY 1 ORDER BY 2 DESC").fetchall()
    d["attr_laenge"] = list(ha.execute("SELECT AVG(LENGTH(shared_attrs)), MAX(LENGTH(shared_attrs)) FROM state_attributes").fetchone())
    d["schema"] = ha.execute("SELECT schema_version, changed FROM schema_changes ORDER BY change_id").fetchall()
    d["recorder_unsauber"] = ha.execute("SELECT COUNT(*) FROM recorder_runs WHERE closed_incorrect").fetchone()[0]
    d["max_state_id"] = ha.execute("SELECT MAX(state_id) FROM states").fetchone()[0]

    t_dbstat = time.time()
    try:
        groessen = _bytes(ha)
    except sqlite3.Error as e:                     # dbstat fehlt in manchen SQLite-Builds – dann ohne Platz je Tabelle
        _LOG.warning("Dbstat nicht verfügbar: %s", e)
        groessen = {}
    t_dbstat = time.time() - t_dbstat

    t_spalten = time.time()
    try:
        spalten = _spalten(ha, zeilen)
    except sqlite3.Error as e:                     # Zusatzanzeige – ohne Stichprobe zeigt das Dashboard keine Spaltenbalken
        _LOG.warning("Spaltengrößen nicht erfasst: %s", e)
        spalten = {}
    t_spalten = time.time() - t_spalten

    seite = ha.execute("PRAGMA page_size").fetchone()[0]
    datei = {"seite": seite, "seiten": ha.execute("PRAGMA page_count").fetchone()[0],
             "frei": ha.execute("PRAGMA freelist_count").fetchone()[0]}
    if groessen:
        datei["ungenutzt"] = sum(t["ungenutzt"] for t in groessen.values())
    jetzt = time.time()
    stand = {"zeit": jetzt, "zeilen": zeilen, "bytes": groessen, "spalten": spalten, "datei": datei, "zeitraum": zeitraum,
             "details": d, "planer": _planer(ha), "dauer_s": round(jetzt - start, 1), "dbstat_s": round(t_dbstat, 1), "spalten_s": round(t_spalten, 1)}

    heute = int((jetzt + time.localtime(jetzt).tm_gmtoff) // 86400) if tag is None else int(tag)   # lokaler Kalendertag wie analyse.lokaler_tag
    con = sqlite3.connect(ziel_pfad)
    try:
        con.executescript(SCHEMA)
        con.execute("INSERT OR REPLACE INTO stand VALUES (?,?,?)", (heute, jetzt, json.dumps(stand, separators=(",", ":"))))
        grenze = zuwachs.grenze_tag(heute, zuwachs.ZUWACHS_MONATE if monate is None else monate)
        if grenze is not None:
            con.execute("DELETE FROM stand WHERE tag < ?", (grenze,))
        con.commit()
    finally:
        con.close()
    _LOG.info("Struktur erfasst in %.1f s (dbstat %.1f s)", stand["dauer_s"], t_dbstat)
    return stand


_REPACK_CACHE = {}                 # (Pfad, mtime) → Antwort; nur der letzte Eintrag bleibt


def repack_potenzial(pfad):
    """Platz, den ein Repack (VACUUM) laut letztem Stand freigäbe: freie Seiten plus Lücken in belegten Seiten.
    {bytes, frei_bytes, ungenutzt_bytes, zeit} oder None ohne Stand bzw. ohne Messung der Lücken (Stand älterer Version,
    dbstat fehlte). Wird bei jedem Statusabruf der Integration gelesen, daher nach Änderungszeit der Datei zwischengespeichert."""
    if not os.path.exists(pfad):
        return None
    schluessel = (pfad, os.path.getmtime(pfad))
    if schluessel in _REPACK_CACHE:
        return _REPACK_CACHE[schluessel]
    try:
        con = sqlite3.connect(f"file:{pfad}?mode=ro", uri=True)
        try:
            zeile = con.execute("SELECT daten FROM stand ORDER BY tag DESC LIMIT 1").fetchone()
        finally:
            con.close()
    except sqlite3.Error as e:                     # Analyse schreibt gerade – der Status für HA darf daran nicht scheitern
        _LOG.debug("Repack-Potenzial nicht lesbar: %s", e)
        return next(iter(_REPACK_CACHE.values()), None)
    erg = None
    if zeile:
        s = json.loads(zeile[0])
        dt = s.get("datei") or {}
        if dt.get("ungenutzt") is not None:
            frei = dt["seite"] * dt["frei"]
            erg = {"bytes": frei + dt["ungenutzt"], "frei_bytes": frei, "ungenutzt_bytes": dt["ungenutzt"], "zeit": s["zeit"]}
    _REPACK_CACHE.clear()
    _REPACK_CACHE[schluessel] = erg
    return erg


def lies(pfad):
    """Letzter Stand und der Stand davor (für die Veränderung): {stand, vorher, tage}; stand None ohne Daten."""
    if not os.path.exists(pfad):
        return {"stand": None, "vorher": None, "tage": 0}
    con = sqlite3.connect(f"file:{pfad}?mode=ro", uri=True)
    try:
        zeilen = con.execute("SELECT tag, daten FROM stand ORDER BY tag DESC LIMIT 2").fetchall()
        tage = con.execute("SELECT COUNT(*) FROM stand").fetchone()[0]
    finally:
        con.close()
    erg = {"stand": None, "vorher": None, "tage": tage}
    if zeilen:
        erg["stand"] = {"tag": zeilen[0][0], **json.loads(zeilen[0][1])}
    if len(zeilen) > 1:
        erg["vorher"] = {"tag": zeilen[1][0], **json.loads(zeilen[1][1])}
    return erg


# Verlauf für die Sparklines der Kacheln (Zeile Bestand) – Speicherbedarf je Kachelspalte und Tag
# Spalte → (Tabellen, deren Platz samt Indizes zählt; Zähltabelle; Festwert Bytes je Zeile, wenn dbstat an dem Tag fehlte)
# Gleiche Abgrenzung wie bytewerte.zeilengroessen (Events samt event_data), aber mit dem Platz des jeweiligen Tages –
# kein Wert von heute fließt in die Vortage ein.
VERLAUF_SPALTEN = {"states": (("states",), "states", 181), "kurz": (("statistics_short_term",), "statistics_short_term", 82),
                   "attr": (("state_attributes",), "state_attributes", None), "lts": (("statistics",), "statistics", 79),
                   "events": (("events", "event_data"), "events", 145)}
VERLAUF_MAX_TAGE = 400
_VERLAUF_CACHE = {}                # (Pfad, mtime, Tage, gestern) → Antwort; nur der letzte Eintrag bleibt


def _verlauf_bytes(stand):
    """Speicherbedarf je Kachelspalte aus einem Tagesstand: Platz laut dbstat; fehlt er, Zeilen × Festwert (Attribute: None)."""
    b, z = stand.get("bytes") or {}, stand.get("zeilen") or {}
    out = {}
    for k, (tabs, zaehl, fest) in VERLAUF_SPALTEN.items():
        if all(x in b for x in tabs):
            out[k] = sum((b[x].get("daten") or 0) + (b[x].get("indizes") or 0) for x in tabs)
        else:
            out[k] = z[zaehl] * fest if fest and isinstance(z.get(zaehl), (int, float)) else None
    return out


def verlauf(pfad, tage=30, jetzt=None):
    """Speicherbedarf je Kachelspalte der `tage` abgeschlossenen Tage bis gestern als [{tag, bytes: {spalte: n}}],
    älteste zuerst.
    Der laufende Tag zählt nie mit: ein Tag ist erst nach seinem Ende vollständig.
    `bis` = gestern (lokaler Kalendertag wie in erfasse). Lücken (Tage ohne Analyse) fehlen in der Liste; die Oberfläche setzt sie
    über die Tageszahl ein. [] ohne Datei."""
    tage = max(1, min(VERLAUF_MAX_TAGE, int(tage)))
    jetzt = time.time() if jetzt is None else jetzt
    bis = int((jetzt + time.localtime(jetzt).tm_gmtoff) // 86400) - 1      # gestern, lokaler Kalendertag
    if not os.path.exists(pfad):
        return {"tage": tage, "bis": bis, "staende": []}
    schluessel = (pfad, os.path.getmtime(pfad), tage, bis)
    if schluessel in _VERLAUF_CACHE:
        return _VERLAUF_CACHE[schluessel]
    try:
        con = sqlite3.connect(f"file:{pfad}?mode=ro", uri=True)
        try:
            zeilen = con.execute("SELECT tag, daten FROM stand WHERE tag > ? AND tag <= ? ORDER BY tag", (bis - tage, bis)).fetchall()
        finally:
            con.close()
    except sqlite3.Error as e:                     # Zusatzanzeige – ohne Verlauf zeigen die Kacheln nur keine Sparkline
        _LOG.warning("Verlauf nicht lesbar: %s", e)
        return {"tage": tage, "bis": bis, "staende": []}
    staende = []
    for tag, z in zeilen:
        try:
            s = json.loads(z or "{}")
            staende.append({"tag": tag, "bytes": _verlauf_bytes(s if isinstance(s, dict) else {})})
        except (ValueError, TypeError, AttributeError):
            continue
    erg = {"tage": tage, "bis": bis, "staende": staende}
    _VERLAUF_CACHE.clear()
    _VERLAUF_CACHE[schluessel] = erg
    return erg


if __name__ == "__main__":
    import argparse
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    p = argparse.ArgumentParser()
    p.add_argument("--db", required=True)
    p.add_argument("--ziel", required=True)
    arg = p.parse_args()
    verbindung = sqlite3.connect(f"file:{arg.db}?mode=ro", uri=True, timeout=60)
    verbindung.execute("PRAGMA query_only = 1")
    s = erfasse(verbindung, arg.ziel)
    verbindung.close()
    print(json.dumps({k: s[k] for k in ("zeilen", "datei", "dauer_s", "dbstat_s", "spalten_s", "spalten")}, indent=1))
