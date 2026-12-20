"""Statusbericht zum Regelwerk für die wöchentliche Mail – liest nur, rechnet eine reine Funktion.

Herkunft: Statusbericht. Vergleich über Tagesstände statt Stichtag-Flag.
Kennzahlen und Regel-IDs im Tagesstand, Block „vergleich“ (Veränderung zum Vergleichsstand). Die Anbindung (Endpunkt, Datenbeschaffung, Mailversand) liegt in main.py;
dieses Modul bekommt ein Eingabe-Dict `e` und liefert ein Ergebnis-Dict. Es fragt nie die Recorder-Datenbank ab und öffnet
zuwachs.db ausschließlich lesend (mode=ro). Nur Standardbibliothek plus die App-Module probelauf, regeln und tote.
baue() wirft nie: Jeder Teilblock ist abgesichert, bei Fehlern bleiben seine Felder null und ampel_gruende nennt den Grund.

Eingabe `e` (jeder Eintrag darf fehlen oder None sein – betroffene Felder werden null, der Grund steht in ampel_gruende):
  probelauf, tote, regelcheck, vorschlaege, laeufe, zuwachs_pfad, registry, stichtag, db_bytes, prognose_bytes,
  prognose_tage, lts_ohne, app_version, regeln, umbenannt, vorlauf
  vorlauf = Liste aus warnungen.vorlauf_pruefung (Vorlauf bis purge_keep_days bzw. HA:standard alte Daten erreichen)
  stichtag = der Vergleichsstand (von main.py per vergleich_waehlen aus den Tagesständen gewählt)
  umbenannt = {alte ID: heutige ID} über alle Tagesstände (umbenennungen, in main.py zwischengespeichert);
              None = Registry nicht lesbar

Festlegungen
  Vergleichsstand: Nach jeder erfolgreichen Analyse legt main.py einen Tagesstand ab (stand_sichern, Ordner
                    bericht_staende, eine Datei je Kalendertag Ortszeit, eine spätere Analyse am selben Tag überschreibt sie,
                    die STAENDE_BEHALTEN jüngsten bleiben: dazu der letzte Stand jedes der MONATE_BEHALTEN
                    jüngsten abgeschlossenen Monate). Mit vergleich_monate gilt der jüngste Stand vor dem Monatsbeginn. Verglichen wird gegen den jüngsten Stand, der mindestens
                    zeitraum_tage alt ist; fehlt er, gegen den ältesten Stand vor heute (dann Hinweis „nur über n Tage“).
                    Ein Stand von heute ist nie Vergleichsbasis.
  Eigene Regel      Der wirksame Kurzzeit-Wert einer aktiven Entität stammt aus einer Regel (werte.kurzzeit.regel gesetzt), die
                    weder den App-Standard (keine Regel-ID) noch die Regel HA-Standard (Typ ha_standard, ID HA:standard) ist.
                    Verwaiste und deaktivierte Entitäten zählen für die Abdeckung nicht.
  Bytegewichte      wie verlauf._gewichte (bytewerte.B_STATE, B_KURZ, B_LTS, B_EVENT, B_ATTR_FALLBACK * B_ATTR_FAKTOR je Zeile);
                    1 MB = 10⁶ Byte, 1 GB = 10⁹ Byte (dezimal, wie Sensor und Oberfläche der App).
  zuwachs_mb_woche  Ist: neue Zeilen je Tabelle aus zuwachs.db der letzten `zeitraum_tage` vollen Tage (ohne heute) mal
                    Bytegewicht, Ø je gemessenem Tag auf 7 Tage umgerechnet (inklusive Events der Kennung ev:). Gemessen heißt:
                    Tag liegt in der Abdeckung von states und kurz (info <quelle>_von/_bis) und nicht in deren
                    <quelle>_luecken; andere Tage zählen nicht als 0. Ohne gemessenen Tag null mit Grund. Vergleichswert:
                    bei 7 Tagen die Kennzahl des Vergleichsstands, sonst gleich gemessen über die `zeitraum_tage` vollen
                    Tage vor dem Tag des Vergleichsstands.
  zuwachs_prognose_mb_woche
                    Näherung gleicher Art (Zufluss, nicht Endbestand) aus dem Probelauf: je aktiver Entität rows_24h States
                    plus Attribute, 288 5-Min- und 24 Stundenzeilen, falls die Entität Statistik hat (kurz_rows/lts_rows > 0),
                    dazu die Event-Zeilen je Tag der Event-Typen; mal 7. Ohne Probelauf null. Ist (neue, erstmals benutzte
                    Attributzeilen) und Prognose (Attribut je State) sind nur bedingt vergleichbar – die Prognose liegt
                    tendenziell höher; die Ampel-Schwelle ist daher eine Prozentgrenze, kein exakter Vergleich.
  Zeitraum          Kalendertage heute − zeitraum + 1 bis heute (Ortszeit), also bei 7 Tagen die letzten 7 Tage samt heute.
                    Läufe zählen, wenn ihr Starttag darin liegt (nicht „jetzt − n·24 h“).
  Läufe             Status laut loeschen.py: fertig = ok, Fehler = fehler, abgebrochen und unterbrochen = abgebrochen;
                    „läuft“ und „nicht gestartet“ zählen nur in gesamt. Nacht ohne Lauf = Kalendertag im Zeitraum ohne Lauf mit
                    einem dieser Status – auch ein unterbrochener Lauf (ohne ende) zählt als Lauf seines Starttags. Der heutige
                    Tag zählt erst, wenn es nach NACHT_ENDE_STUNDE Uhr ist.
  Löschmenge        „entfernte Zeilen“ = States/Statistik + Attributzeilen, überall dieselbe Formel je Paket: art attr nur
                    attr_geloescht (vorher − nachher sind dort abgetrennte States); sonst vorher − nachher (bei Paketen mit einer
                    Entität die gemessene Paket-Zahl wie loeschen.py) plus attr_geloescht. geloescht_zeilen = Summe über alle
                    Pakete der Läufe im Zeitraum; je_regel ordnet über die Kurzzeit-Regel der Entität im Probelauf zu, der Rest
                    (Event-Typen, Entitäten ohne Regel, Regeln nicht im Probelauf) steht unter „ohne_zuordnung“. Die Summe je
                    Regel ist damit immer gleich dem Gesamtwert.
  Umbenennung       Registry-Eintrag mit gleicher id (ersatzweise platform + unique_id) und anderer entity_id; als Verdacht zählt
                    nur, wenn eine Regel die alte ID fest nennt (tote.feste_ids). Erkannt über alle Tagesstände (Eingabe
                    umbenannt, wie Dialog und Regelwerk-Check der App), nicht mehr nur über den Vergleichsstand.
  Tote Muster: nur Einträge ohne neue ID; umbenannte zählen allein unter „Verdacht auf Umbenennung“ (gelb),
                    nicht zusätzlich als totes Muster. Tote Muster färben die Ampel gelb.
  ampel_stufen: Stufe je Eintrag von ampel_gruende (rot, gelb, grau = Datenlage), gleiche Reihenfolge.
  purge_keep_days   aus dem Probelauf (stand), zum Vergleich: damit rechnet der Prognose-Sensor der Integration.
  prognose_tage     ziel_tage des Probelaufs: Zeitraum, für den prognose_gb und die Ersparnis rechnen (ohne Angabe = purge_keep_days).
  ersparnis_mb der Empfehlungen
                    ersparnis_bytes des Vorschlags (eingesparter Platz im Prognosezustand) in MB – keine zeitliche Umrechnung.
  vergleich: Kennzahlen des Vergleichsstands (stand["kennzahlen"]) gegen die dieses Berichts; ältere
                    Stände ohne Kennzahlen liefern nur Entitäten (aus der ID-Liste), sonst alt = null. Regeln neu/entfernt aus
                    stand["regeln"] (aktive Regel-IDs). Prognose nur vergleichbar bei gleichem prognose_tage. fazit = kurze Sätze nur zu
                    Auffälligem (Schwellen FAZIT_*), ohne IDs.
  details           "zahlen" (Standard): keine Entity-ID, kein Muster, kein Event-Typ in der Antwort. Empfehlungstexte sind feste
                    Texte je art (ART_TEXT, unbekannte art: „Neue Regel“), Regelnamen nur übernommen, wenn sie nichts davon enthalten (sonst Regel-ID);
                    "ids": alles.
"""
import datetime
import gzip
import json
import math
import os
import re
import sqlite3
import tempfile
import time
import zlib

import berichttext as bt
import bytewerte
import regeln as rg
import tote as tote_modul

# Empfehlungstexte je Vorschlagsart (optimierung.vorschlaege, Feld art) – feste Texte, daher auch bei details=zahlen ohne IDs
# Texte mit t_ markiert, übersetzt erst beim Einsetzen (berichttext.tr)
t_ = bt.t_
ART_TEXT = {"gruppe": t_("Gruppenregel für gleichartige Entitäten (ein Muster statt vieler Einzelregeln)"),
            "klasse": t_("Regel für eine Geräteklasse"),
            "herkunft": t_("Regel für eine Integration (alle Entitäten ohne eigene Kurzzeit, auch künftige)"),
            "entitaet": t_("Einzelregel für eine Entität (z. B. Vielschreiber, große Attribute, nirgends verwendet)"),
            "langzeit": t_("Langzeitstatistik nirgends verwendeter Entitäten begrenzen"),
            "attribute": t_("Attribute mit großem Zuwachs kürzer aufbewahren"),
            "event": t_("Regel für einen Event-Typ mit viel Volumen"),
            "unbenutzt": t_("Regel für nirgends verwendete Entitäten (passt sich bei jeder Analyse an)"),
            "verwaist": t_("Regel für verwaiste Entitäten")}
ART_NEU = t_("Neue Regel")

