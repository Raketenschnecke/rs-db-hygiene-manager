"""Spaltenfilter für die Tabelle Entitäten – nur Standardbibliothek.

Parameter f_<spalte> aus der Abfrage:
  Text   f_entity_id                       enthält; mit * als Platzhalter (fnmatch)
  Status f_status                          aktiv | deaktiviert | verwaist (beide Arten) | verwaist_geloescht |
                                           recex (vom Recorder ausgeschlossen, gleich welcher Status)
  Zahl   f_rows f_rows_24h f_lts_rows f_kurz_rows f_loeschbar f_attr_avg f_attr_anteil, in MB: f_attr_bytes f_attr_zuwachs_tag f_attr_loesch f_loesch_mb
                                           >1000  >=5  <10  <=10  =0  0  100-500  0,5-2  (Tausenderpunkt, Dezimalkomma)
  Datum  f_first_ts f_last_ts              <1.9.2026  >=8.10.2026  8.10.2026  1.9.2026-30.9.2026
  Wert   f_kurzzeit f_attribute f_langzeit regel:R14 | std | wert:30 Tage
  Herkunft f_herkunft (Text in Name/Datei und Tooltip), f_herkunft_art (geraet, yaml, …), f_device_id (genau),
           f_plattform (Integration genau, für „Ansehen“ der Empfehlungen)
  Labels f_labels enthält bzw. * und ? in der Liste „A, B“ (Labels an Entität und Gerät)
  Klasse f_device_class genau (z. B. power) | __ohne (keine device_class)
  Integration f_plattform genau (z. B. mqtt) | __ohne (ohne Registry-Eintrag)
  Label f_label genau ein Label (Entität oder Gerät) | __ohne; f_labels bleibt der Textfilter
  Hinweis f_hinweis __alle | __ohne | schutz | lz_kurz | attr_lang | kz_pkd | ueberstimmt | zaehler | sonst
Mehrfachauswahl und Ausschluss (alle Spalten): „|“ trennt Alternativen (ODER innerhalb der Spalte), „!“ am Anfang
schließt aus („alle außer …“), z. B. f_plattform=mqtt|zha, f_plattform=!mqtt|zha, f_entity_id=!*battery*|*rssi*.
Ein einzelner Wert ohne | und ! wirkt wie bisher, ältere Links bleiben gültig. Zwischen den Spalten gilt UND.
Ungültige Eingaben werden ignoriert und als Fehler je Spalte zurückgegeben.
"""
import datetime
import fnmatch
import re
import time

ZAHL_SPALTEN = ("rows", "rows_24h", "lts_rows", "kurz_rows", "loeschbar", "attr_avg", "attr_anteil",
                "loesch_summe", "loesch_states", "loesch_kurz", "loesch_lts", "loesch_attr_zeilen",
                "attr_zeilen", "attr_bytes", "attr_zuwachs_tag", "attr_loesch", "loesch_mb", "faktor_bestand")
# Attribut-Größen werden in MB gefiltert (Eingabe z. B. >50 oder 0,5-2), gespeichert sind Bytes
MB_SPALTEN = ("attr_bytes", "attr_zuwachs_tag", "attr_loesch", "loesch_mb")   # loesch_mb
DATUM_SPALTEN = ("first_ts", "last_ts", "kz_first_ts", "lts_first_ts")
WERT_SPALTEN = ("kurzzeit", "attribute", "langzeit")

_OP = r"(<=|>=|<|>|=)?"
_Z = r"(\d[\d.]*(?:,\d+)?)"              # Tausenderpunkt erlaubt, Dezimalkomma
_ZAHL = re.compile(rf"^{_OP}\s*{_Z}$")
_ZAHL_BEREICH = re.compile(rf"^{_Z}\s*-\s*{_Z}$")
_D = r"(\d{1,2})\.(\d{1,2})\.(\d{2}|\d{4})"
_DATUM = re.compile(rf"^{_OP}\s*{_D}$")
_DATUM_BEREICH = re.compile(rf"^{_D}\s*-\s*{_D}$")
TAG = 86400


