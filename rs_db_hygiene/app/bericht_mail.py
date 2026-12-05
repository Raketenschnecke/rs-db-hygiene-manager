"""Statusbericht als fertige Mail (Betreff, Text, HTML) – Punkt 380 (0.6.3b3).

Die App setzt den Bericht komplett zusammen; die HA-Automation holt ihn über die Aktion rs_db_hygiene.bericht_erstellen ab
(Antwortfeld `mail`) und versendet ihn nur noch (smtp.send_message: title = mail.betreff, message = mail.text,
html = mail.html). Die App selbst sendet nichts ins Netz.

Reine Funktion ohne Datei- oder Netzzugriff: mail(b) bekommt das Ergebnis von bericht.baue und gibt ein Dict zurück. Sie nutzt nur
Inhalte aus b; bei details=zahlen enthält b keine Entity-IDs, also auch die Mail nicht. Alle Werte aus b werden für HTML
escaped. Wirft nie: Fehlt ein Wert, steht „–“; scheitert die Darstellung ganz, liefert sie einen kurzen Hinweistext.
Inline-CSS und Tabellen, weil Mailprogramme <style> oft ignorieren (Outlook rendert mit Word: keine nth-child-Regeln, daher
Zebramuster und Hintergründe direkt je Zeile, mit bgcolor zusätzlich zu style).
Punkt 400 (0.7.1b12): Sprache aus Parameter sprache oder b["stand"]["sprache"] (von bericht.baue gesetzt), Texte über
berichttext.tr (Wörterbuch bericht_en.json). Neues Layout: Themenblöcke mit dezenter Kopfzeile getrennt, Tabellen nur so breit
wie ihr Inhalt, Zeilen im Zebramuster. Die deutsche Textfassung bleibt unverändert.
Punkt 401 (0.7.1b13): Karten-Layout mit fester Breite für Outlook (siehe Abschnitt HTML). Punkt 402: Links in die App.
"""
import datetime
import html
import re
import urllib.parse

import berichttext as bt

t_ = bt.t_
AMPEL_TEXT = {"gruen": t_("grün"), "gelb": t_("gelb"), "rot": t_("rot")}
AMPEL_FARBE = {"gruen": "#2e7d32", "gelb": "#f9a825", "rot": "#c62828"}
# Punkt 423: Werte der Karte „Läufe“; Gelb dunkler als die Ampelfarbe, damit Schrift auf Weiß lesbar bleibt (Kontrast ≥ 3:1)
LAUF_FARBE = {"ok": "#2e7d32", "fehler": "#c62828", "gelb": "#b07800"}
WERTUNG_FARBE = {"besser": "#2e7d32", "schlechter": "#c62828"}
GRUPPEN = (("abdeckung", t_("Abdeckung")), ("drift", t_("Drift")), ("wirkung", t_("Wirkung")))
# (Stufe im Bericht, Farbe, Anzeigename, Erklärung)
REGELCHECK = (("rot", "#c62828", t_("rot"),
               t_("Datenverlust möglich: Eine Regel wirkt ganz oder teilweise nicht, und die geltende Regel hält Daten kürzer als die überstimmte.")),
              ("gelb", "#f9a825", t_("gelb"),
               t_("Pflege: Eine Regel wirkt ganz oder teilweise nicht, ohne dass Daten kürzer gehalten werden, oder das Regelwerk lässt sich verdichten (doppelte Muster, zusammenlegbare Regeln, lange Listen statt Platzhalter).")),
              ("grau", "#757575", t_("grau"), t_("Hinweis: Eine Regel ist überflüssig oder wird meist von anderen Regeln überstimmt.")),
              ("tot", "#ad1457", t_("tot"), t_("Regeln mit Mustern, zu denen es keine Entität mehr gibt (gelöscht oder nirgends mehr bekannt); umbenannte Entitäten stehen unter „Verdacht auf Umbenennung“.")))
PROGNOSE_TEXT = t_("Die Prognose hängt stark vom Zeitraum ab: Sie zeigt, wie groß die Datenbank wird, wenn die aktiven Regeln so "
                   "lange wirken. Jede Entität zählt mit ihrer Vorhaltezeit, höchstens mit diesem Zeitraum; Daten mit langer oder "
                   "unbegrenzter Vorhaltezeit wachsen über den ganzen Zeitraum.")
ZUWACHS_TEXT = t_("Zuwachs gemessen: neue Zeilen laut Zuwachs-Statistik. Erwartet: aus der Schreibrate der aktiven Entitäten "
                  "geschätzt, liegt meist etwas höher.")

# Layout (Punkt 400): dezente Farben, überall gleich
SCHRIFT = "font-family:'Segoe UI',Arial,Helvetica,sans-serif;font-size:14px;color:#222"
KOPF_GRUND, KOPF_LINIE = "#e8edf2", "#607d8b"
ZEBRA = "#f6f8fa"
LINIE = "#e3e7eb"
GRAU = "#5f6b76"
GELB_TEXT = "#b07d00"     # Punkt 440: Gelb als Schriftfarbe (Ampelgelb #f9a825 ist auf Weiß zu hell)


def _e(x):
    return html.escape(str(x), quote=True)


class _S:
    """Sprachgebundene Helfer für eine Mail (kein globaler Zustand: mail() kann parallel laufen)."""

    def __init__(self, sprache):
        self.sp = bt.sprache_norm(sprache)

    def t(self, text, *werte):
        return bt.tr(self.sp, text, *werte)

    def h(self, text, *roh):
        """Wie t, aber als HTML: der Text wird escaped, die Werte (fertiges HTML) nicht."""
        return bt.einsetzen(_e(bt.tr(self.sp, text)), *roh)

    def z(self, x, n=None):
        return bt.zahl(self.sp, x, n)

    def vz(self, x, n=None):
        return bt.vz(self.sp, x, n)

    def zeit(self, ts, art="zeit"):
        return bt.datum(self.sp, ts, art)


def _sprache_von(b):
    return (b.get("stand") or {}).get("sprache") if isinstance(b, dict) and isinstance(b.get("stand"), dict) else None


def _tage(t, nach=False, s=None, kurz=False):
    """1825 → „1.825 Tage (≈ 5 Jahre)“ bzw. mit nach=True „nach 1.825 Tagen (≈ 5 Jahren)“.
    kurz=True (Punkt 437, Zeilentext der Kennzahlen-Tabelle): ab einem Jahr nur „nach ≈ 5 Jahren“, sonst wie nach=True."""
    s = s or _S("de")
    if not bt.zahl_ok(t) or t <= 0:
        return s.t("im Prognosezeitraum") if nach else "–"
    j = round(t / 365, 1)
    js = s.z(int(j) if j == int(j) else j)
    if nach and kurz and t >= 365:
        return s.t("nach ≈ {n} Jahr", js) if j == 1 else s.t("nach ≈ {n} Jahren", js)
    if nach:
        return s.t("nach {n} Tagen (≈ {n} Jahr)", s.z(t), js) if j == 1 else s.t("nach {n} Tagen (≈ {n} Jahren)", s.z(t), js)
    return s.t("{n} Tage (≈ {n} Jahr)", s.z(t), js) if j == 1 else s.t("{n} Tage (≈ {n} Jahre)", s.z(t), js)