VORGABEN = {"schreibrate_faktor": 3.0, "zuwachs_prognose_pct": 120,
            "top_n_ohne_regel": 10, "tote_muster_rot": 1}
VORLAUF_TAGE = 14             # Warnfenster der Vorlauf-Warnungen (warnungen.VORLAUF_GELB_TAGE)
MIN_ZEILEN_TAG = 100          # Schreibratensprung zählt erst ab so vielen Zeilen je Tag im aktuellen Zeitraum
NACHT_ENDE_STUNDE = 6         # ab dieser Uhrzeit zählt der heutige Tag als Nacht, in der ein Lauf hätte stattfinden müssen
MB = 10 ** 6          # wie Sensor und Oberfläche (dezimal)
GB = 10 ** 9
_ID_MUSTER = re.compile(r"\b[a-z_]+\.[a-z0-9_]+\b")
STATUS_OK, STATUS_FEHLER, STATUS_ABBRUCH = ("fertig",), ("Fehler",), ("abgebrochen", "unterbrochen")
OHNE_ZUORDNUNG = "ohne_zuordnung"
GRUENDE = ("geloescht", "unbekannt", "verwaist", "geraet")   # Geraet = Gerät ohne aktive Entität
STAENDE_BEHALTEN = 31         # So viele Tagesstände bleiben
MONATE_BEHALTEN = 25          # Zusätzlich der letzte Stand jedes der so vielen jüngsten abgeschlossenen Monate
MONATE_MAX = 24               # Größter Wert für vergleich_monate (braucht das Ende des Monats davor)
TAGE_MAX = STAENDE_BEHALTEN - 1   # Größter Wert für zeitraum_tage (der Stand von heute ist nie Basis)
_STAND_MUSTER = re.compile(r"^stand_(\d{8})\.json\.gz$")
MIGRIERT = ".stichtag_migriert"   # Marker im Ordner der Tagesstände: alte bericht_stichtag.json einmalig übernommen
# Kennzahlen, die im Tagesstand landen (Abschnitt → Feld des Berichts)
KENNZAHLEN = (("abdeckung", "entitaeten"), ("abdeckung", "eigene_regel"), ("abdeckung", "eigene_regel_pct"),
              ("abdeckung", "nur_standard"), ("drift", "tote_muster"), ("drift", "regeln_ohne_treffer"), ("drift", "verwaist"),
              ("drift", "lts_ohne_entitaet"), ("drift", "umbenennung_verdacht_anzahl"), ("wirkung", "db_gb"),
              ("wirkung", "prognose_gb"), ("wirkung", "prognose_tage"), ("wirkung", "zuwachs_mb_woche"),
              ("wirkung", "zuwachs_prognose_mb_woche"))
# Zeilen des Vergleichs: (Schlüssel, Gruppe, Text, Einheit, Richtung +1 = mehr ist besser, −1 = weniger ist besser, 0 = neutral)
VERGLEICH_ZEILEN = (("entitaeten", "abdeckung", t_("Aktive Entitäten"), "", 0),
                    ("eigene_regel", "abdeckung", t_("Mit eigener Regel"), "", 1),
                    ("nur_standard", "abdeckung", t_("Nur Standard"), "", -1),
                    ("regeln_aktiv", "abdeckung", t_("Aktive Regeln"), "", 0),
                    ("tote_muster", "drift", t_("Tote Regelmuster"), "", -1),
                    ("regeln_ohne_treffer", "drift", t_("Regeln ohne Treffer"), "", -1),
                    ("umbenennung_verdacht_anzahl", "drift", t_("Verdacht auf Umbenennung"), "", -1),
                    ("verwaist", "drift", t_("Entitäten nicht in HA"), "", -1),
                    ("lts_ohne_entitaet", "drift", t_("Langzeitstatistik ohne Entität"), "", -1),
                    ("db_gb", "wirkung", t_("Datenbank"), "GB", -1),
                    ("prognose_gb", "wirkung", t_("Prognose"), "GB", -1),
                    ("zuwachs_mb_woche", "wirkung", t_("Zuwachs je Woche gemessen"), "MB", -1),
                    ("zuwachs_prognose_mb_woche", "wirkung", t_("Zuwachs je Woche erwartet"), "MB", -1))
FAZIT_ABDECKUNG_PP = 1.0      # Kurzfazit nennt die Abdeckung ab so vielen Prozentpunkten Veränderung
FAZIT_PROGNOSE_PCT = 1.0      # … die Prognose ab so viel Prozent
FAZIT_ZUWACHS_PCT = 20.0      # … den gemessenen Zuwachs je Woche ab so viel Prozent
KENNZAHLEN_ZEITRAUM = 7       # Zeitraum des Standardberichts, aus dem die Kennzahlen im Tagesstand stammen (main.STANDARD_BERICHT)


def schwellen_aus_optionen(opt):
    """Schwellen aus den App-Optionen bericht_<schlüssel>; fehlend oder ungültig → Vorgabe."""
    out = dict(VORGABEN)
    for k in VORGABEN:
        w = (opt or {}).get("bericht_" + k) if isinstance(opt, dict) else None
        if isinstance(w, bool) or not isinstance(w, (int, float)) or w != w or w < 0:
            continue
        if k == "schreibrate_faktor":
            if w > 0:
                out[k] = float(w)
        else:
            out[k] = int(w)
    return out


def _umbenennung_kuerzer(paare, regeldaten, pl):
    """Markiert Paare mit kuerzer=True, wenn das Regelwerk die neue ID für mindestens einen Wert kürzer hält (oder
    nicht mehr schützt), als es dieselbe Entität unter der alten ID hielte. Grundlage: Merkmale der Entität aus dem Probelauf;
    fehlen sie oder das Regelwerk, bleibt das Paar unmarkiert (gelb)."""
    pk = ((pl or {}).get("stand") or {}).get("purge_keep_days")
    if not paare or not isinstance(regeldaten, dict) or not zahl_ok(pk) or pk <= 0:
        return
    ents = {x["entity_id"]: x for x in (pl or {}).get("entitaeten", []) if isinstance(x, dict) and x.get("entity_id")}
    try:
        aufl = rg.Aufloeser(regeldaten)
        for p in paare:
            e_neu = ents.get(p["neu"])
            if not e_neu:
                continue
            if rg.umbenennung_kuerzer(aufl, e_neu, p["alt"], pk):     # Dieselbe Prüfung wie der Regelcheck
                p["kuerzer"] = True
    except (KeyError, TypeError, ValueError, AttributeError):
        return