class FilterFehler(ValueError):
    pass


def _zahl(s):
    return float(s.replace(".", "").replace(",", "."))


def _vergleich(op, x):
    return {
        "<": lambda v: v < x, "<=": lambda v: v <= x, ">": lambda v: v > x,
        ">=": lambda v: v >= x, "=": lambda v: v == x,
    }[op or "="]


def zahl_filter(ausdruck):
    a = ausdruck.strip()
    m = _ZAHL_BEREICH.match(a)
    if m:
        lo, hi = sorted((_zahl(m.group(1)), _zahl(m.group(2))))
        return lambda v: v is not None and lo <= v <= hi
    m = _ZAHL.match(a)
    if not m:
        raise FilterFehler("Zahl erwartet, z. B. >1000, <=10, 100-500")
    f = _vergleich(m.group(1), _zahl(m.group(2)))
    return lambda v: v is not None and f(v)


def _tagesbeginn(t, mo, j):
    j = int(j)
    j = j + 2000 if j < 100 else j
    try:
        datetime.date(j, int(mo), int(t))   # mktime würde 32.13. still in den Folgemonat umrechnen
        return time.mktime((j, int(mo), int(t), 0, 0, 0, 0, 0, -1))
    except (OverflowError, ValueError) as e:
        raise FilterFehler(f"ungültiges Datum: {t}.{mo}.{j}") from e


def datum_filter(ausdruck):
    """Vergleicht Zeitstempel (Sekunden) tagesgenau in der lokalen Zeitzone des Add-ons."""
    a = ausdruck.strip()
    m = _DATUM_BEREICH.match(a)
    if m:
        von = _tagesbeginn(*m.group(1, 2, 3))
        bis = _tagesbeginn(*m.group(4, 5, 6)) + TAG
        von, bis = min(von, bis - TAG), max(bis, von + TAG)
        return lambda ts: ts is not None and von <= ts < bis
    m = _DATUM.match(a)
    if not m:
        raise FilterFehler("Datum erwartet, z. B. <1.9.2026, >=8.10.2026, 1.9.2026-30.9.2026")
    op, beginn = m.group(1), _tagesbeginn(*m.group(2, 3, 4))
    ende = beginn + TAG
    f = {
        "<": lambda ts: ts < beginn, "<=": lambda ts: ts < ende, ">": lambda ts: ts >= ende,
        ">=": lambda ts: ts >= beginn, "=": lambda ts: beginn <= ts < ende, None: lambda ts: beginn <= ts < ende,
    }[op]
    return lambda ts: ts is not None and f(ts)


def text_filter(ausdruck):
    a = ausdruck.strip().lower()
    if "*" in a or "?" in a:
        return lambda s: fnmatch.fnmatchcase((s or "").lower(), a)
    return lambda s: a in (s or "").lower()


def status_werte(e):
    """Werte, unter denen die Entität im Statusfilter zählt; „verwaist“ steht für beide Arten, ohne die Deaktivierten."""
    werte = {e.get("status")}
    if e.get("status") == "verwaist_geloescht":
        werte.add("verwaist")
    if e.get("nicht_aufgezeichnet"):
        werte.add("recex")
    return werte


def status_filter(ausdruck):
    a = ausdruck.strip()
    if a not in ("aktiv", "deaktiviert", "verwaist", "verwaist_geloescht", "recex"):
        raise FilterFehler("aktiv, deaktiviert, verwaist, verwaist_geloescht oder recex erwartet")
    return lambda werte: a in werte


def wert_filter(ausdruck):
    a = ausdruck.strip()
    if a == "std":
        return lambda w: w is not None and not w.get("regel")
    if a.startswith("regel:"):
        rid = a[6:]
        return lambda w: w is not None and w.get("regel") == rid
    if a.startswith("wert:"):
        anz = a[5:]
        return lambda w: w is not None and w.get("anzeige") == anz
    raise FilterFehler("std, regel:<ID> oder wert:<Anzeige> erwartet")


def gleich_filter(ausdruck):
    a = ausdruck.strip()
    return lambda v: (v or "") == a