def _g(b, abschnitt, feld):
    return ((b.get(abschnitt) or {}) if isinstance(b, dict) else {}).get(feld)


def _wert(z, seite, s):
    """Anzeige eines Werts einer Vergleichszeile (seite = alt | neu)."""
    w = z.get(seite)
    if w is None:
        return "–"
    if z["schluessel"] == "eigene_regel":
        p = z.get(f"{seite}_pct")
        return f"{s.z(w)} ({s.z(p, 1)} %)" if bt.zahl_ok(p) else s.z(w)
    n = 2 if z["einheit"] == "GB" else 1 if z["einheit"] == "MB" else None
    return f"{s.z(w, n)} {z['einheit']}".strip()


def _delta(z, v, s):
    if z["schluessel"] == "regeln_aktiv" and v.get("regeln_neu") is not None:
        return s.t("{n} neu, {n} entfernt", s.z(v["regeln_neu"]), s.z(v["regeln_entfernt"]))
    if z.get("delta") is None:
        return "–"
    n = 2 if z["einheit"] == "GB" else 1 if z["einheit"] == "MB" else None
    t = f"{s.vz(z['delta'], n)} {z['einheit']}".strip()
    if z["schluessel"] == "eigene_regel" and bt.zahl_ok(z.get("delta_pp")):
        # Punkt 436 (Andreas 04.12.2026): Anteil zuerst, danach die Anzahl – Pfeil und Farbe richten sich nach dem Anteil;
        # Einheit Prozentpunkte („%-Pkt.“, englisch „pp“), nicht „%“ (das wäre eine relative Änderung)
        return s.t("{n} %-Pkt. ({n})", s.vz(z["delta_pp"], 1), t)
    if bt.zahl_ok(z.get("delta_pct")):
        t += f" ({s.vz(z['delta_pct'], 1)} %)"
    return t


def _zeilen_text(z, s):
    if z["schluessel"] == "prognose_gb" and z.get("prognose_tage"):
        return s.t("Prognose {x}", _tage(z.get("prognose_tage"), True, s, kurz=True))
    return z["text"]


def _vergleich_kopf(b, s):
    v = b.get("vergleich") or {}
    if v.get("basis_zeit") is None:
        return None
    t, datum = v.get("basis_tage"), s.zeit(v["basis_zeit"], "datum")
    if t is None:
        return datum
    return s.t("{x} ({n} Tag)", datum, s.z(t)) if t == 1 else s.t("{x} ({n} Tage)", datum, s.z(t))


def _ampel(b, s):
    a = AMPEL_TEXT.get(b.get("ampel"))
    return s.t(a) if a else "–"


def betreff(b, jetzt=None, s=None):
    s = s or _S(_sprache_von(b))
    erstellt = _g(b, "stand", "erstellt")
    # Punkt 415: Betreff „RS DB Hygiene Manager – Statusbericht 03.12.2026 (Ampelstatus: rot)“
    return s.t("RS DB Hygiene Manager – Statusbericht {x} (Ampelstatus: {x})", s.zeit(erstellt if bt.zahl_ok(erstellt) else jetzt, "datum"),
               _ampel(b, s))


def _seit(b):
    """Punkt 406: Datum des Tagesstands, mit dem verglichen wurde (JJJJ-MM-TT wie der Dateiname des Stands), sonst None."""
    z = _g(b, "stand", "vergleich_zeit")
    try:
        return datetime.date.fromtimestamp(z).isoformat() if isinstance(z, (int, float)) and not isinstance(z, bool) else None
    except (OverflowError, OSError, ValueError):
        return None


def _neu_seit(b, s):
    k = _vergleich_kopf(b, s)
    return s.t("Neu seit {x}", k) if k else s.t("Neu seit Vergleichsstand")


def _entitaeten(n, s):
    return s.t("{n} Entität", s.z(n)) if n == 1 else s.t("{n} Entitäten", s.z(n))


def _schreibraten_text(b, s):
    zt = s.z(_g(b, "stand", "zeitraum_tage"))
    return s.t("Schreibratensprünge ({n} Tage gegen die {n} Tage davor)", zt, zt)


def _zeitraum_text(b, s):
    """Punkt 444: bei vergleich_monate „Zeitraum 3 Monate (seit 01.09.2026)“, sonst „Zeitraum 7 Tage“."""
    m, von = _g(b, "stand", "vergleich_monate"), _g(b, "stand", "zeitraum_von")
    if m and von:
        try:
            d = datetime.date.fromisoformat(von)
        except (TypeError, ValueError):
            d = None
        if d is not None:
            return (s.t("Zeitraum 1 Monat (seit {x})", s.zeit(d, "datum")) if m == 1
                    else s.t("Zeitraum {n} Monate (seit {x})", s.z(m), s.zeit(d, "datum")))
    return s.t("Zeitraum {n} Tage", s.z(_g(b, "stand", "zeitraum_tage")))


def _kopfzeile(b, s):
    k = _vergleich_kopf(b, s)
    return (_zeitraum_text(b, s) + " · " + s.t("Analyse {x}", s.zeit(_g(b, "stand", "analyse_zeit")))
            + (" · " + s.t("Vergleichsstand {x}", k) if k else ""))


def _prognose_hinweis(b, s, html_fassung=False):
    """Erläuterung zur Prognose; als HTML mit hervorgehobenen Zeiträumen und dem Satz zu den Kacheln der App."""
    a, c = _tage(_g(b, "wirkung", "prognose_tage"), s=s), _tage(_g(b, "wirkung", "purge_keep_days"), s=s)
    if html_fassung:
        return s.h("Dieser Bericht und der Sensor „Prognose“ der Integration rechnen mit der App-Option „Prognosezeitraum für Sensor "
                   "und Statusbericht“ = {x}. Die Kacheln der App rechnen mit dem Feld „Prognosezeitraum“ oben in der App (Standard "
                   "1 Jahr, im Browser gemerkt) und zeigen bei anderem Zeitraum einen anderen Wert. Zum Vergleich: purge_keep_days "
                   "in HA = {x}.", f"<b>{_e(a)}</b>", f"<b>{_e(c)}</b>")
    return s.t("Dieser Bericht und der Sensor „Prognose“ der Integration rechnen mit der App-Option „Prognosezeitraum für Sensor und "
               "Statusbericht“ = {x}. Zum Vergleich: purge_keep_days in HA = {x}.", a, c)


