"""Bytes je Zeile der Recorder-Tabellen – Schätzwerte für Prognose, Löschmenge, Empfehlungen, Verursacher und Statusbericht.

Eigenes Modul. Gelesen von probelauf, optimierung, verlauf, verursacher, bericht und main.
Die Werte B_… ändern sich zur Laufzeit (messwerte_setzen); andere Module lesen sie deshalb immer als bytewerte.B_…
und nie per „from bytewerte import …“ (das würde den Festwert einfrieren).
"""
import os

import struktur

# Messwerte vom 10.10.2026 (dbstat bzw. Tabellengröße / Zeilen), siehe README
B_STATE = 181          # states-Zeile inkl. Indizes
B_ATTR_FAKTOR = 1.15   # state_attributes inkl. Index / Nutzdaten
B_ATTR_FALLBACK = 59   # Ø Attributanteil je State-Zeile, solange keine Attribut-Analyse vorliegt
B_KURZ = 82            # statistics_short_term-Zeile inkl. Indizes
B_LTS = 79             # statistics-Zeile inkl. Indizes
B_EVENT = 145          # events + event_data inkl. Indizes
KURZ_PRO_TAG = 288     # 5-Min-Statistik
LTS_PRO_TAG = 24       # Stundenstatistik

# Die Festwerte oben sind nur noch der Rückfall. Liegt ein Stand in struktur.db vor (Analyse, Schritt 7), rechnen
# Prognose, Löschmenge und Empfehlungen mit den dort gemessenen Größen je Zeile (Tabelle samt Indizes ÷ Zeilen).
# messwerte_setzen() setzt die Modulwerte; alle Module lesen sie als bytewerte.B_… und folgen damit.
VORGABE = {"B_STATE": B_STATE, "B_KURZ": B_KURZ, "B_LTS": B_LTS, "B_EVENT": B_EVENT, "B_ATTR_FAKTOR": B_ATTR_FAKTOR}
GRENZEN = {"B_STATE": (40, 2000), "B_KURZ": (20, 1000), "B_LTS": (20, 1000), "B_EVENT": (30, 5000), "B_ATTR_FAKTOR": (1.0, 3.0)}
MIN_ZEILEN = 10000     # darunter ist eine Messung zu unsicher – dann gilt der Festwert
MESSUNG = {"quelle": "fest", "zeit": None, "werte": dict(VORGABE), "fest": []}
_MESS_MTIME = [None]


def gewichte():
    """Bytes je Zeile (inkl. Indizes) je Tabelle – zur Laufzeit, damit gemessene Zeilengrößen (messwerte_setzen) gelten."""
    return {"states": B_STATE, "kurz": B_KURZ, "lts": B_LTS,
            "attr": B_ATTR_FALLBACK * B_ATTR_FAKTOR, "events": B_EVENT}


def zeilengroessen(stand):
    """Größen je Zeile aus einem Stand von struktur.db: {name: wert}, nur plausible Messwerte (siehe GRENZEN, MIN_ZEILEN)."""
    b, z, d = stand.get("bytes") or {}, stand.get("zeilen") or {}, stand.get("details") or {}
    platz = lambda t: (b[t]["daten"] + b[t]["indizes"]) if t in b else None
    def je_zeile(bytes_, zeilen):
        return bytes_ / zeilen if bytes_ and zeilen and zeilen >= MIN_ZEILEN else None
    roh = {"B_STATE": je_zeile(platz("states"), z.get("states")),
           "B_KURZ": je_zeile(platz("statistics_short_term"), z.get("statistics_short_term")),
           "B_LTS": je_zeile(platz("statistics"), z.get("statistics")),
           # wie der Festwert: events und event_data samt Indizes je Event-Zeile
           "B_EVENT": je_zeile((platz("events") or 0) + (platz("event_data") or 0) or None, z.get("events"))}
    # Attribute: Platz samt Index ÷ Nutzdaten (mittlere JSON-Länge × Zeilen) – Faktor auf die Bytes der Attribut-Analyse
    al = (d.get("attr_laenge") or [None])[0]
    nutz = al * z["state_attributes"] if al and z.get("state_attributes", 0) >= MIN_ZEILEN else None
    roh["B_ATTR_FAKTOR"] = platz("state_attributes") / nutz if nutz and platz("state_attributes") else None
    return {k: (round(v) if k != "B_ATTR_FAKTOR" else round(v, 3)) for k, v in roh.items()
            if v is not None and GRENZEN[k][0] <= v <= GRENZEN[k][1]}


def messwerte_setzen(struktur_pfad):
    """Modulwerte B_… aus dem letzten Stand in struktur.db setzen (nur bei geänderter Datei neu gelesen).
    Fehlende oder unplausible Werte bleiben beim Festwert; MESSUNG beschreibt, was gilt. Liefert True bei einer Änderung."""
    mtime = os.path.getmtime(struktur_pfad) if os.path.exists(struktur_pfad) else 0
    if mtime == _MESS_MTIME[0]:
        return False
    _MESS_MTIME[0] = mtime
    gemessen, zeit = {}, None
    if mtime:
        try:
            stand = struktur.lies(struktur_pfad)["stand"] or {}
            gemessen, zeit = zeilengroessen(stand), stand.get("zeit")
        except Exception:  # noqa: BLE001 – ohne Messung gelten die Festwerte
            gemessen = {}
    werte = {**VORGABE, **gemessen}
    globals().update(werte)
    MESSUNG.update(quelle="gemessen" if gemessen else "fest", zeit=zeit, werte=werte, fest=[k for k in VORGABE if k not in gemessen])
    return True