def klasse_filter(ausdruck):
    a = ausdruck.strip()
    return gleich_filter("" if a == "__ohne" else a)


# Hinweise und Schutz einer Entität als feste Kategorien – die Texte enthalten Zahlen und Regelnamen, daher nach ihrem Anfang
HINWEIS_ARTEN = {"schutz": "geschützt (🔒)", "lz_kurz": "Langzeit kürzer als Kurzzeit", "attr_lang": "Attribute länger als Kurzzeit",
                 "kz_pkd": "Kurzzeit wirkt erst bei höherem purge_keep_days", "ueberstimmt": "Entitätsregel überstimmt",
                 "zaehler": "Zähler-Schutz greift nicht", "sonst": "sonstiger Hinweis"}


def hinweis_arten(e):
    """Menge der Kategorien aus HINWEIS_ARTEN, die an der Entität hängen."""
    arten = set()
    if e.get("schutz"):
        arten.add("schutz")
    if e.get("geschuetzt"):
        arten.add("zaehler")
    for h in e.get("hinweise") or []:
        if h.startswith("Langzeit kürzer als Kurzzeit"):
            arten.add("lz_kurz")
        elif h.startswith("Attribute ") and "länger als Kurzzeit" in h:
            arten.add("attr_lang")
        elif h.startswith("Kurzzeit ") and "purge_keep_days" in h:
            arten.add("kz_pkd")
        elif "überstimmt durch" in h:
            arten.add("ueberstimmt")
        else:
            arten.add("sonst")
    return arten


def hinweis_filter(ausdruck):
    a = ausdruck.strip()
    if a == "__alle":
        return lambda arten: bool(arten)
    if a == "__ohne":
        return lambda arten: not arten
    if a in HINWEIS_ARTEN:
        return lambda arten: a in arten
    raise FilterFehler("__alle, __ohne oder eine Hinweisart (" + ", ".join(HINWEIS_ARTEN) + ") erwartet")


def label_filter(ausdruck):
    """Genau ein Label (Name wie in HA) oder __ohne = ohne Label; Entität und Gerät zählen."""
    a = ausdruck.strip()
    if a == "__ohne":
        return lambda namen: not namen
    return lambda namen: a in namen


def mehrfach(bauer, ausdruck):
    """„a|b“ = a ODER b, „!a|b“ = weder a noch b; jeder Teil wird mit bauer(teil) wie ein Einzelwert gebaut."""
    a = str(ausdruck).strip()
    nicht = a.startswith("!")
    if nicht:
        a = a[1:].strip()
    teile = [t.strip() for t in a.split("|")]
    if not a or any(not t for t in teile):
        raise FilterFehler("leerer Wert neben ! oder |")
    tests = [bauer(t) for t in teile]
    if nicht:
        return lambda v: not any(f(v) for f in tests)
    if len(tests) == 1:
        return tests[0]
    return lambda v: any(f(v) for f in tests)


def _wert_der_spalte(e, spalte):
    if spalte == "label":
        return {x["name"] for x in e.get("labels_info") or []}
    if spalte == "status":
        return status_werte(e)
    if spalte == "hinweis":
        return hinweis_arten(e)
    if spalte == "herkunft":
        return f"{e.get('herkunft') or ''} {e.get('herkunft_info') or ''}"
    if spalte == "loeschbar":
        return (e.get("loeschbar") or {}).get("states")
    if spalte in MB_SPALTEN:
        v = e.get(spalte)
        return None if v is None else v / 1e6
    if spalte in WERT_SPALTEN:
        return (e.get("werte") or {}).get(spalte)
    return e.get(spalte)