def text(b, s=None):
    """Textfassung der Mail (für Mailprogramme ohne HTML)."""
    s = s or _S(_sprache_von(b))
    t = s.t
    v = b.get("vergleich") or {}
    z = []
    a = z.append
    a(t("RS DB Hygiene Manager – Statusbericht"))
    a(_kopfzeile(b, s))
    a(t("Ampelstatus: {x}", _ampel(b, s)))
    for g in b.get("ampel_gruende") or []:
        a(f"- {g}")
    # Punkt 440: Abschnitt „Hinweis“ wie in der HTML-Fassung
    a("")
    a(t("Hinweis"))
    a(t("Rot:") + " " + t("möglicher ungewollter Datenverlust, z. B. durch inkonsistentes Regelwerk"))
    a(t("Gelb:") + " " + t("Pflegebedarf, z. B. inkonsistentes Regelwerk; kein Datenverlust zu erwarten"))
    # 0.7.3b3 (Andreas 05.12.2026): Regelcheck und Empfehlungen direkt unter dem Ampelstatus
    a("")
    a(t("Regelcheck (offene Hinweise des Regelwerk-Checks, siehe Reiter „Regeln“)"))
    for stufe, _f, name, erkl in REGELCHECK:
        a(f"- {t(name)} {s.z(_g(b, 'regelcheck', stufe))}: {t(erkl)}")
    a("")
    a(t("Empfehlungen (aktuell offene Regel-Empfehlungen der App, siehe Reiter „Empfehlungen“)"))
    emp = b.get("empfehlungen") or []
    for e in emp:
        a("- " + t("{x}: {x}, Ersparnis ca. {n} MB", e.get("text"), _entitaeten(e.get("entitaeten"), s), s.z(e.get("ersparnis_mb"), 1)))
    if not emp:
        a("- " + t("keine"))
    if v.get("basis_zeit") is not None:
        if v.get("fazit"):
            a("")
            a(t("Was hat sich seit {x} verändert?", s.zeit(v["basis_zeit"], "kurz")))
            for x in v["fazit"]:
                a(f"- {x}")
        a("")
        a(t("Veränderung zum Vergleichsstand"))
        if v.get("hinweis"):
            a(f"({v['hinweis']})")
        for r in v.get("zeilen") or []:
            if r["alt"] is None and r["neu"] is None:
                continue
            a(f"- {_zeilen_text(r, s)}: {_wert(r, 'alt', s)} → {_wert(r, 'neu', s)}: {_delta(r, v, s)}")
            if r["schluessel"] == "entitaeten" and v.get("neu") is not None:
                a("  " + t("neu {n}, weggefallen {n}", s.z(v["neu"]), s.z(v["weggefallen"])))
    a("")
    a(t("Abdeckung"))
    a("- " + t("Aktive Entitäten: {n}", s.z(_g(b, "abdeckung", "entitaeten"))))
    a("- " + t("Mit eigener Regel: {n} ({n} %)", s.z(_g(b, "abdeckung", "eigene_regel")), s.z(_g(b, "abdeckung", "eigene_regel_pct"), 1)))
    a("- " + t("Nur Standard: {n}", s.z(_g(b, "abdeckung", "nur_standard"))))
    a("- " + t("{x}: {n}, davon ohne Regel: {n}", _neu_seit(b, s), s.z(_g(b, "abdeckung", "neu_seit_stichtag")),
               s.z(_g(b, "abdeckung", "neu_ohne_regel"))))
    a(t("Drift"))
    a("- " + t("Tote Regelmuster: {n}", s.z(_g(b, "drift", "tote_muster"))))
    a("- " + t("Regeln ohne Treffer: {n}", s.z(_g(b, "drift", "regeln_ohne_treffer"))))
    a("- " + t("Verdacht auf Umbenennung: {n}", s.z(_g(b, "drift", "umbenennung_verdacht_anzahl"))))
    a("- " + t("Entitäten nicht in HA: {n}", s.z(_g(b, "drift", "verwaist"))))
    a("- " + t("Langzeitstatistik ohne Entität: {n}", s.z(_g(b, "drift", "lts_ohne_entitaet"))))
    a(f"- {_schreibraten_text(b, s)}: {s.z(_g(b, 'drift', 'schreibrate_sprung_anzahl'))}")
    a(t("Wirkung"))
    a("- " + t("Datenbank heute: {n} GB", s.z(_g(b, "wirkung", "db_gb"), 2)))
    a("- " + t("Prognose: Datenbank {x}: {n} GB", _tage(_g(b, "wirkung", "prognose_tage"), True, s), s.z(_g(b, "wirkung", "prognose_gb"), 2)))
    a("- " + t("Zuwachs je Woche: gemessen {n} MB, erwartet {n} MB", s.z(_g(b, "wirkung", "zuwachs_mb_woche"), 1),
               s.z(_g(b, "wirkung", "zuwachs_prognose_mb_woche"), 1)))
    a("- " + t("Gelöschte Zeilen: {n}", s.z(_g(b, "wirkung", "geloescht_zeilen"))))
    a(f"  ({t(PROGNOSE_TEXT)} {_prognose_hinweis(b, s)} {t(ZUWACHS_TEXT)})")
    a(t("Läufe"))
    a("- " + t("Gesamt {n}, ok {n}, Fehler {n}, abgebrochen {n}, Nächte ohne Lauf {n}",
               *(s.z(_g(b, "laeufe", k)) for k in ("gesamt", "ok", "fehler", "abgebrochen", "naechte_ohne_lauf"))))
    return "\n".join(z)