def lies_json(pfad):
    try:
        with open(pfad, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else None
    except (OSError, ValueError, TypeError):
        return None


def schreibe_json(pfad, daten):
    """Atomar: erst in eine eindeutige Temp-Datei im selben Ordner, dann os.replace (zwei Schreiber stören sich nicht)."""
    fd, tmp = tempfile.mkstemp(prefix=os.path.basename(pfad) + ".", suffix=".tmp", dir=os.path.dirname(pfad) or ".")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(daten, f, ensure_ascii=False)
        os.replace(tmp, pfad)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def _stand_name(datum):
    return f"stand_{datum:%Y%m%d}.json.gz"


def staende(ordner):
    """[(datum, pfad)] der Tagesstände, älteste zuerst; fehlender Ordner → []."""
    try:
        namen = os.listdir(ordner)
    except OSError:
        return []
    out = []
    for n in namen:
        m = _STAND_MUSTER.match(n)
        if m:
            try:
                out.append((datetime.datetime.strptime(m.group(1), "%Y%m%d").date(), os.path.join(ordner, n)))
            except ValueError:
                continue
    return sorted(out)


def lies_stand(pfad):
    try:
        with gzip.open(pfad, "rt", encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else None
    except (OSError, ValueError, TypeError, EOFError, zlib.error):
        return None


def _schreibe_gz(pfad, daten):
    """Atomar wie schreibe_json, aber gzip-komprimiert."""
    fd, tmp = tempfile.mkstemp(prefix=os.path.basename(pfad) + ".", suffix=".tmp", dir=os.path.dirname(pfad) or ".")
    try:
        with os.fdopen(fd, "wb") as roh, gzip.GzipFile(fileobj=roh, mode="wb", mtime=0) as f:
            f.write(json.dumps(daten, ensure_ascii=False).encode("utf-8"))
        os.replace(tmp, pfad)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def staende_aufraeumen(ordner, behalten=STAENDE_BEHALTEN, monate=MONATE_BEHALTEN):
    """Die `behalten` jüngsten Tagesstände lassen, dazu den letzten Stand jedes der `monate` jüngsten Monate vor dem
    Monat des jüngsten Stands (Monatsstand = Vergleichsbasis für vergleich_monate). Gibt die Zahl der gelöschten zurück.
    Andere Dateien bleiben."""
    alle = staende(ordner)
    bleibt = {p for _d, p in alle[max(0, len(alle) - behalten):]}
    if alle and monate > 0:
        juengster = alle[-1][0]
        letzter_je_monat = {}
        for d, p in alle:                  # älteste zuerst: der letzte Eintrag je Monat gewinnt
            if (d.year, d.month) < (juengster.year, juengster.month):
                letzter_je_monat[(d.year, d.month)] = p
        bleibt |= {letzter_je_monat[m] for m in sorted(letzter_je_monat)[-monate:]}
    weg = 0
    for _d, p in alle:
        if p in bleibt:
            continue
        try:
            os.remove(p)
            weg += 1
        except OSError:
            pass
    return weg


def _vollstaendig(st):
    return isinstance(st, dict) and isinstance(st.get("entitaeten"), list) and isinstance(st.get("registry"), dict)


def stand_sichern(ordner, stand, behalten=STAENDE_BEHALTEN):
    """Tagesstand des Tages von stand["zeit"] schreiben (überschreibt den des Tages), danach aufräumen. Wirft bei Schreibfehlern.
    Ein unvollständiger Stand (Entitäten oder Registry fehlen) überschreibt keinen vollständigen desselben Tages."""
    os.makedirs(ordner, exist_ok=True)
    pfad = os.path.join(ordner, _stand_name(_datum(stand["zeit"])))
    if not _vollstaendig(stand) and os.path.exists(pfad) and _vollstaendig(lies_stand(pfad)):
        return pfad
    _schreibe_gz(pfad, stand)
    staende_aufraeumen(ordner, behalten)
    return pfad


def migriere_stichtag(alt_pfad, ordner):
    """Einmalig: alte bericht_stichtag.json als Tagesstand ihres Datums übernehmen. Die alte Datei bleibt liegen.
    Ein Marker im Ordner verhindert, dass sie nach dem Aufräumen erneut übernommen wird. Gibt True zurück, wenn übernommen."""
    marker = os.path.join(ordner, MIGRIERT)
    if os.path.exists(marker) or not os.path.exists(alt_pfad):
        return False
    alt = lies_json(alt_pfad)
    os.makedirs(ordner, exist_ok=True)
    neu = False
    try:
        if alt and zahl_ok(alt.get("zeit")) and isinstance(alt.get("entitaeten"), list):
            try:
                name = _stand_name(_datum(alt["zeit"]))
            except (OverflowError, OSError, ValueError):
                name = None               # unbrauchbare Zeit: nicht übernehmen
            if name and not os.path.exists(os.path.join(ordner, name)):
                stand_sichern(ordner, alt)
                neu = True
    finally:
        with open(marker, "w", encoding="utf-8") as f:   # auch nach einem Fehler: nie bei jedem Bericht neu versuchen
            f.write(str(time.time()))
    return neu


def monatsbeginn(heute, monate):
    """Erster Tag des Monats `monate` Monate vor dem Monat von `heute` (date). 04.12.2026, 3 → 01.09.2026."""
    jahr, monat = divmod(heute.year * 12 + heute.month - 1 - int(monate), 12)
    return datetime.date(jahr, monat + 1, 1)


def zeitraum_monate(monate, jetzt=None):
    """Zeitraum in Tagen für vergleich_monate – vom Monatsbeginn (monatsbeginn) bis heute, beide Tage mitgezählt.
    04.12.2026, 3 Monate → 01.09. bis 04.12. = 95 Tage. Vergleichsbasis ist der letzte Stand vor dem Monatsbeginn (31.08.)."""
    jetzt = time.time() if not zahl_ok(jetzt) else jetzt
    heute = _datum(jetzt)
    return (heute - monatsbeginn(heute, monate)).days + 1


def vergleich_waehlen(ordner, zeitraum_tage=7, jetzt=None, monate=None):
    """Vergleichsstand für einen Bericht: jüngster Tagesstand mit Datum ≤ heute − zeitraum_tage, sonst der älteste vor heute.
    Mit `monate` statt dessen der jüngste Stand vor dem Monatsbeginn (monatsbeginn), sonst der älteste vor heute.
    None, wenn es keinen Stand vor heute gibt oder er nicht lesbar ist (dann der nächstältere lesbare)."""
    jetzt = time.time() if not zahl_ok(jetzt) else jetzt
    heute = _datum(jetzt)
    try:
        if monate:
            grenze = monatsbeginn(heute, monate) - datetime.timedelta(days=1)
        else:
            grenze = heute - datetime.timedelta(days=max(1, int(zeitraum_tage or 7)))
    except (TypeError, ValueError):
        grenze = heute - datetime.timedelta(days=7)
    vor_heute = [x for x in staende(ordner) if x[0] < heute]
    passend = [x for x in vor_heute if x[0] <= grenze]
    reihenfolge = list(reversed(passend)) + [x for x in vor_heute if x[0] > grenze]   # bevorzugt passend, sonst ältester
    for d, p in reihenfolge:
        st = lies_stand(p)
        if st is not None and zahl_ok(st.get("zeit")):
            bekannt = bekannte_ids(ordner, d)
            st["bekannt"] = sorted(bekannt) if bekannt is not None else None
            return st
    return None


def bekannte_ids(ordner, bis_datum):
    """Vereinigung der aktiven Entity-IDs aller Tagesstände mit Datum ≤ bis_datum. „Neu“ ist nur, was in
    keinem dieser Stände vorkommt – ein einzelner lückenhafter Stand (z. B. Integration während der Analyse nicht geladen) macht
    bekannte Entitäten so nicht zu neuen. None, wenn kein Stand mit Entitätsliste lesbar ist."""
    ids, gelesen = set(), False
    for d, p in staende(ordner):
        if d > bis_datum:
            break
        liste = (lies_stand(p) or {}).get("entitaeten")
        if isinstance(liste, list):
            ids.update(i for i in liste if isinstance(i, str))
            gelesen = True
    return ids if gelesen else None


def _datum(ts):
    return datetime.date.fromtimestamp(ts)


def _tag(ts):
    return (_datum(ts) - datetime.date(1970, 1, 1)).days


def _gewichte():
    return {"states": bytewerte.B_STATE, "kurz": bytewerte.B_KURZ, "lts": bytewerte.B_LTS,
            "attr": bytewerte.B_ATTR_FALLBACK * bytewerte.B_ATTR_FAKTOR, "events": bytewerte.B_EVENT}


zahl_ok = bt.zahl_ok


def tagesbeginn_ts(datum_iso):
    """Zeitstempel 0:00 Ortszeit des Tages JJJJ-MM-TT, None bei ungültiger Angabe."""
    try:
        return time.mktime(datetime.datetime.strptime(str(datum_iso), "%Y-%m-%d").timetuple())
    except (TypeError, ValueError, OverflowError):
        return None


def _tagesbeginn_von(st):
    """0:00 Ortszeit des Tages, an dem der Vergleichsstand st entstand."""
    try:
        return time.mktime(_datum(st["zeit"]).timetuple())
    except (KeyError, TypeError, ValueError, OverflowError, OSError):
        return None


def daten_vor(x, ab_ts):
    """True, wenn die Entität vor ab_ts schon Kurzzeitdaten hatte (erster KZe = States/5-Min) – dann ist sie
    nicht „neu“, egal ob sie in einem Tagesstand fehlte (Lücke, gelöscht und wiederhergestellt)."""
    kz = (x or {}).get("kz_first_ts")
    return zahl_ok(kz) and zahl_ok(ab_ts) and kz < ab_ts


def _bekannt(st):
    """IDs aller Tagesstände bis zum Vergleichsstand (von vergleich_waehlen angehängt), sonst leer."""
    b = (st or {}).get("bekannt")
    return [i for i in b if isinstance(i, str)] if isinstance(b, (set, list, tuple)) else []


def _aktive(pl):
    return [x for x in (pl or {}).get("entitaeten", []) if isinstance(x, dict) and x.get("entity_id") and x.get("status") == "aktiv"]


def _registry_eintraege(reg):
    try:
        return [x for x in reg["data"]["entities"] if isinstance(x, dict) and x.get("entity_id")]
    except (KeyError, TypeError):
        return None


def _reg_map(eintraege):
    """{Schlüssel: [entity_id, platform, unique_id]}; Schlüssel = Registry-ID, ersatzweise pu:<platform>|<unique_id>."""
    out = {}
    for x in eintraege:
        k = x.get("id") or f"pu:{x.get('platform')}|{x.get('unique_id')}"
        out[k] = [x["entity_id"], x.get("platform"), x.get("unique_id")]
    return out


def _umbenannt(alt_registry, neu_map):
    """[(alte entity_id, neue entity_id)]: Registry-Einträge des Stands alt_registry ({Schlüssel: [entity_id, platform, unique_id]}),
    die heute (neu_map, Form wie _reg_map) unter anderer entity_id stehen. Zuordnung über die Registry-ID, ersatzweise platform + unique_id."""
    if not isinstance(alt_registry, dict):
        return []
    alt = {k: v for k, v in alt_registry.items() if isinstance(v, (list, tuple)) and len(v) >= 3}
    nach_pu = {(v[1], v[2]): v[0] for v in alt.values() if v[2]}
    out = []
    for k, (neu_id, plat, uid) in neu_map.items():
        alt_id = alt[k][0] if k in alt else nach_pu.get((plat, uid)) if uid else None
        if alt_id and alt_id != neu_id:
            out.append((alt_id, neu_id))
    return out


def umbenennungen(registry, ordner, anzahl=STAENDE_BEHALTEN):
    """{alte entity_id: heutige entity_id} über die `anzahl` jüngsten Tagesstände in ordner (jüngster zuerst; eine ID,
    die mehrmals umbenannt wurde, zeigt auf ihren heutigen Namen). registry = Inhalt von core.entity_registry; nicht lesbar → {}.
    Umbenennungen vor dem ältesten gelesenen Tagesstand sind nicht erkennbar. Die zusätzlich gehaltenen Monatsstände
    liest diese Erkennung nicht (jeder Stand kostet Entpacken und Parsen), sie bleibt bei den Tagesständen."""
    ein = _registry_eintraege(registry)
    if ein is None:
        return {}
    neu_map = _reg_map(ein)
    heute = {v[0] for v in neu_map.values()}
    out = {}
    for _d, p in reversed(staende(ordner)[-max(1, int(anzahl)):]):
        st = lies_stand(p)
        for alt_id, neu_id in _umbenannt((st or {}).get("registry"), neu_map):
            if alt_id not in heute:          # alte ID heute wieder vergeben: keine Umbenennung mehr, die ID lebt
                out.setdefault(alt_id, neu_id)
    return out


def _aktive_regeln(regeldaten):
    """Sortierte IDs der aktiven Regeln oder None, wenn keine Regeldaten vorliegen."""
    if not isinstance(regeldaten, dict) or not isinstance(regeldaten.get("regeln"), list):
        return None
    return sorted(str(r["id"]) for r in regeldaten["regeln"] if isinstance(r, dict) and r.get("aktiv")
                  and isinstance(r.get("id"), (str, int)) and not isinstance(r.get("id"), bool))


def kennzahlen_aus(b):
    """Kennzahlen eines fertigen Berichts für den Tagesstand ({Feld: Wert}); None ohne Bericht."""
    if not isinstance(b, dict):
        return None
    out = {}
    for abschnitt, feld in KENNZAHLEN:
        w = (b.get(abschnitt) or {}).get(feld)
        out[feld] = w if zahl_ok(w) else None
    return out


def stichtag_neu(e, jetzt=None, b=None):
    """Was als Tagesstand gespeichert wird: aktive Entitäten, Registry-Zuordnung, aktive Regel-IDs und die Kennzahlen
    des Berichts b, der aus derselben Eingabe gerechnet wurde."""
    e = e if isinstance(e, dict) else {}
    jetzt = time.time() if jetzt is None else jetzt
    try:
        pl = e.get("probelauf")
        ein = _registry_eintraege(e.get("registry"))
        return {"zeit": jetzt, "app_version": e.get("app_version"),
                "entitaeten": sorted(x["entity_id"] for x in _aktive(pl)) if isinstance(pl, dict) else None,
                "registry": _reg_map(ein) if ein is not None else None,
                "regeln": _aktive_regeln(e.get("regeln")), "kennzahlen": kennzahlen_aus(b)}
    except Exception:  # noqa: BLE001 – ein Stichtag ohne Inhalt ist besser als ein Abbruch
        return {"zeit": jetzt, "app_version": e.get("app_version"), "entitaeten": None, "registry": None, "regeln": None,
                "kennzahlen": None}


def _luecken(info, quelle):
    try:
        return {t for von, bis in json.loads(info.get(f"{quelle}_luecken") or "[]") for t in range(int(von), int(bis) + 1)}
    except (ValueError, TypeError):
        return set()


def _gemessen(info, quellen, von, bis):
    """Tage in [von, bis), die in der Abdeckung aller `quellen` liegen und in keiner ihrer Lücken."""
    try:
        a = max(int(info[f"{q}_von"]) for q in quellen)
        b = min(int(info[f"{q}_bis"]) for q in quellen)
    except (KeyError, ValueError, TypeError):
        return set()
    weg = set().union(*(_luecken(info, q) for q in quellen))
    return {t for t in range(max(von, a), min(bis, b + 1)) if t not in weg}


# Trend der Schreibrate (States) je Entität, 7 gemessene Tage gegen die 7 davor
TREND_TAGE = 7
TREND_MIN_TAG = 100            # unter dieser Rate je Tag (in beiden Zeiträumen) kein Pfeil – kleine Werte schwanken stark
TREND_STUFEN = ("stark_steigend", "steigend", "gleich", "fallend", "stark_fallend", "ohne")


def trend_stufe(jetzt, davor, faktor=None):
    """Stufe aus Ø Zeilen je Tag (letzte 7 Tage) und Ø der 7 Tage davor: ≥ +100 % stark steigend, > +20 % steigend,
    ±20 % gleich, bis −50 % fallend, ≤ −50 % stark fallend; „ohne“ bei zu wenig Daten oder ohne Vorzeitraum.
    Vorher gemessen, aber 0 Zeilen und jetzt über der Mindestrate: stark steigend. faktor = schreibrate_faktor des Berichts:
    ab diesem Faktor immer stark steigend (auch wenn er unter 2 liegt), damit jeder Schreibratensprung als ↑ erscheint."""
    if jetzt is None or davor is None or max(jetzt, davor) < TREND_MIN_TAG:
        return "ohne"
    if davor <= 0 or (faktor and jetzt / davor >= faktor):
        return "stark_steigend"
    p = (jetzt - davor) / davor * 100
    return ("stark_steigend" if p >= 100 else "steigend" if p > 20 else "gleich" if p >= -20
            else "fallend" if p > -50 else "stark_fallend")


def states_trend(pfad, heute, tage=TREND_TAGE):
    """{entity_id: (Ø Zeilen je Tag letzte `tage` Tage, Ø der `tage` davor oder None)} – dieselbe Rechnung wie der
    Schreibratensprung im Statusbericht (_zuwachs_lesen: States + Kurzzeitstatistik + Attribute, nur gemessene Tage, laufender
    Tag zählt nicht). Mit trend_stufe(…, faktor) steht jede dort gemeldete Entität hier auf „stark steigend“."""
    jetzt, davor, wo, _n, n_davor = _zuwachs_lesen(pfad, heute, tage)
    if wo is None:
        return {}
    return {eid: (a, davor.get(eid, 0.0) if n_davor else None) for eid, a in jetzt.items()} | \
        ({eid: (0.0, d) for eid, d in davor.items() if eid not in jetzt} if n_davor else {})


def _zuwachs_lesen(pfad, heute, zeitraum):
    """(aktuell {eid: Ø Zeilen/Tag}, davor {…}, Bytes je Woche | None, Tage aktuell, Tage davor) – nur lesend, nur gemessene Tage."""
    von, vor_von = heute - zeitraum, heute - 2 * zeitraum
    con = sqlite3.connect(f"file:{pfad}?mode=ro", uri=True, timeout=30)
    try:
        info = dict(con.execute("SELECT schluessel, wert FROM info"))
        spalten = {z[1] for z in con.execute("PRAGMA table_info(tage)")}
        ev = "events" if "events" in spalten else "0"
        zeilen = con.execute(f"SELECT entity_id, tag, states, kurz, lts, attr, {ev} FROM tage WHERE tag >= ? AND tag < ?",
                             (vor_von, heute)).fetchall()
    finally:
        con.close()
    t_jetzt = _gemessen(info, ("states", "kurz"), von, heute)
    t_davor = _gemessen(info, ("states", "kurz"), vor_von, von)
    t_attr = _gemessen(info, ("attr",), vor_von, heute)
    g = _gewichte()
    summe, byt = {}, 0.0
    for eid, tag, s, k, lt, a, evn in zeilen:
        aktuell = tag >= von
        if tag not in (t_jetzt if aktuell else t_davor):
            continue
        s, k, lt, a, evn = (s or 0), (k or 0), (lt or 0), (a or 0), (evn or 0)
        if aktuell:
            byt += s * g["states"] + k * g["kurz"] + lt * g["lts"] + a * g["attr"] + evn * g["events"]
        if not str(eid).startswith("ev:"):
            ziel = summe.setdefault((aktuell, eid), 0)
            summe[(aktuell, eid)] = ziel + s + k + (a if tag in t_attr else 0)
    jetzt_r = {eid: v / len(t_jetzt) for (akt, eid), v in summe.items() if akt}
    davor_r = {eid: v / len(t_davor) for (akt, eid), v in summe.items() if not akt and t_davor}
    return jetzt_r, davor_r, (byt / len(t_jetzt) * 7 if t_jetzt else None), len(t_jetzt), len(t_davor)


def _zuwachs_vor_stand(pfad, st, zeitraum):
    """Gemessener Zuwachs in MB je Woche aus den `zeitraum` vollen Tagen vor dem Tag des Vergleichsstands; None ohne Messung."""
    if not pfad or not os.path.exists(pfad):
        return None
    try:
        wo = _zuwachs_lesen(pfad, _tag(st["zeit"]), zeitraum)[2]
    except (sqlite3.Error, OSError, ValueError, OverflowError):
        return None
    return round(wo / MB, 1) if wo is not None else None


def _prognose_zufluss(pl):
    g = _gewichte()
    summe = 0.0
    for x in _aktive(pl):
        r = x.get("rows_24h") or 0
        summe += r * g["states"] + r * g["attr"]
        if (x.get("kurz_rows") or 0) > 0 or (x.get("lts_rows") or 0) > 0:
            summe += bytewerte.KURZ_PRO_TAG * g["kurz"] + bytewerte.LTS_PRO_TAG * g["lts"]
    summe += sum((v.get("pro_tag") or 0) for v in pl.get("events") or [] if isinstance(v, dict)) * g["events"]
    return summe * 7


def _entfernt_je_entitaet(laeufe):
    """{Entität bzw. Event-Typ: entfernte Zeilen} über alle Pakete der Läufe – eine Formel für Gesamt und je Regel."""
    out = {}
    for p in laeufe:
        for pk in p.get("pakete") or []:
            if not isinstance(pk, dict):
                continue
            je = pk.get("je_entitaet") or {}
            for eid, v in je.items():
                if not isinstance(v, dict):
                    continue
                try:
                    attr = int(v.get("attr_geloescht") or 0)
                    if pk.get("art") == "attr":
                        n = attr           # dort sind vorher − nachher abgetrennte States, keine Löschung
                    else:
                        if v.get("nachher") is None:
                            d = 0
                        elif len(je) == 1 and pk.get("geloescht") is not None:
                            d = int(pk["geloescht"])
                        else:
                            d = max(0, int(v.get("vorher") or 0) - int(v["nachher"]))
                        n = d + attr
                except (TypeError, ValueError):
                    continue
                if n:
                    out[eid] = out.get(eid, 0) + n
    return out


def _unkritisch(text, kritisch):
    """True, wenn der Text keine Entity-ID, kein Muster (* ? [) und keinen der `kritisch` genannten Begriffe enthält."""
    t = str(text or "")
    return bool(t) and not _ID_MUSTER.search(t) and not any(c in t for c in "*?[") and not any(k in t for k in kritisch)


def _leer():
    return {"stand": {"analyse_zeit": None, "erstellt": None, "zeitraum_tage": None, "vergleich_monate": None, "zeitraum_von": None,
                      "stichtag": None, "vergleich_zeit": None,
                      "vergleich_tage": None, "app_version": None},
            "ampel": None, "ampel_gruende": [], "datenlage": [],
            "abdeckung": {"entitaeten": None, "eigene_regel": None, "eigene_regel_pct": None, "nur_standard": None,
                          "neu_seit_stichtag": None, "neu_ohne_regel": None, "neu_ohne_regel_top": []},
            "drift": {"tote_muster": None, "tote_je_grund": {"geloescht": None, "unbekannt": None, "verwaist": None, "geraet": None},
                      "regeln_ohne_treffer": None, "umbenennung_verdacht_anzahl": None, "umbenennung_verdacht": [],
                      "verwaist": None, "lts_ohne_entitaet": None, "schreibrate_sprung_anzahl": None, "schreibrate_sprung": []},
            "wirkung": {"db_gb": None, "prognose_gb": None, "prognose_tage": None, "purge_keep_days": None, "zuwachs_mb_woche": None, "zuwachs_prognose_mb_woche": None,
                        "geloescht_zeilen": None, "je_regel": [], "top_ohne_regel": []},
            "laeufe": {"gesamt": None, "ok": None, "fehler": None, "abgebrochen": None, "naechte_ohne_lauf": None,
                       "letzter": {"start": None, "ende": None, "status": None, "geloescht": None}},
            "regelcheck": {"rot": None, "gelb": None, "grau": None, "tot": None, "unwirksam_gelb": None},
            "vorlauf": [],
            "empfehlungen": [],
            "vergleich": {"basis_zeit": None, "basis_tage": None, "voll": False, "hinweis": None, "neu": None, "weggefallen": None,
                          "neu_ohne_regel": None, "regeln_neu": None, "regeln_entfernt": None, "zeilen": [], "fazit": [],
                          "neu_liste": [], "weggefallen_liste": [], "regeln_neu_liste": [], "regeln_entfernt_liste": []}}


def _zahl(x, n=1):
    return None if x is None else round(x, n)


def baue(e, zeitraum_tage=7, top_n=5, details="zahlen", schwellen=None, jetzt=None, sprache="de", monate=None, anpassung=None):
    """Statusbericht als Dict (Struktur siehe Modulkopf und Schnittstelle). Wirft nie wegen fehlender oder kaputter Eingaben.
    sprache: Sprache der Texte (ampel_gruende, fazit, hinweis, Empfehlungen, Zeilentexte), „de“ oder „en“.
    monate: Vergleich über Kalendermonate; der Zeitraum ergibt sich dann aus zeitraum_monate (zeitraum_tage entfällt).
    anpassung: vom Aufrufer angepasste Parameter, je als Hinweis zur Datenlage im Bericht:
    zeitraum_ignoriert = angefragte Tage (vergleich_monate hatte Vorrang), zeitraum_gekappt = angefragte Tage (> TAGE_MAX)."""
    e = e if isinstance(e, dict) else {}
    sp = bt.sprache_norm(sprache)

    def T(text, *werte):
        return bt.tr(sp, text, *werte)

    def Z(x, n=None):
        return bt.zahl(sp, x, n)
    s = {**VORGABEN, **(schwellen if isinstance(schwellen, dict) else {})}
    jetzt = time.time() if not zahl_ok(jetzt) else jetzt
    try:
        monate = int(monate) if monate else None
        if monate is not None and not 1 <= monate <= MONATE_MAX:
            monate = None
    except (TypeError, ValueError):
        monate = None
    try:
        zeitraum = zeitraum_monate(monate, jetzt) if monate else min(TAGE_MAX, max(1, int(zeitraum_tage or 7)))
        top_n = max(0, int(top_n))
    except (TypeError, ValueError):
        zeitraum, top_n = 7, 5
    ids = details == "ids"
    heute = _tag(jetzt)
    out = _leer()
    gr, gelb, rot = [], [], []        # Gründe für fehlende Angaben; Ampel-Gründe gelb und rot
    ziel_von = {}                     # Ampel-Grund → Sprung-ID des Links in die App
    anpassung = anpassung if isinstance(anpassung, dict) else {}
    if zahl_ok(anpassung.get("zeitraum_ignoriert")):
        gr.append(T("Zeitraum (Tage) = {n} wurde ignoriert, weil Vergleich über Monate gesetzt ist (Monate haben Vorrang).",
                    Z(anpassung["zeitraum_ignoriert"])))
    if zahl_ok(anpassung.get("zeitraum_gekappt")):
        gr.append(T("Zeitraum auf {n} statt {n} Tage begrenzt (so weit reichen die Tagesstände) – für längere Zeiträume "
                    "„Vergleich über Monate“ verwenden.", Z(TAGE_MAX), Z(anpassung["zeitraum_gekappt"])))
    pl = e.get("probelauf") if isinstance(e.get("probelauf"), dict) else None
    regeldaten = e.get("regeln") if isinstance(e.get("regeln"), dict) else None
    st = e.get("stichtag") if isinstance(e.get("stichtag"), dict) else None
    out["stand"].update(analyse_zeit=((pl or {}).get("stand") or {}).get("analyse_zeit"), erstellt=jetzt,
                        zeitraum_tage=zeitraum, vergleich_monate=monate,
                        zeitraum_von=(monatsbeginn(_datum(jetzt), monate).isoformat() if monate else None),
                        stichtag=(st or {}).get("zeit"), app_version=e.get("app_version"), sprache=sp)
    if st is not None and zahl_ok(st.get("zeit")):
        try:
            out["stand"].update(vergleich_zeit=st["zeit"], vergleich_tage=heute - _tag(st["zeit"]))
        except (OverflowError, OSError, ValueError):
            st = None
    elif st is not None:
        st = None                     # Stand ohne gültige Zeit taugt nicht als Vergleich
    typ_von = {r.get("id"): r.get("typ") for r in (regeldaten or {}).get("regeln", []) if isinstance(r, dict)}
    akt = _aktive(pl) if pl else []
    kritisch = {x["entity_id"] for x in (pl or {}).get("entitaeten", []) if isinstance(x, dict) and x.get("entity_id")}
    kritisch |= {v["event_type"] for v in (pl or {}).get("events", []) if isinstance(v, dict) and v.get("event_type")}

    def eigene(x):
        rid = ((x.get("werte") or {}).get("kurzzeit") or {}).get("regel")
        return bool(rid) and rid != rg.HA_STANDARD_ID and typ_von.get(rid) != "ha_standard"

    def zeile(x):
        return {"entity_id": x["entity_id"], "zeilen_tag": x.get("rows_24h") or 0}

    def nach_zeilen(liste):
        return sorted(liste, key=lambda x: -(x.get("rows_24h") or 0))

    def abdeckung():
        ab = out["abdeckung"]
        n_eig = sum(1 for x in akt if eigene(x))
        ab.update(entitaeten=len(akt), eigene_regel=n_eig, eigene_regel_pct=round(100 * n_eig / len(akt), 1) if akt else None,
                  nur_standard=len(akt) - n_eig)
        out["wirkung"]["top_ohne_regel"] = [zeile(x) for x in nach_zeilen(x for x in akt if not eigene(x))[:top_n]]
        rangliste = {x["entity_id"] for x in nach_zeilen(akt)[:int(s["top_n_ohne_regel"])]}
        if st is not None and isinstance(st.get("entitaeten"), list):
            alt = {i for i in st["entitaeten"] if isinstance(i, str)} | set(_bekannt(st))
            ab_ts = _tagesbeginn_von(st)
            neu = [x for x in akt if x["entity_id"] not in alt and not daten_vor(x, ab_ts)]
            neu_ohne = nach_zeilen(x for x in neu if not eigene(x))
            ab.update(neu_seit_stichtag=len(neu), neu_ohne_regel=len(neu_ohne), neu_ohne_regel_top=[zeile(x) for x in neu_ohne[:top_n]])
            treffer = {x["entity_id"] for x in neu_ohne} & rangliste
            if treffer:
                gelb.append(T("{n} neue Entität(en) ohne Regel gehören zu den {n} stärksten Schreibern.", Z(len(treffer)), Z(s['top_n_ohne_regel'])))
                ziel_von[gelb[-1]] = "neu_ohne_regel"           # Gründe der Ampel verlinkt
        else:
            gr.append(T("Noch kein älterer Vergleichsstand – die App legt nach jeder Analyse einen Tagesstand an, "
                        "verglichen wird ab dem Folgetag."))
        if st is not None and out["stand"]["vergleich_tage"] is not None and 0 < out["stand"]["vergleich_tage"] < zeitraum:
            gr.append(T("Vergleich mit dem Tagesstand nur über {n} statt {n} Tage (Verlauf beginnt am {x}). Schreibratensprünge "
                        "und Zuwachs rechnen unabhängig davon aus der Zuwachs-Statistik.",
                        Z(out['stand']['vergleich_tage']), Z(zeitraum), bt.datum(sp, _datum(st['zeit']))))
        out["drift"]["verwaist"] = sum(1 for x in pl.get("entitaeten") or [] if isinstance(x, dict) and rg.ist_verwaist(x.get("status")))
        # Die Abdeckung färbt die Ampel nicht mehr (Grundsatz: viele Entitäten nur unter HA:standard sind eine
        # bewusste Entscheidung, kein Pflegefehler; drohender Verlust über HA:standard meldet der Vorlauf). Sie bleibt Kennzahl und
        # Vergleichszeile; die Option bericht_abdeckung_gelb_pct entfällt (ein gespeicherter Wert wird ignoriert).

    umb = e.get("umbenannt") if isinstance(e.get("umbenannt"), dict) else None

    def tote():
        t = e.get("tote")
        if not isinstance(t, dict):
            gr.append(T("Tote Muster nicht geprüft (keine Daten)."))
            return
        je = dict.fromkeys(GRUENDE, 0)
        for lst in t.values():
            for m in lst or []:
                if isinstance(m, dict) and m.get("grund") in je and not (umb or {}).get(m.get("muster")):   # Ohne umbenannte
                    je[m["grund"]] += 1
        n = sum(je.values())
        out["drift"]["tote_muster"], out["drift"]["tote_je_grund"] = n, je
        # Tote Muster färben die Ampel gelb; der Schlüssel der Option heißt aus
        # Kompatibilität weiter bericht_tote_muster_rot, ist aber die Schwelle für Gelb
        if n and n >= s["tote_muster_rot"] > 0:
            gelb.append(T("{n} tote Regelmuster (Entität gelöscht, unbekannt oder verwaist).", Z(n)))
            ziel_von[gelb[-1]] = "tote_muster"

    def ohne_treffer():
        if not regeldaten or pl is None:
            gr.append(T("Regeln ohne Treffer nicht berechnet (Regeln oder Probelauf fehlen)."))
            return
        treffer = {r.get("regel"): r.get("entitaeten") or 0 for r in pl.get("regeln") or [] if isinstance(r, dict)}
        out["drift"]["regeln_ohne_treffer"] = sum(
            1 for r in regeldaten.get("regeln", []) if isinstance(r, dict) and r.get("aktiv")
            and r.get("typ") not in ("ha_standard", "event", *rg.WECHSELNDE_TYPEN) and not treffer.get(r.get("id")))

    def umbenennung():
        # Quelle ist die Eingabe umbenannt (alle Tagesstände, wie die App) statt des Vergleichsstands allein
        if umb is None:
            gr.append(T("Umbenennungen nicht geprüft (Registry nicht lesbar)."))
            return
        fest = {}
        for r in (regeldaten or {}).get("regeln", []):
            if isinstance(r, dict) and r.get("id") is not None:
                for m in tote_modul.feste_ids(r):
                    fest.setdefault(m, []).append(r["id"])
        paare = [{"alt": alt_id, "neu": neu_id, "regeln": sorted(map(str, fest[alt_id]))}
                 for alt_id, neu_id in umb.items() if fest.get(alt_id)]
        paare.sort(key=lambda p: p["alt"])
        _umbenennung_kuerzer(paare, regeldaten, pl)
        out["drift"]["umbenennung_verdacht_anzahl"], out["drift"]["umbenennung_verdacht"] = len(paare), paare
        # Rot, wenn die neue ID dadurch kürzer gehalten wird als unter dem alten Namen (möglicher ungewollter Datenverlust)
        n_kurz = sum(1 for p in paare if p.get("kuerzer"))
        if n_kurz:
            rot.append(T("{n} umbenannte Entität(en) werden unter der neuen ID kürzer gehalten als unter dem alten Namen in den Regeln "
                         "(möglicher ungewollter Datenverlust).", Z(n_kurz)))
            ziel_von[rot[-1]] = "umbenennung"
        if len(paare) > n_kurz:
            gelb.append(T("{n} umbenannte Entität(en) werden noch von Regeln unter dem alten Namen geführt.", Z(len(paare) - n_kurz)))
            ziel_von[gelb[-1]] = "umbenennung"

    def zuwachs():
        zp = e.get("zuwachs_pfad")
        if not zp or not os.path.exists(zp):
            gr.append(T("Keine Zuwachs-Statistik vorhanden – Zuwachs und Schreibratensprung nicht berechnet."))
            return
        try:
            aktuell, davor, wo, n_jetzt, n_davor = _zuwachs_lesen(zp, heute, zeitraum)
        except (sqlite3.Error, OSError, ValueError):
            gr.append(T("Zuwachs-Statistik nicht lesbar – Zuwachs und Schreibratensprung nicht berechnet."))
            return
        if wo is None:
            gr.append(T("Zuwachs-Statistik hat für den Zeitraum keine gemessenen Tage – Zuwachs und Schreibratensprung nicht berechnet."))
            return
        out["wirkung"]["zuwachs_mb_woche"] = round(wo / MB, 1)
        if n_jetzt < zeitraum:
            gr.append(T("Zuwachs nur aus {n} von {n} Tagen mit Messung berechnet.", Z(n_jetzt), Z(zeitraum)))
        if not n_davor:
            gr.append(T("Schreibratensprung nicht berechnet (Zeitraum davor nicht gemessen)."))
            return
        sprung = [{"entity_id": eid, "faktor": round(a / davor[eid], 1), "zeilen_tag": round(a)} for eid, a in aktuell.items()
                  if a >= MIN_ZEILEN_TAG and davor.get(eid, 0) > 0 and a / davor[eid] >= s["schreibrate_faktor"]]
        sprung.sort(key=lambda x: -x["zeilen_tag"])
        out["drift"]["schreibrate_sprung_anzahl"], out["drift"]["schreibrate_sprung"] = len(sprung), sprung
        if sprung:
            gelb.append(T("{n} Entität(en) schreiben mehr als {n}-mal so oft wie im Zeitraum davor.", Z(len(sprung)), Z(s['schreibrate_faktor'])))
            ziel_von[gelb[-1]] = "schreibrate_sprung"      # Link aus der Mail auf genau diese Entitäten

    def prognose():
        w = out["wirkung"]
        if pl is not None:
            w["zuwachs_prognose_mb_woche"] = round(_prognose_zufluss(pl) / MB, 1)
            ist, soll = w["zuwachs_mb_woche"], w["zuwachs_prognose_mb_woche"]
            if ist is not None and soll and ist > soll * s["zuwachs_prognose_pct"] / 100:
                gelb.append(T("Der Zuwachs liegt bei {n} % der Prognose (Schwelle {n} %).", Z(round(100 * ist / soll)), Z(s['zuwachs_prognose_pct'])))
                ziel_von[gelb[-1]] = "prognose_gb"
        db_b, pb = e.get("db_bytes"), e.get("prognose_bytes")
        w["db_gb"] = _zahl(db_b / GB, 2) if zahl_ok(db_b) else None
        w["prognose_gb"] = _zahl(pb / GB, 2) if zahl_ok(pb) else None
        pt = e.get("prognose_tage")
        w["prognose_tage"] = int(pt) if zahl_ok(pt) and pt > 0 else None
        pk = ((pl or {}).get("stand") or {}).get("purge_keep_days")
        w["purge_keep_days"] = int(pk) if zahl_ok(pk) and pk > 0 else None
        lo = e.get("lts_ohne")
        out["drift"]["lts_ohne_entitaet"] = lo if isinstance(lo, int) and not isinstance(lo, bool) else None

    def laeufe():
        roh = e.get("laeufe")
        if not isinstance(roh, list):
            gr.append(T("Keine Löschläufe übergeben – Läufe und Löschmenge nicht berechnet."))
            return
        alle = [p for p in roh if isinstance(p, dict) and zahl_ok(p.get("start"))]
        von_tag = heute - zeitraum + 1
        grenze = datetime.datetime.combine(datetime.date(1970, 1, 1) + datetime.timedelta(days=von_tag), datetime.time.min).timestamp()
        im = [p for p in alle if p["start"] >= grenze]
        zaehlt = [p for p in im if p.get("status") in STATUS_OK + STATUS_FEHLER + STATUS_ABBRUCH]
        tage_mit = {_tag(p["start"]) for p in zaehlt}
        bis = heute + 1 if datetime.datetime.fromtimestamp(jetzt).hour >= NACHT_ENDE_STUNDE else heute
        lf = out["laeufe"]
        lf.update(gesamt=len(im), ok=sum(p.get("status") in STATUS_OK for p in im),
                  fehler=sum(p.get("status") in STATUS_FEHLER for p in im),
                  abgebrochen=sum(p.get("status") in STATUS_ABBRUCH for p in im),
                  naechte_ohne_lauf=sum(1 for d in range(von_tag, bis) if d not in tage_mit))
        letzter = max(alle, key=lambda p: p["start"], default=None)
        if letzter:
            lf["letzter"] = {"start": letzter["start"], "ende": letzter.get("ende"), "status": letzter.get("status"),
                             "geloescht": letzter.get("geloescht")}
        if lf["fehler"]:      # Gelb – ein Fehler im Lauf löscht nichts ungewollt
            gelb.append(T("{n} Löschlauf/-läufe mit Fehler im Zeitraum.", Z(lf['fehler'])))
            ziel_von[gelb[-1]] = "laeufe"
        je = _entfernt_je_entitaet(im)
        gesamt = sum(je.values())
        out["wirkung"]["geloescht_zeilen"] = gesamt
        zu_regel = {x["entity_id"]: ((x.get("werte") or {}).get("kurzzeit") or {}).get("regel")
                    for x in (pl or {}).get("entitaeten", []) if isinstance(x, dict) and x.get("entity_id")}
        je_r = {}
        for eid, n in je.items():
            je_r[zu_regel.get(eid) or OHNE_ZUORDNUNG] = je_r.get(zu_regel.get(eid) or OHNE_ZUORDNUNG, 0) + n
        liste, gelistet = [], 0
        for r in (pl or {}).get("regeln") or []:
            if not isinstance(r, dict) or r.get("regel") is None:
                continue
            n = je_r.pop(r["regel"], 0)
            gelistet += n
            if r.get("entitaeten") or n:
                liste.append({"regel": r["regel"], "name": r.get("name") or r["regel"], "treffer": r.get("entitaeten") or 0,
                              "geloescht_zeilen": n, "ersparnis_mb": round((r.get("ersparnis_bytes") or 0) / MB, 1)})
        liste.sort(key=lambda x: -x["ersparnis_mb"])
        if gesamt - gelistet > 0:
            liste.append({"regel": OHNE_ZUORDNUNG, "name": T("ohne Zuordnung"), "treffer": 0, "geloescht_zeilen": gesamt - gelistet,
                          "ersparnis_mb": 0.0})
        out["wirkung"]["je_regel"] = liste

    def regelcheck():
        rc = e.get("regelcheck")
        if not isinstance(rc, dict):
            gr.append(T("Regelcheck nicht verfügbar."))
            return
        out["regelcheck"] = {k: rc.get(k) for k in ("rot", "gelb", "grau", "tot", "unwirksam_gelb")}
        # (Grundsatz Ampel): rot nur bei möglichem ungewolltem Datenverlust – eine geltende Regel hält kürzer als die
        # überstimmte. Die Option bericht_regelcheck_rot entfällt (ein gespeicherter Wert wird ignoriert).
        if zahl_ok(rc.get("rot")) and rc["rot"] > 0:
            rot.append(T("Regelcheck: {n} Befund(e) mit möglichem ungewolltem Datenverlust (geltende Regel hält kürzer als die überstimmte).",
                         Z(rc['rot'])))
            ziel_von[rot[-1]] = "regelcheck_rot"
        if zahl_ok(rc.get("unwirksam_gelb")) and rc["unwirksam_gelb"] > 0:
            gelb.append(T("Regelcheck: {n} Regel(n) ganz oder teilweise unwirksam, ohne drohenden Datenverlust.", Z(rc['unwirksam_gelb'])))
            ziel_von[gelb[-1]] = "regelcheck_gelb"

    def vorlauf():
        """Vorlauf bis zur ersten Löschung durch purge_keep_days (HA) bzw. die Regel HA:standard (App).
        Nicht quittierte Warnungen färben die Ampel (Stufe gelb ab 14, rot ab 7 Tagen Vorlauf, warnungen.VORLAUF_*)."""
        vl = e.get("vorlauf")
        if not isinstance(vl, list):
            gr.append(T("Vorlauf der Löschgrenzen nicht geprüft (keine Daten)."))
            return
        liste = []
        for w in vl:
            if not isinstance(w, dict) or not zahl_ok(w.get("tage")) or not zahl_ok(w.get("grenze")):
                continue
            liste.append({k: w.get(k) for k in ("quelle", "wert", "stufe", "tage", "grenze", "aeltester_tag", "anzahl", "quittiert",
                                                "anzahl_geraete", "anzahl_integrationen", "anzahl_fenster", "anzahl_erster_tag")})
            n, g = int(w["tage"]), int(w["grenze"])
            tag = (bt.datum(sp, datetime.date(1970, 1, 1) + datetime.timedelta(days=int(w["aeltester_tag"])))
                   if zahl_ok(w.get("aeltester_tag")) else "–")
            if w.get("quittiert"):
                continue
            if w.get("wert") == "neu":
                # Neuzugänge nach der Bestätigung, gebündelt nach Gerät bzw. Integration: rot ab 7 Tagen
                frist = (bt.datum(sp, datetime.date(1970, 1, 1) + datetime.timedelta(days=int(w["aeltester_tag"]) + g))
                         if zahl_ok(w.get("aeltester_tag")) else "–")
                ziel = rot if w.get("stufe") == "rot" else gelb
                ziel.append(T("{n} neue Entität(en) aus {n} Gerät(en) bzw. Integration(en) fallen auf HA:standard (Kurzzeit {n} Tage) – "
                              "erste Löschung ab {x}. In der App je Gerät eine Geräteregel anlegen oder „Standard passt“ wählen.",
                              Z(w.get("anzahl") or 0), Z((w.get("anzahl_geraete") or 0) + (w.get("anzahl_integrationen") or 0)), Z(g), frist))
                ziel_von[ziel[-1]] = "vorlauf_neu"             # Link öffnet den Dialog „Neue Entitäten“
                continue
            # Vorlauf-Warnungen gibt es nur vor der ersten Löschung (tage ≥ 1, warnungen.vorlauf_pruefung)
            if w.get("quelle") == "pkd":
                text = T("In {n} Tag(en) erreicht purge_keep_days ({n} Tage, configuration.yaml) den ältesten Datensatz vom {x} – "
                         "danach löscht HA diese Daten.", Z(n), Z(g), tag)
            else:
                # Die Kandidaten wechseln täglich (neue Entitäten aus der Registry): Anzahl und Herkunftsdatum statt
                # „erstmals nach der Regel“, sonst wirkt der gleichbleibende Vorlauf von 1 Tag wie ein Fehler
                seit = (bt.datum(sp, datetime.date(1970, 1, 1) + datetime.timedelta(days=int(w["aeltester_tag"])), "kurz")
                        if zahl_ok(w.get("aeltester_tag")) else "–")
                x = Z(w["anzahl_erster_tag"]) if zahl_ok(w.get("anzahl_erster_tag")) else "–"
                ges = Z(w["anzahl_fenster"]) if zahl_ok(w.get("anzahl_fenster")) else "–"
                lz = w.get("wert") == "langzeit"
                if n == 1 and lz:
                    text = T("Morgen erste Löschung der Langzeitstatistik für {x} neue Entität(en) (seit {x} in HA), insgesamt {x} in den "
                             "nächsten {n} Tagen (HA:standard, Langzeit {n} Tage).", x, seit, ges, Z(VORLAUF_TAGE), Z(g))
                elif n == 1:
                    text = T("Morgen erste Löschung für {x} neue Entität(en) (seit {x} in HA), insgesamt {x} in den nächsten {n} Tagen "
                             "(HA:standard, Kurzzeit {n} Tage).", x, seit, ges, Z(VORLAUF_TAGE), Z(g))
                elif lz:
                    text = T("In {n} Tagen erste Löschung der Langzeitstatistik für {x} neue Entität(en) (seit {x} in HA), insgesamt {x} "
                             "in den nächsten {n} Tagen (HA:standard, Langzeit {n} Tage).", Z(n), x, seit, ges, Z(VORLAUF_TAGE), Z(g))
                else:
                    text = T("In {n} Tagen erste Löschung für {x} neue Entität(en) (seit {x} in HA), insgesamt {x} in den nächsten "
                             "{n} Tagen (HA:standard, Kurzzeit {n} Tage).", Z(n), x, seit, ges, Z(VORLAUF_TAGE), Z(g))
            ziel = rot if w.get("stufe") == "rot" else gelb
            ziel.append(text)
            # Link auf die betroffenen Entitäten (wie Knopf „Betroffene Entitäten“ im Banner der App)
            ziel_von[ziel[-1]] = "vorlauf_pkd" if w.get("quelle") == "pkd" else (
                "vorlauf_langzeit" if w.get("wert") == "langzeit" else "vorlauf_kurzzeit")
        out["vorlauf"] = liste

    def empfehlungen():
        vs = e.get("vorschlaege")
        if not isinstance(vs, list):
            gr.append(T("Empfehlungen nicht verfügbar."))
            return
        emp = []
        for v in sorted((v for v in vs if isinstance(v, dict) and not v.get("ignoriert")), key=lambda v: -(v.get("ersparnis_bytes") or 0)):
            n = v.get("anzahl") or 0
            art = v.get("art") if v.get("art") in ART_TEXT else None
            text = str(v.get("titel") or "").strip() if ids and v.get("titel") else T(ART_TEXT.get(art, ART_NEU))
            emp.append({"text": text, "art": art, "entitaeten": n, "ersparnis_mb": round((v.get("ersparnis_bytes") or 0) / MB, 1)})
        out["empfehlungen"] = emp[:top_n]

    def vergleich():
        """Veränderung zum Vergleichsstand. Läuft nach allen anderen Blöcken (nutzt deren Werte)."""
        v = out["vergleich"]
        if st is None:
            return
        v.update(basis_zeit=st["zeit"], basis_tage=out["stand"]["vergleich_tage"])
        v["voll"] = bool(v["basis_tage"] is not None and v["basis_tage"] >= zeitraum)
        alt_k = st.get("kennzahlen") if isinstance(st.get("kennzahlen"), dict) else {}
        neu_k = kennzahlen_aus(out) or {}
        alt_ids = {i for i in st["entitaeten"] if isinstance(i, str)} if isinstance(st.get("entitaeten"), list) else None
        if alt_ids is not None and pl is not None:
            jetzt_ids = {x["entity_id"] for x in akt}
            # Neu = in keinem Tagesstand bis zum Vergleichsstand; weggefallen bleibt gegen den Vergleichsstand selbst
            ab_ts = _tagesbeginn_von(st)
            vorher = {x["entity_id"] for x in akt if daten_vor(x, ab_ts)}
            neu_l, weg_l = sorted(jetzt_ids - alt_ids - set(_bekannt(st)) - vorher), sorted(alt_ids - jetzt_ids)
            v.update(neu=len(neu_l), weggefallen=len(weg_l), neu_ohne_regel=out["abdeckung"]["neu_ohne_regel"],
                     neu_liste=neu_l, weggefallen_liste=weg_l)
            if alt_k.get("entitaeten") is None:
                alt_k = {**alt_k, "entitaeten": len(alt_ids)}
        r_jetzt = _aktive_regeln(regeldaten)
        r_alt = ([str(x) for x in st["regeln"] if isinstance(x, (str, int)) and not isinstance(x, bool)]
                 if isinstance(st.get("regeln"), list) else None)
        neu_k["regeln_aktiv"] = len(r_jetzt) if r_jetzt is not None else None
        if r_alt is not None:
            alt_k = {**alt_k, "regeln_aktiv": len(r_alt)}
            if r_jetzt is not None:
                a, j = set(r_alt), set(r_jetzt)
                v.update(regeln_neu=len(j - a), regeln_entfernt=len(a - j), regeln_neu_liste=sorted(j - a),
                         regeln_entfernt_liste=sorted(a - j))
        pt_alt, pt_neu = alt_k.get("prognose_tage"), neu_k.get("prognose_tage")
        prognose_gleich = zahl_ok(pt_alt) and pt_alt == pt_neu
        prognose_geaendert = zahl_ok(pt_alt) and zahl_ok(pt_neu) and pt_alt != pt_neu
        zeilen = []
        for k, gruppe, text, einheit, richtung in VERGLEICH_ZEILEN:
            alt, neu = alt_k.get(k), neu_k.get(k)
            alt = alt if zahl_ok(alt) else None
            neu = neu if zahl_ok(neu) else None
            if k == "prognose_gb" and not prognose_gleich:
                alt = None
            if k == "zuwachs_mb_woche" and zeitraum != KENNZAHLEN_ZEITRAUM:
                # Die Kennzahl des Stands stammt aus einem 7-Tage-Fenster; gleich langes Fenster bis zum Stand neu messen
                alt = _zuwachs_vor_stand(e.get("zuwachs_pfad"), st, zeitraum)
            z = {"schluessel": k, "gruppe": gruppe, "text": T(text), "einheit": einheit, "alt": alt, "neu": neu, "delta": None,
                 "delta_pct": None, "wertung": None}
            if k == "eigene_regel":
                z.update(alt_pct=alt_k.get("eigene_regel_pct") if alt is not None else None, neu_pct=neu_k.get("eigene_regel_pct"))
            if k == "prognose_gb":
                z["prognose_tage"] = neu_k.get("prognose_tage")
            if alt is not None and neu is not None:
                z["delta"] = round(neu - alt, 2) if einheit else neu - alt
                if einheit and alt:
                    z["delta_pct"] = round(100 * (neu - alt) / alt, 1)
                if k == "eigene_regel" and zahl_ok(z.get("alt_pct")) and zahl_ok(z.get("neu_pct")):
                    z["delta_pp"] = round(z["neu_pct"] - z["alt_pct"], 1)
                mass = z.get("delta_pp", z["delta"])
                z["wertung"] = "neutral" if not richtung or not mass else "besser" if (mass > 0) == (richtung > 0) else "schlechter"
            zeilen.append(z)
        v["zeilen"] = zeilen
        if not isinstance(st.get("kennzahlen"), dict) or not st["kennzahlen"]:
            tag = bt.datum(sp, _datum(st['zeit']))
            v["hinweis"] = (T("Der Vergleichsstand vom {x} stammt von einer älteren App-Version und enthält noch keine Kennzahlen – "
                              "verglichen werden nur Entitäten und Regeln.", tag) if r_alt is not None else
                            T("Der Vergleichsstand vom {x} stammt von einer älteren App-Version und enthält noch keine Kennzahlen – "
                              "verglichen werden nur Entitäten.", tag))
        elif prognose_geaendert:
            v["hinweis"] = T("Prognose nicht verglichen: Der Prognosezeitraum wurde seit dem Vergleichsstand geändert.")
        v["fazit"] = _fazit(v, sp)

    if pl is None:
        gr.append(T("Kein Probelauf verfügbar – Abdeckung, Wirkung und Ampel nicht berechnet."))
    for name, fn in ((t_("Abdeckung"), abdeckung if pl is not None else None), (t_("Tote Muster"), tote),
                     (t_("Regeln ohne Treffer"), ohne_treffer), (t_("Umbenennungen"), umbenennung), (t_("Zuwachs"), zuwachs),
                     (t_("Prognose"), prognose), (t_("Läufe"), laeufe), (t_("Regelcheck"), regelcheck),
                     (t_("Vorlauf der Löschgrenzen"), vorlauf), (t_("Empfehlungen"), empfehlungen), (t_("Vergleich"), vergleich)):
        if fn is None:
            continue
        try:
            fn()
        except Exception:  # noqa: BLE001 – ein defekter Block darf den Bericht nicht verhindern
            gr.append(T("{x}: Berechnung fehlgeschlagen (Eingabedaten unbrauchbar).", T(name)))

    out["ampel"] = None if pl is None else "rot" if rot else "gelb" if gelb else "gruen"
    out["ampel_gruende"] = rot + gelb + gr
    out["ampel_stufen"] = ["rot"] * len(rot) + ["gelb"] * len(gelb) + ["grau"] * len(gr)   # Marker je Grund in der Mail
    out["datenlage"] = list(gr)     # Die Hinweise zur Datenlage am Ende von ampel_gruende (Mail zeigt sie getrennt)
    out["ampel_ziele"] = [ziel_von.get(g) for g in out["ampel_gruende"]]   # Sprung-ID je Grund (None = ohne Link)
    # Listen, die die App für die Sprung-Links braucht – nur in der gespeicherten bericht.json, nie in der Antwort
    # an die Integration bzw. in der Mail (main.auto_bericht entfernt den Schlüssel); bleibt auch bei details=zahlen erhalten
    out["sprung"] = {"schreibrate_sprung": [x["entity_id"] for x in out["drift"]["schreibrate_sprung"] if x.get("entity_id")]}
    if not ids:
        # Regel-ID und Name: Regeln vom Typ E: heißen nach ihrer Entität (E:sensor.x) – dann laufende Nummer statt ID
        for i, r in enumerate(out["wirkung"]["je_regel"], 1):
            if not _unkritisch(r["regel"], kritisch):
                r["regel"] = T("Regel {n}", Z(i))
            if not _unkritisch(r["name"], kritisch):
                r["name"] = str(r["regel"])
        a, d, w = out["abdeckung"], out["drift"], out["wirkung"]
        a["neu_ohne_regel_top"], d["umbenennung_verdacht"], d["schreibrate_sprung"], w["top_ohne_regel"] = [], [], [], []
        v = out["vergleich"]
        v["neu_liste"], v["weggefallen_liste"], v["regeln_neu_liste"], v["regeln_entfernt_liste"] = [], [], [], []
    return out


def de(x, n=None):
    """Zahl deutsch formatiert: Komma als Dezimalzeichen, ohne Tausenderpunkt (wie bisher in der Mail); n = Nachkommastellen.
    Formatierung je Sprache in berichttext.zahl."""
    return bt.zahl("de", x, n)


def vz(x, n=None):
    """Mit Vorzeichen (+, −, ±0), deutsch."""
    return bt.vz("de", x, n)


def _fazit(v, sp="de"):
    """Kurzfazit: nur Auffälliges, als feste Sätze ohne IDs. In der Sprache sp."""
    def T(text, *werte):
        return bt.tr(sp, text, *werte)

    def Z(x, n=None):
        return bt.zahl(sp, x, n)

    def V(x, n=None):
        return bt.vz(sp, x, n)

    z = {r["schluessel"]: r for r in v.get("zeilen") or []}
    s = []
    if v.get("neu") or v.get("weggefallen"):
        ohne = v.get("neu_ohne_regel")
        if v.get("neu"):
            teil = T("{n} neue Entität", Z(v["neu"])) if v["neu"] == 1 else T("{n} neue Entitäten", Z(v["neu"]))
        else:
            teil = T("Keine neuen Entitäten")
        if v.get("neu") and zahl_ok(ohne):
            teil += T(", davon {n} ohne eigene Regel", Z(ohne))
        if v.get("weggefallen"):
            w = v["weggefallen"]
            teil += T("; {n} Entität weggefallen", Z(w)) if w == 1 else T("; {n} Entitäten weggefallen", Z(w))
        s.append(teil + ".")
    rn, re_ = v.get("regeln_neu") or 0, v.get("regeln_entfernt") or 0
    if rn or re_:
        teile = (([T("{n} neue Regel", Z(rn)) if rn == 1 else T("{n} neue Regeln", Z(rn))] if rn else [])
                 + ([T("{n} Regel entfernt", Z(re_)) if re_ == 1 else T("{n} Regeln entfernt", Z(re_))] if re_ else []))
        s.append(", ".join(teile) + ".")
    t = z.get("tote_muster") or {}
    if zahl_ok(t.get("delta")) and t["delta"]:
        s.append(T("{n} tote Regelmuster ({n} → {n}).", V(t['delta']), Z(t['alt']), Z(t['neu'])))
    e = z.get("eigene_regel") or {}
    if zahl_ok(e.get("delta_pp")) and abs(e["delta_pp"]) >= FAZIT_ABDECKUNG_PP:
        s.append(T("Abdeckung mit eigener Regel {n} Prozentpunkte ({n} % → {n} %).", V(e['delta_pp'], 1), Z(e['alt_pct'], 1),
                   Z(e['neu_pct'], 1)))
    teile = []
    d = z.get("db_gb") or {}
    if zahl_ok(d.get("delta")) and d["delta"]:
        teile.append(T("Datenbank {n} GB ({n} %)", V(d['delta'], 2), V(d['delta_pct'], 1)) if zahl_ok(d.get("delta_pct"))
                     else T("Datenbank {n} GB", V(d['delta'], 2)))
    p = z.get("prognose_gb") or {}
    if zahl_ok(p.get("delta_pct")) and abs(p["delta_pct"]) >= FAZIT_PROGNOSE_PCT:
        teile.append(T("Prognose {n} GB", V(p['delta'], 2)))
    w = z.get("zuwachs_mb_woche") or {}
    if zahl_ok(w.get("delta_pct")) and abs(w["delta_pct"]) >= FAZIT_ZUWACHS_PCT:
        teile.append(T("Zuwachs je Woche {n} %", V(w['delta_pct'], 0)))
    if teile:
        satz = ", ".join(teile) + "."
        s.append(satz[:1].upper() + satz[1:])          # Englisch: „forecast …“ kann den Satz beginnen
    if not s and v.get("basis_zeit") is not None:
        s.append(T("Keine nennenswerte Veränderung."))
    return s