def baue(parameter):
    """parameter: Mapping (z. B. request.query). Liefert (prädikat, fehler je Spalte, aktive Filter)."""
    tests, fehler, aktiv = [], {}, {}
    for schluessel, roh in parameter.items():
        if not schluessel.startswith("f_") or not str(roh).strip():
            continue
        spalte = schluessel[2:]
        if spalte in ("entity_id", "herkunft", "labels"):
            bauer = text_filter
        elif spalte in ("herkunft_art", "device_id", "trend"):   # trend
            bauer = gleich_filter
        elif spalte in ("device_class", "plattform"):   # Integration wie Klasse, __ohne = ohne Integration
            bauer = klasse_filter
        elif spalte == "status":
            bauer = status_filter
        elif spalte == "hinweis":
            bauer = hinweis_filter
        elif spalte == "label":
            bauer = label_filter
        elif spalte in ZAHL_SPALTEN:
            bauer = zahl_filter
        elif spalte in DATUM_SPALTEN:
            bauer = datum_filter
        elif spalte in WERT_SPALTEN:
            bauer = wert_filter
        else:
            continue
        try:
            f = mehrfach(bauer, roh)
        except FilterFehler as x:
            fehler[spalte] = str(x)
            continue
        aktiv[spalte] = roh
        tests.append((spalte, f))

    def praedikat(e):
        return all(f(_wert_der_spalte(e, sp)) for sp, f in tests)

    return praedikat, fehler, aktiv


def optionen(entitaeten):
    """Auswahlwerte für die Wertspalten: vorkommende Regel-IDs und Anzeigewerte."""
    out = {}
    for art in WERT_SPALTEN:
        regeln, werte = set(), set()
        for e in entitaeten:
            w = (e.get("werte") or {}).get(art)
            if not w:
                continue
            if w.get("regel"):
                regeln.add(w["regel"])
            werte.add(w.get("anzeige"))
        out[art] = {"regeln": sorted(regeln, key=lambda r: (r.startswith("E:"), r)), "werte": sorted(werte, key=_sortwert)}
    # Vorkommende Klassen (device_class) für die Auswahl im Spaltenfilter
    out["device_class"] = sorted({e.get("device_class") for e in entitaeten if e.get("device_class")})
    out["plattform"] = sorted({e.get("plattform") for e in entitaeten if e.get("plattform")})
    out["label"] = sorted({x["name"] for e in entitaeten for x in e.get("labels_info") or []}, key=str.casefold)
    out["anzahl"] = anzahlen(entitaeten)
    return out


def _werte_fuer_anzahl(e):
    """Je Auswahlspalte die Werte, unter denen eine Entität in der Mehrfachauswahl mitzählt (wie die Filter oben)."""
    arten = hinweis_arten(e)
    labels = {x["name"] for x in e.get("labels_info") or []}
    out = {"status": list(status_werte(e)),
           "hinweis": sorted(arten) + (["__alle"] if arten else ["__ohne"]),
           "label": sorted(labels) or ["__ohne"],
           "device_class": [e.get("device_class") or "__ohne"],
           "plattform": [e.get("plattform") or "__ohne"],
           "herkunft_art": [e.get("herkunft_art") or ""],
           "trend": [e.get("trend") or ""]}
    for art in WERT_SPALTEN:
        w = (e.get("werte") or {}).get(art)
        if w:
            out[art] = [f"regel:{w['regel']}" if w.get("regel") else "std", f"wert:{w.get('anzeige')}"]
    return out


def anzahlen(entitaeten):
    """{spalte: {wert: Anzahl Entitäten}} über alle Entitäten – Trefferzahlen in der Mehrfachauswahl."""
    out = {}
    for e in entitaeten:
        for spalte, werte in _werte_fuer_anzahl(e).items():
            z = out.setdefault(spalte, {})
            for w in werte:
                if w:
                    z[w] = z.get(w, 0) + 1
    return out


def _sortwert(anzeige):
    """Sortiert '7 Tage' < '30 Tage' < '1 Jahr' < Sonderwerte."""
    m = re.match(r"^(\d+) (Tag|Tage|Woche|Wochen|Monat|Monate|Jahr|Jahre)$", anzeige or "")
    if not m:
        return (1, anzeige or "")
    faktor = {"Tag": 1, "Tage": 1, "Woche": 7, "Wochen": 7, "Monat": 30, "Monate": 30, "Jahr": 365, "Jahre": 365}[m.group(2)]
    return (0, int(m.group(1)) * faktor)