# ---------------------------------------------------------------- HTML (Punkt 401: Karten-Layout für Outlook)
# Alles steckt in einer Tabelle mit fester Breite (Outlook ignoriert max-width), jeder Themenblock ist eine Karte mit Rahmen und
# Kopfbalken, zwischen den Karten eine Leerzeile. Hierarchie: Mailtitel 20 px > Kartentitel 16 px > Gruppe 14 px fett > Zeile 14 px.
# Feste Zeilenhöhe mit mso-line-height-rule, damit Outlook die Zeilen nicht aufbläht; keine Listen (ul), nur Tabellenzeilen.
BREITE = 680
SEITE = "#f3f5f7"
KARTE_LINIE = "#d5dbe1"
GRUPPE_LINIE = "#b0bec5"
EINZUG, EINZUG_UNTER = 14, 30
LH = "line-height:20px;mso-line-height-rule:exactly"
LINK_FARBE = "#1565c0"
# Punkt 434: Pfeil hinter verlinkten Unterpunkten, einheitlich für alle Karten (zuerst im Regelcheck, Andreas 02.12.2026)
LINK_PFEIL = f'<span style="color:{LINK_FARBE};font-weight:normal"> ↗</span>'
# Punkt 402: Ziele der Links in die App (Reiter und Filter wie in index.html, sprungZiel); Schlüssel = Vergleichszeile oder Karte
# Punkt 463 (0.7.3b1): Sprung-Engine – ein Link trägt nur noch die Sprung-ID und das Datum des Berichts (?sprung=<id>&stand=JJJJ-MM-TT).
# Was eine ID in der App öffnet (Reiter, Filter, Datenquelle), steht an EINER Stelle in der App (index.html, SPRUNG_ZIELE); die Mail
# kennt die Oberfläche nicht mehr. Die IDs sind ein Vertrag mit verschickten Mails: nicht umbenennen, nur ergänzen.
SPRUNG_IDS = frozenset({"entitaeten", "nur_standard", "ohne_regel", "regeln_aktiv", "neu_ohne_regel", "tote_muster",
                        "regeln_ohne_treffer", "umbenennung", "verwaist", "lts_ohne_entitaet", "prognose_gb", "laeufe", "regelcheck",
                        "empfehlungen", "schreibrate_sprung",       # Punkt 462: Entitäten mit Schreibratensprung laut Bericht
                        "vorlauf_neu",                              # Punkt 461 D: Dialog „Neue Entitäten“ (HA:standard)
                        # Punkt 478 (0.7.3b3): Vorlauf-Warnungen der Ampel → betroffene Entitäten wie Knopf im Banner
                        "vorlauf_pkd", "vorlauf_kurzzeit", "vorlauf_langzeit",
                        *("regelcheck_" + st for st in ("rot", "gelb", "grau", "tot")),
                        *("empfehlung_" + a for a in ("gruppe", "klasse", "unbenutzt", "herkunft", "entitaet", "verwaist", "event",
                                                      "langzeit", "attribute"))})
LINK_ZIEL = SPRUNG_IDS      # alter Name (Punkt 402), Prüfungen „ziel in LINK_ZIEL“ bleiben gültig

# 0.7.3b2 (Andreas 05.12.2026, „Neutrale Kurzcodes“): In der Adresse steht nicht der interne Name, sondern ein neutraler Kurzcode.
# VERTRAG mit verschickten Mails: Codes nie ändern, nie neu vergeben, nur hinten anfügen. Dieselbe Tabelle steht als SPRUNG_CODES in
# static/index.html (Test prüft Gleichheit). Links mit den internen Namen (0.7.3b1) bleiben dort als Alias gültig.
SPRUNG_CODES = {
    "entitaeten": "j01", "nur_standard": "j02", "ohne_regel": "j03", "regeln_aktiv": "j04", "neu_ohne_regel": "j05",
    "tote_muster": "j06", "regeln_ohne_treffer": "j07", "umbenennung": "j08", "verwaist": "j09", "lts_ohne_entitaet": "j10",
    "prognose_gb": "j11", "laeufe": "j12", "regelcheck": "j13", "empfehlungen": "j14", "schreibrate_sprung": "j15",
    "vorlauf_neu": "j16", "regelcheck_rot": "j17", "regelcheck_gelb": "j18", "regelcheck_grau": "j19", "regelcheck_tot": "j20",
    "empfehlung_gruppe": "j21", "empfehlung_klasse": "j22", "empfehlung_unbenutzt": "j23", "empfehlung_herkunft": "j24",
    "empfehlung_entitaet": "j25", "empfehlung_verwaist": "j26", "empfehlung_event": "j27", "empfehlung_langzeit": "j28",
    "empfehlung_attribute": "j29", "vorlauf_pkd": "j30", "vorlauf_kurzzeit": "j31", "vorlauf_langzeit": "j32",
}
SPRUNG_NAME = {c: n for n, c in SPRUNG_CODES.items()}
assert set(SPRUNG_CODES) == SPRUNG_IDS and len(SPRUNG_NAME) == len(SPRUNG_CODES)


def sprung_name(code_oder_name):
    """Kurzcode (ab 0.7.3b2) oder interner Name (0.7.3b1) → interner Name; unbekannt → unverändert."""
    return SPRUNG_NAME.get(code_oder_name, code_oder_name)


class _Link(str):
    """Punkt 463: Adresse des App-Panels samt Datum des Berichts (stand), das jeder Sprung-Link mitträgt."""
    stand = None


# Punkt 403 (Andreas, 02.12.2026): Einzellinks nur, wo sie genauer springen als der Link der Karte – „Aktive Entitäten“ führt
# wie die Karte in den Reiter Entitäten und bekommt keinen eigenen Link
OHNE_EINZELLINK = {"entitaeten"}
SCHRIFTART = "font-family:'Segoe UI',Arial,Helvetica,sans-serif"
_SCHRIFT_ZELLE = re.compile(r'(<(?:td|th|div)\b[^>]*?) style="')


def _td(inhalt, rechts=False, extra="", unter=False):
    links = EINZUG_UNTER if unter else EINZUG
    stil = (f"padding:5px {EINZUG}px 5px {links}px;border-bottom:1px solid {LINIE};{LH}" + (";white-space:nowrap" if rechts else "")
            + (f";color:{GRAU}" if unter else "") + extra)
    ausr = ' align="right"' if rechts else ""
    return f'<td{ausr} style="{stil}">{inhalt}</td>'


def _tr(zellen, i):
    """Zeile im Zebramuster: jede zweite Zeile hellgrau (bgcolor zusätzlich zu style für Outlook)."""
    grund = f' bgcolor="{ZEBRA}" style="background:{ZEBRA}"' if i % 2 else ""
    return f"<tr{grund}>{''.join(zellen)}</tr>"


def _th(inhalt, rechts=False):
    return (f'<th align="{"right" if rechts else "left"}" style="padding:7px {EINZUG}px 5px;border-bottom:1px solid {GRUPPE_LINIE};'
            f'font-size:12px;font-weight:bold;color:{GRAU};white-space:nowrap;{LH}">{inhalt}</th>')


def _gruppe(titel, spalten):
    """Zwischenüberschrift in einer Karte (Ebene 3): fett, so groß wie die Zeilen, mit Linie darunter."""
    return (f'<tr><td colspan="{spalten}" style="padding:12px {EINZUG}px 4px;border-bottom:1px solid {GRUPPE_LINIE};'
            f'font-size:14px;font-weight:bold;color:#263238;{LH}">{_e(titel)}</td></tr>')


def _tab(zeilen_html):
    return ('<table width="100%" cellpadding="0" cellspacing="0" border="0" style="border-collapse:collapse;font-size:14px">'
            + "".join(zeilen_html) + "</table>")


def _klein(inhalt, abstand=f"8px {EINZUG}px"):
    return (f'<div style="padding:{abstand};color:{GRAU};font-size:12px;line-height:17px;mso-line-height-rule:exactly">'
            f"{inhalt}</div>")


def _link_ok(link):
    return isinstance(link, str) and (link.startswith("https://") or link.startswith("http://"))


def _a(link, ziel, inhalt_html, stil="", extra=None, pfeil=False):
    """Punkt 402: inhalt_html als Link in die App (link = Adresse des App-Panels, ziel = Sprung-ID aus SPRUNG_IDS); ohne link unverändert.
    Punkt 463: der Link trägt nur sprung=<ID> und stand=<Berichtsdatum>; extra wird nicht mehr gebraucht (die App holt z. B. das
    Datum des Vergleichsstands selbst aus dem zuletzt gespeicherten Bericht) und bleibt nur für Aufrufer außerhalb.
    Punkt 434: pfeil = kleiner blauer Pfeil ↗ hinter dem Text wie im Regelcheck (nur wenn tatsächlich verlinkt)."""
    if not _link_ok(link) or ziel not in SPRUNG_IDS:
        return inhalt_html
    par = {"sprung": SPRUNG_CODES[ziel], **({"stand": link.stand} if getattr(link, "stand", None) else {})}
    href = str(link) + "?" + urllib.parse.urlencode(par)
    return (f'<a href="{_e(href)}" style="color:{LINK_FARBE};text-decoration:none{stil}">{inhalt_html}'
            f'{LINK_PFEIL if pfeil else ""}</a>')


def _karte(titel, inhalt, s=None, link=None, ziel=None, titel_html=None):
    """Themenblock als Karte: Rahmen, Kopfbalken (Ebene 2) und Inhalt in einer Tabelle. Mit link: rechts im Balken „Im Browser öffnen“ (nicht „App“: klingt nach der Companion-App).
    titel_html (Punkt 421): fertiges HTML für den Kopfbalken statt des Textes titel (Statuskarte mit eingefärbtem Statuswort)."""
    if titel_html is not None:
        titel = ""
    titel_html = titel_html if titel_html is not None else _e(titel) if titel is not None else ""
    if titel is not None and s is not None and _link_ok(link) and ziel in LINK_ZIEL:
        titel_html = ('<table width="100%" cellpadding="0" cellspacing="0" border="0" style="border-collapse:collapse"><tr>'
                      f'<td style="font-size:16px;font-weight:bold;color:#263238;{LH}">{titel_html}</td>'
                      f'<td align="right" style="font-size:12px;font-weight:normal;white-space:nowrap;{LH}">'
                      f'{_a(link, ziel, _e(s.t("Im Browser öffnen ›")))}</td></tr></table>')
    kopf = ("" if titel is None else
            f'<tr><td bgcolor="{KOPF_GRUND}" style="background:{KOPF_GRUND};border-left:4px solid {KOPF_LINIE};'
            f'padding:8px {EINZUG}px;font-size:16px;font-weight:bold;color:#263238;{LH}">{titel_html}</td></tr>')
    return (f'<table width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="#ffffff" '
            f'style="border-collapse:collapse;background:#ffffff;border:1px solid {KARTE_LINIE}">{kopf}'
            f'<tr><td style="padding:0 0 6px">{inhalt}</td></tr></table>')


def _abstand(h=20):
    return f'<tr><td height="{h}" style="height:{h}px;font-size:0;line-height:0">&nbsp;</td></tr>'


def _ampel_karte(b, s, link=None):
    """Punkt 421 (0.7.1b31): Ampel als Karte wie die Blöcke darunter – Kopfbalken „Ampelstatus: <Statuswort>“ (nur das Statuswort
    eingefärbt, Punkt 415), Gründe als Liste mit quadratischen Markern in der Ampelfarbe und gleichem Einzug wie „Was hat sich
    verändert?“, die Hinweise zur Datenlage (b["datenlage"], Ende von ampel_gruende) grau darunter."""
    farbe = AMPEL_FARBE.get(b.get("ampel"), "#757575")
    ag = [g for g in b.get("ampel_gruende") or [] if isinstance(g, str)]
    dl = b.get("datenlage") if isinstance(b.get("datenlage"), list) else []
    n = max(len(ag) - len(dl), 0) if ag[len(ag) - len(dl):] == dl else len(ag)
    gruende, daten = ag[:n], ag[n:]
    # Punkt 422: Marker in der Farbe des einzelnen Grundes (rot/gelb), nicht der Gesamtampel; ohne ampel_stufen (ältere Berichte) wie bisher
    st = b.get("ampel_stufen") if isinstance(b.get("ampel_stufen"), list) and len(b.get("ampel_stufen")) == len(ag) else None
    marker = [AMPEL_FARBE.get(st[i], farbe) if st else farbe for i in range(len(gruende))]
    # eigene Zellen statt <span>: Outlook (Word) ignoriert padding an Inline-Elementen
    titel_html = ('<table cellpadding="0" cellspacing="0" border="0" style="border-collapse:collapse"><tr>'
                  f'<td style="padding:0 8px 0 0;font-size:16px;font-weight:bold;color:#263238;{LH}">{_e(s.t("Ampelstatus:"))}</td>'
                  f'<td bgcolor="{farbe}" style="background:{farbe};color:#ffffff;padding:1px 14px;font-size:16px;font-weight:bold;{LH}">'
                  f'{_e(_ampel(b, s))}</td></tr></table>')
    p = []
    # Punkt 463: Sprung-ID je Grund (b["ampel_ziele"], parallel zu ampel_gruende) – z. B. Schreibratensprung → genau diese Entitäten
    zl = b.get("ampel_ziele") if isinstance(b.get("ampel_ziele"), list) and len(b.get("ampel_ziele")) == len(ag) else [None] * len(ag)
    if gruende:
        p.append(_tab([f'<tr><td valign="top" width="1" style="width:1px;white-space:nowrap;padding:6px 8px 0 {EINZUG}px;color:{m};{LH}">■</td>'
                       f'<td style="padding:6px {EINZUG}px 0 0;{LH}">{_a(link, z, _e(g), pfeil=True)}</td></tr>'
                       for g, m, z in zip(gruende, marker, zl)]))
    # Punkt 440: Abschnitt „Hinweis“ (vorher „Datenlage“): Erläuterung Rot/Gelb (Grundsatz Punkt 439) ohne Marker, nur das Farbwort
    # eingefärbt – soll nicht wie ein Befund aussehen; danach die Hinweise zur Datenlage
    zeilen = [f'<b style="color:{AMPEL_FARBE["rot"]}">{_e(s.t("Rot:"))}</b> {_e(s.t("möglicher ungewollter Datenverlust, z. B. durch inkonsistentes Regelwerk"))}',
              f'<b style="color:{GELB_TEXT}">{_e(s.t("Gelb:"))}</b> {_e(s.t("Pflegebedarf, z. B. inkonsistentes Regelwerk; kein Datenverlust zu erwarten"))}'] + [_e(g) for g in daten]
    p.append(_tab([f'<tr><td style="padding:12px {EINZUG}px 2px;font-size:12px;font-weight:bold;color:{GRAU};{LH}">'
                   f'{_e(s.t("Hinweis"))}</td></tr>']
                  # Punkt 443: 8 px Abstand zwischen der Rot/Gelb-Erläuterung und der ersten Datenlage-Zeile (padding statt margin: Outlook)
                  + [f'<tr><td style="padding:{8 if i == 2 else 2}px {EINZUG}px 2px;color:{GRAU};font-size:12px;line-height:17px;mso-line-height-rule:exactly">'
                     f"{z}</td></tr>" for i, z in enumerate(zeilen)]))
    # Punkt 434: „Im Browser öffnen ›“ auch im Kopf der Statuskarte (Ziel: Start der App, Reiter Entitäten)
    return _karte(None, "".join(p) or "&nbsp;", s, link, "entitaeten", titel_html=titel_html)


def _ampel_teil(b, s):
    """Ampel mit Gründen; die Hinweise zur Datenlage (b["datenlage"], Ende von ampel_gruende) grau darunter.
    Seit Punkt 421 nicht mehr in der Mail (dort _ampel_karte); bleibt für Aufrufer außerhalb."""
    farbe = AMPEL_FARBE.get(b.get("ampel"), "#757575")
    ag = [g for g in b.get("ampel_gruende") or [] if isinstance(g, str)]
    dl = b.get("datenlage") if isinstance(b.get("datenlage"), list) else []
    n = max(len(ag) - len(dl), 0) if ag[len(ag) - len(dl):] == dl else len(ag)
    gruende, daten = ag[:n], ag[n:]
    # Punkt 415: „Ampelstatus:“ in normaler Schrift, eingefärbt ist nur das Statuswort
    p = ['<table cellpadding="0" cellspacing="0" border="0" style="border-collapse:collapse;margin:4px 0 0"><tr>'
         f'<td style="padding:4px 8px 4px 0;font-weight:bold;{LH}">{_e(s.t("Ampelstatus:"))}</td>'
         f'<td bgcolor="{farbe}" style="background:{farbe};color:#ffffff;padding:4px 14px;font-weight:bold;{LH}">'
         f'{_e(_ampel(b, s))}</td></tr></table>']
    if gruende:
        p.append(_tab([f'<tr><td valign="top" style="padding:6px 6px 0 0;color:{farbe};{LH}">■</td>'
                       f'<td style="padding:6px 0 0;{LH}">{_e(g)}</td></tr>' for g in gruende]))
    if daten:
        p.append(f'<div style="padding:10px 0 2px;font-size:12px;font-weight:bold;color:{GRAU}">{_e(s.t("Datenlage"))}</div>')
        p.append(_tab([f'<tr><td style="padding:2px 0;color:{GRAU};font-size:12px;line-height:17px;mso-line-height-rule:exactly">'
                       f"{_e(g)}</td></tr>" for g in daten]))
    return "".join(p)


def _wert_heute(b, gruppe, k, einheit, s):
    w = _g(b, gruppe, k)
    if k == "eigene_regel":
        p = _g(b, "abdeckung", "eigene_regel_pct")
        return f"{s.z(w)} ({s.z(p, 1)} %)" if bt.zahl_ok(p) else s.z(w)
    n = 2 if einheit == "GB" else 1 if einheit == "MB" else None
    return f"{s.z(w, n)} {einheit}".strip() if bt.zahl_ok(w) else "–"


def _umbruch(k):
    """Punkt 437 (Andreas 04.12.2026): „Prognose nach … ↗“ bleibt einzeilig (vorher Pfeil allein in Zeile 2). Passt in 680 px nur
    mit dem kurzen Zeilentext aus _tage(kurz=True); die Tage stehen im Hinweis unter der Tabelle."""
    return ";white-space:nowrap" if k == "prognose_gb" else ""


def _kennzahlen(b, s, link=None):
    """Eine Tabelle für Abdeckung, Drift und Wirkung: mit Vergleichsstand Vorher/Heute/Veränderung, sonst nur der Wert.
    Zeilen ohne Vergleichswert (z. B. erwarteter Zuwachs) stehen mit „–“ in den Vergleichsspalten."""
    t = s.t
    v = b.get("vergleich") or {}
    mit = v.get("basis_zeit") is not None
    vz = {r.get("schluessel"): r for r in v.get("zeilen") or [] if isinstance(r, dict)} if mit else {}
    sp = 4 if mit else 2
    zeilen = []
    if mit:
        zeilen.append("<tr>" + _th(_e(t("Kennzahl"))) + _th(_e(s.zeit(v["basis_zeit"], "kurz")), True)
                      + _th(_e(s.zeit(_g(b, "stand", "erstellt"), "kurz")), True) + _th(_e(t("Veränderung")), True) + "</tr>")
    zuwachs_text = (t("Zuwachs je Woche gemessen"), t("Zuwachs je Woche erwartet"))
    plan = {"abdeckung": [("v", "entitaeten", ""), ("neu_weg",), ("v", "eigene_regel", ""), ("v", "nur_standard", ""),
                          ("v", "regeln_aktiv", ""), ("h", _neu_seit(b, s), s.z(_g(b, "abdeckung", "neu_seit_stichtag")), False),
                          ("h", t("davon ohne Regel"), s.z(_g(b, "abdeckung", "neu_ohne_regel")), True, "neu_ohne_regel")],
            "drift": [("v", "tote_muster", ""), ("v", "regeln_ohne_treffer", ""),
                      ("h", t("Verdacht auf Umbenennung"), s.z(_g(b, "drift", "umbenennung_verdacht_anzahl")), False, "umbenennung"),
                      ("v", "verwaist", ""), ("v", "lts_ohne_entitaet", ""),
                      ("h", _schreibraten_text(b, s), s.z(_g(b, "drift", "schreibrate_sprung_anzahl")), False,
                       "schreibrate_sprung" if _g(b, "drift", "schreibrate_sprung_anzahl") else None)],     # Punkt 462
            "wirkung": [("v", "db_gb", "GB"), ("v", "prognose_gb", "GB"), ("v", "zuwachs_mb_woche", "MB"),
                        ("h", zuwachs_text[1], f"{s.z(_g(b, 'wirkung', 'zuwachs_prognose_mb_woche'), 1)} MB", False),
                        ("h", t("Gelöschte Zeilen"), s.z(_g(b, "wirkung", "geloescht_zeilen")), False)]}
    texte = {"entitaeten": t("Aktive Entitäten"), "eigene_regel": t("Mit eigener Regel"), "nur_standard": t("Nur Standard"),
             "tote_muster": t("Tote Regelmuster"), "regeln_ohne_treffer": t("Regeln ohne Treffer"),
             "verwaist": t("Entitäten nicht in HA"), "lts_ohne_entitaet": t("Langzeitstatistik ohne Entität"),
             "db_gb": t("Datenbank"), "zuwachs_mb_woche": zuwachs_text[0]}
    for gruppe, titel in GRUPPEN:
        zeilen.append(_gruppe(t(titel), sp))
        i = 0
        for eintrag in plan[gruppe]:
            unter = False
            if eintrag[0] == "neu_weg":
                if not (mit and v.get("neu") is not None):
                    continue
                text_, alt, neu, d, unter = (t("neu / weggefallen"), "", "", f"{_e(s.z(v['neu']))} / {_e(s.z(v['weggefallen']))}",
                                             True)
                zellen = [_td("└ " + _e(text_), unter=True), _td(""), _td(""), _td(d, True, unter=True)]
            elif eintrag[0] == "v":
                k, einheit = eintrag[1:]
                r = vz.get(k)
                if k == "prognose_gb":
                    text_ = _zeilen_text(r, s) if r else t("Prognose {x}", _tage(_g(b, "wirkung", "prognose_tage"), True, s, kurz=True))
                else:
                    text_ = (r or {}).get("text") or texte.get(k, k)
                if mit:
                    if r is None or (r["alt"] is None and r["neu"] is None):
                        continue
                    d = _e(_delta(r, v, s))
                    farbe = WERTUNG_FARBE.get(r.get("wertung"))
                    if farbe:
                        mass = r.get("delta") or 0       # Pfeil = Richtung der angezeigten Zahl, Farbe = Bewertung
                        # Punkt 436 (Andreas 04.12.2026): „Mit eigener Regel“ – Pfeil nach dem Anteil (Prozentpunkte) wie die Farbe,
                        # sonst „▲ +18 (−1,0 Pp)“ in Rot, wenn die Zahl steigt und der Anteil fällt
                        if k == "eigene_regel" and bt.zahl_ok(r.get("delta_pp")) and r.get("delta_pp"):
                            mass = r["delta_pp"]
                        d = f'<span style="color:{farbe};font-weight:bold">{"▲ " if mass > 0 else "▼ "}{d}</span>'
                    zellen = [_td(_a(link, None if k in OHNE_EINZELLINK else k, _e(text_), pfeil=True), extra=_umbruch(k)), _td(_e(_wert(r, "alt", s)), True), _td(_e(_wert(r, "neu", s)), True),
                              _td(d, True)]
                else:
                    if k == "regeln_aktiv":
                        continue
                    zellen = [_td(_a(link, None if k in OHNE_EINZELLINK else k, _e(text_), pfeil=True), extra=_umbruch(k)), _td(_e(_wert_heute(b, gruppe, k, einheit, s)), True)]
            else:
                text_, wert, unter = eintrag[1:4]
                ziel = eintrag[4] if len(eintrag) > 4 else None
                extra = None
                if ziel == "neu_ohne_regel" and not _seit(b):     # Punkt 406: ohne Vergleichsstand kein Link
                    ziel = None
                zellen = [_td(("└ " if unter else "") + _a(link, ziel, _e(text_), extra=extra, pfeil=True), unter=unter)]
                zellen += ([_td("", True, unter=unter)] if mit else []) + [_td(_e(wert), True, unter=unter)]
                zellen += [_td("", True, unter=unter)] if mit else []
            zeilen.append(_tr(zellen, i))
            i += 1
    teile = []
    if mit:
        teile.append(_klein(
            _e(t("Vergleich mit dem Tagesstand vom {x}, den die App nach der Analyse automatisch gesichert hat.",
                 s.zeit(v["basis_zeit"], "datum"))) + " "
            + s.h("{x} = besser, {x} = schlechter, schwarz = neutral.", f'<span style="color:#2e7d32">{_e(t("Grün"))}</span>',
                  f'<span style="color:#c62828">{_e(t("rot"))}</span>')
            + (f"<br>{_e(v['hinweis'])}" if v.get("hinweis") else ""), f"8px {EINZUG}px 2px"))
    teile.append(_tab(zeilen))
    teile.append(_klein(_e(t(PROGNOSE_TEXT)) + " " + _prognose_hinweis(b, s, True) + "<br>" + _e(t(ZUWACHS_TEXT)),
                        f"10px {EINZUG}px 4px"))
    return _karte(t("Veränderung zum Vergleichsstand") if mit else t("Kennzahlen"), "".join(teile), s, link, "entitaeten")


def _fazit_karte(b, s, link=None):
    v = b.get("vergleich") or {}
    if v.get("basis_zeit") is None or not v.get("fazit"):
        return ""
    z = [f'<tr><td valign="top" width="1" style="width:1px;white-space:nowrap;padding:6px 8px 0 {EINZUG}px;color:#1565c0;{LH}">■</td>'
         f'<td style="padding:6px {EINZUG}px 0 0;{LH}">{_e(x)}</td></tr>' for x in v["fazit"]]
    return _karte(s.t("Was hat sich seit {x} verändert?", s.zeit(v["basis_zeit"], "kurz")), _tab(z), s, link, "entitaeten")


def _laeufe_karte(b, s, link=None):
    """Punkt 423 (0.7.1b33, Andreas): eine Zeile je Kennzahl wie in „Kennzahlen“; eingefärbt ist nur der Wert und nur bei > 0
    (Gesamt immer schwarz, ok grün, Fehler rot, Abgebrochen und Nächte ohne Lauf gelb)."""
    zeilen = []
    for i, (k, name, farbe) in enumerate((("gesamt", s.t("Gesamt"), None), ("ok", s.t("ok"), LAUF_FARBE["ok"]),
                                          ("fehler", s.t("Fehler"), LAUF_FARBE["fehler"]),
                                          ("abgebrochen", s.t("Abgebrochen"), LAUF_FARBE["gelb"]),
                                          ("naechte_ohne_lauf", s.t("Nächte ohne Lauf"), LAUF_FARBE["gelb"]))):
        w = _g(b, "laeufe", k)
        stil = f";color:{farbe};font-weight:bold" if farbe and bt.zahl_ok(w) and w > 0 else ""
        zeilen.append(_tr([_td(_e(name)), _td(_e(s.z(w)), rechts=True, extra=stil)], i))
    return _karte(s.t("Läufe"), _tab(zeilen), s, link, "laeufe")


def _regelcheck_karte(b, s, link=None):
    t = s.t
    z = []
    for i, (stufe, f, name, erkl) in enumerate(REGELCHECK):
        n = _g(b, "regelcheck", stufe)
        null = not (bt.zahl_ok(n) and n > 0)
        farbe = "#9e9e9e" if null else f
        # Stufenname behält seine Farbe; ein kleiner blauer Pfeil dahinter zeigt den Link (Andreas, 02.12.2026).
        # Punkt 403: Link auf die Regeln mit genau diesem Befund; ohne Befund (0) kein Link
        ziel = None if null else "regelcheck_" + stufe
        z.append(_tr([_td(_a(link, ziel, f'<b style="color:{farbe}">{_e(t(name))}</b>', pfeil=True), extra=";white-space:nowrap"),
                      _td(_e(s.z(n)), True, extra=f";color:{'#9e9e9e' if null else '#222'}"),
                      _td(_e(t(erkl)), extra=f";color:{GRAU};font-size:13px")], i))
    return _karte(t("Regelcheck"), _klein(_e(t("Offene Hinweise des Regelwerk-Checks, siehe Reiter „Regeln“.")),
                                          f"8px {EINZUG}px 4px") + _tab(z), s, link, "regelcheck")


def _empfehlungen_karte(b, s, link=None):
    t = s.t
    emp = b.get("empfehlungen") or []
    teile = [_klein(_e(t("Aktuell offene Regel-Empfehlungen der App, siehe Reiter „Empfehlungen“.")), f"8px {EINZUG}px 4px")]
    if emp:
        teile.append(_tab(["<tr>" + _th(_e(t("Empfehlung"))) + _th(_e(t("Entitäten")), True) + _th(_e(t("Ersparnis")), True) + "</tr>"]
                          + [_tr([_td(_a(link, f"empfehlung_{e.get('art')}", _e(e.get("text")), pfeil=True)), _td(_e(_entitaeten(e.get("entitaeten"), s)), True),
                                  _td(_e(t("ca. {n} MB", s.z(e.get("ersparnis_mb"), 1))), True)], i) for i, e in enumerate(emp)]))
    else:
        teile.append(f'<div style="padding:4px {EINZUG}px;{LH}">{_e(t("keine"))}</div>')
    return _karte(t("Empfehlungen"), "".join(teile), s, link, "empfehlungen")


def html_mail(b, s=None, link=None):
    s = s or _S(_sprache_von(b))
    t = s.t
    # Punkt 421: Titel und Kopfzeile ohne Rahmen über den Karten, der Status als eigene Karte wie die Blöcke darunter
    kopf = ('<table width="100%" cellpadding="0" cellspacing="0" border="0" style="border-collapse:collapse">'
            f'<tr><td style="padding:0 2px;font-size:20px;font-weight:bold;color:#263238;line-height:26px;mso-line-height-rule:exactly">'
            f'{_e(t("RS DB Hygiene Manager – Statusbericht"))}</td></tr>'
            f'<tr><td style="padding:2px 2px 0;color:{GRAU};font-size:12px">{_e(_kopfzeile(b, s))}</td></tr></table>')
    # 0.7.3b3 (Andreas 05.12.2026): Regelcheck und Empfehlungen direkt unter dem Ampelstatus
    karten = [kopf, _ampel_karte(b, s, link), _regelcheck_karte(b, s, link), _empfehlungen_karte(b, s, link), _fazit_karte(b, s, link),
              _kennzahlen(b, s, link), _laeufe_karte(b, s, link)]
    innen = "".join((_abstand() if i else "") + f'<tr><td style="padding:0">{k}</td></tr>' for i, k in enumerate(k for k in karten if k))
    fuss = (f'<tr><td style="padding:14px {EINZUG}px 0;color:{GRAU};font-size:12px">'
            f'{_e(t("Erstellt von der App RS DB Hygiene Manager {x}", _g(b, "stand", "app_version") or ""))}'
            + (" · " + _a(link, "entitaeten", _e(t("Im Browser öffnen"))) if _link_ok(link) else "") + "</td></tr>")
    roh = (f'<table width="100%" cellpadding="0" cellspacing="0" border="0" bgcolor="{SEITE}" style="background:{SEITE}">'
            f'<tr><td align="center" style="padding:20px 8px">'
            f'<table width="{BREITE}" cellpadding="0" cellspacing="0" border="0" style="width:{BREITE}px;{SCHRIFT};text-align:left">'
            f"{innen}{fuss}</table></td></tr></table>")
    # Outlook (Word) erbt die Schrift nicht zuverlässig von der umgebenden Tabelle: an jede Zelle und jeden Abschnitt schreiben
    return _SCHRIFT_ZELLE.sub(lambda m: f'{m.group(1)} style="{SCHRIFTART};', roh)


def mail(b, sprache=None, link=None):
    """{"betreff", "text", "html"} zum Bericht b. Wirft nie. sprache (Punkt 400) hat Vorrang vor b["stand"]["sprache"].
    link (Punkt 402): Adresse des App-Panels in HA (main.gui_link); damit führen Kennzahlen und Kartentitel in den passenden
    Reiter der App. Ohne link (oder kein http/https) enthält die Mail keine Links."""
    b = b if isinstance(b, dict) else {}
    s = _S(sprache or _sprache_von(b))
    if _link_ok(link):                     # Punkt 463: Datum des Berichts in jedem Link
        link = _Link(link)
        try:
            link.stand = datetime.date.fromtimestamp(_g(b, "stand", "erstellt")).isoformat()
        except (TypeError, OverflowError, OSError, ValueError):
            link.stand = None
    try:
        txt = text(b, s) + (("\n\n" + s.t("Im Browser öffnen: {x}", link)) if _link_ok(link) else "")
        return {"betreff": betreff(b, s=s), "text": txt, "html": html_mail(b, s, link)}
    except Exception as f:  # noqa: BLE001 – eine kaputte Darstellung darf den Bericht nicht verhindern
        hinweis = s.t("Die Mail zum Statusbericht konnte nicht zusammengesetzt werden ({x}). Bitte das Log der App prüfen.",
                      type(f).__name__)
        return {"betreff": s.t("RS DB Hygiene Manager – Statusbericht (Darstellungsfehler)"), "text": hinweis, "html": f"<p>{_e(hinweis)}</p>"}
