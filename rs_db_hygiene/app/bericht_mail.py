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
"""
import html

import berichttext as bt

t_ = bt.t_
AMPEL_TEXT = {"gruen": t_("grün"), "gelb": t_("gelb"), "rot": t_("rot")}
AMPEL_FARBE = {"gruen": "#2e7d32", "gelb": "#f9a825", "rot": "#c62828"}
WERTUNG_FARBE = {"besser": "#2e7d32", "schlechter": "#c62828"}
GRUPPEN = (("abdeckung", t_("Abdeckung")), ("drift", t_("Drift")), ("wirkung", t_("Wirkung")))
# (Stufe im Bericht, Farbe, Anzeigename, Erklärung)
REGELCHECK = (("rot", "#c62828", t_("rot"),
               t_("Fehler oder Konflikt: Eine Regel wirkt ganz oder teilweise nicht, weil andere Regeln Vorrang haben.")),
              ("gelb", "#f9a825", t_("gelb"),
               t_("Verdichtung möglich: doppelte Muster, zusammenlegbare Regeln, lange Listen statt Platzhalter.")),
              ("grau", "#757575", t_("grau"), t_("Hinweis: Eine Regel ist überflüssig oder wird meist von anderen Regeln überstimmt.")),
              ("tot", "#ad1457", t_("tot"), t_("Regeln mit Mustern, zu denen es keine Entität mehr gibt (gelöscht oder umbenannt).")))
PROGNOSE_TEXT = t_("Die Prognose hängt stark vom Zeitraum ab: Sie zeigt, wie groß die Datenbank wird, wenn die aktiven Regeln so "
                   "lange wirken. Jede Entität zählt mit ihrer Vorhaltezeit, höchstens mit diesem Zeitraum; Daten mit langer oder "
                   "unbegrenzter Vorhaltezeit wachsen über den ganzen Zeitraum.")
ZUWACHS_TEXT = t_("Zuwachs gemessen: neue Zeilen laut Zuwachs-Statistik. Erwartet: aus der Schreibrate der aktiven Entitäten "
                  "geschätzt, liegt meist etwas höher.")

# Layout (Punkt 400): dezente Farben, überall gleich
SCHRIFT = "font-family:'Segoe UI',Arial,Helvetica,sans-serif;font-size:14px;color:#222"
KOPF_GRUND, KOPF_LINIE = "#eef2f6", "#90a4ae"
ZEBRA = "#f6f8fa"
LINIE = "#e3e7eb"
GRAU = "#5f6b76"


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


def _tage(t, nach=False, s=None):
    """1825 → „1825 Tage (≈ 5 Jahre)“ bzw. mit nach=True „nach 1825 Tagen (≈ 5 Jahren)“."""
    s = s or _S("de")
    if not bt.zahl_ok(t) or t <= 0:
        return s.t("im Prognosezeitraum") if nach else "–"
    j = round(t / 365, 1)
    js = s.z(int(j) if j == int(j) else j)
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
        t += " " + s.t("({n} Pp)", s.vz(z["delta_pp"], 1))
    elif bt.zahl_ok(z.get("delta_pct")):
        t += f" ({s.vz(z['delta_pct'], 1)} %)"
    return t


def _zeilen_text(z, s):
    if z["schluessel"] == "prognose_gb" and z.get("prognose_tage"):
        return s.t("Prognose {x}", _tage(z.get("prognose_tage"), True, s))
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
    return s.t("RS DB Hygiene – Statusbericht {x}: Ampel {x}", s.zeit(erstellt if bt.zahl_ok(erstellt) else jetzt, "datum"),
               _ampel(b, s))


def _neu_seit(b, s):
    k = _vergleich_kopf(b, s)
    return s.t("Neu seit {x}", k) if k else s.t("Neu seit Vergleichsstand")


def _entitaeten(n, s):
    return s.t("{n} Entität", s.z(n)) if n == 1 else s.t("{n} Entitäten", s.z(n))


def _schreibraten_text(b, s):
    zt = s.z(_g(b, "stand", "zeitraum_tage"))
    return s.t("Schreibratensprünge ({n} Tage gegen die {n} Tage davor)", zt, zt)


def _kopfzeile(b, s):
    k = _vergleich_kopf(b, s)
    return (s.t("Zeitraum {n} Tage · Analyse {x}", s.z(_g(b, "stand", "zeitraum_tage")), s.zeit(_g(b, "stand", "analyse_zeit")))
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
    a(t("RS DB Hygiene – Statusbericht"))
    a(_kopfzeile(b, s))
    a(t("Ampel: {x}", _ampel(b, s)))
    for g in b.get("ampel_gruende") or []:
        a(f"- {g}")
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
    a("- " + t("Verwaiste Entitäten: {n}", s.z(_g(b, "drift", "verwaist"))))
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
    a(t("Regelcheck (offene Hinweise des Regelwerk-Checks, siehe Reiter „Regeln“)"))
    for stufe, _f, name, erkl in REGELCHECK:
        a(f"- {t(name)} {s.z(_g(b, 'regelcheck', stufe))}: {t(erkl)}")
    a(t("Empfehlungen (aktuell offene Regel-Empfehlungen der App, siehe Reiter „Empfehlungen“)"))
    emp = b.get("empfehlungen") or []
    for e in emp:
        a("- " + t("{x}: {x}, Ersparnis ca. {n} MB", e.get("text"), _entitaeten(e.get("entitaeten"), s), s.z(e.get("ersparnis_mb"), 1)))
    if not emp:
        a("- " + t("keine"))
    return "\n".join(z)


# ---------------------------------------------------------------- HTML (Punkt 400: neues Layout)
def _td(inhalt, rechts=False, extra=""):
    stil = f"padding:5px 10px;border-bottom:1px solid {LINIE}" + (";white-space:nowrap" if rechts else "") + extra
    ausr = ' align="right"' if rechts else ""
    return f'<td{ausr} style="{stil}">{inhalt}</td>'


def _tr(zellen, i):
    """Tabellenzeile im Zebramuster: jede zweite Zeile hellgrau (bgcolor zusätzlich für Outlook)."""
    grund = f' bgcolor="{ZEBRA}" style="background:{ZEBRA}"' if i % 2 else ""
    return f"<tr{grund}>{''.join(zellen)}</tr>"


def _tab(zeilen_html, kopf=""):
    """Tabelle nur so breit wie ihr Inhalt, mit feinem Rahmen."""
    return (f'<table cellpadding="0" cellspacing="0" border="0" style="border-collapse:collapse;border:1px solid {LINIE};'
            f'margin:4px 0 8px">{kopf}{"".join(zeilen_html)}</table>')


def _tabelle(zeilen):
    """(Text, Wert)-Paare als zweispaltige Tabelle; Text und Wert werden escaped."""
    return _tab([_tr([_td(_e(t)), _td(_e(w), True)], i) for i, (t, w) in enumerate(zeilen)])


def _th(inhalt, rechts=False):
    return (f'<th align="{"right" if rechts else "left"}" style="padding:6px 10px;border-bottom:1px solid #b0bec5;'
            f'font-size:13px;white-space:nowrap">{inhalt}</th>')


def _block(titel):
    """Kopfzeile eines Themenblocks: volle Breite, dezenter Hintergrund, Linie links – trennt die Blöcke optisch."""
    return (f'<table cellpadding="0" cellspacing="0" border="0" width="100%" style="border-collapse:collapse;margin:22px 0 6px">'
            f'<tr><td bgcolor="{KOPF_GRUND}" style="background:{KOPF_GRUND};border-left:4px solid {KOPF_LINIE};padding:7px 12px;'
            f'font-size:15px;font-weight:bold;color:#263238">{_e(titel)}</td></tr></table>')


def _klein(inhalt, abstand="2px 0 6px"):
    return f'<p style="margin:{abstand};color:{GRAU};font-size:12px;line-height:1.45">{inhalt}</p>'


def _html_vergleich(b, s):
    t = s.t
    v = b.get("vergleich") or {}
    if v.get("basis_zeit") is None:
        return ""
    datum_kurz, datum = s.zeit(v["basis_zeit"], "kurz"), s.zeit(v["basis_zeit"], "datum")
    teile = []
    if v.get("fazit"):
        teile.append('<table cellpadding="0" cellspacing="0" border="0" style="border-collapse:collapse;margin:14px 0 4px"><tr>'
                     '<td bgcolor="#f1f6fc" style="background:#f1f6fc;border-left:4px solid #1565c0;padding:8px 14px">'
                     f"<b>{_e(t('Was hat sich seit {x} verändert?', datum_kurz))}</b>"
                     '<ul style="margin:6px 0 0;padding-left:20px">' + "".join(f"<li>{_e(x)}</li>" for x in v["fazit"])
                     + "</ul></td></tr></table>")
    teile.append(_block(t("Veränderung zum Vergleichsstand")))
    teile.append(_klein(
        _e(t("Vergleich mit dem Tagesstand vom {x}, den die App nach der Analyse automatisch gesichert hat.", datum)) + " "
        + s.h("{x} = besser, {x} = schlechter, schwarz = neutral.", f'<span style="color:#2e7d32">{_e(t("Grün"))}</span>',
              f'<span style="color:#c62828">{_e(t("rot"))}</span>')
        + (f"<br>{_e(v['hinweis'])}" if v.get("hinweis") else "")))
    kopf = ("<tr>" + _th(_e(t("Kennzahl"))) + _th(_e(datum_kurz), True) + _th(_e(s.zeit(_g(b, "stand", "erstellt"), "kurz")), True)
            + _th(_e(t("Veränderung")), True) + "</tr>")
    zeilen = v.get("zeilen") or []
    rumpf = []
    for gruppe, titel in GRUPPEN:
        eigene = [r for r in zeilen if r.get("gruppe") == gruppe and not (r["alt"] is None and r["neu"] is None)]
        if not eigene:
            continue
        rumpf.append(f'<tr><td colspan="4" style="color:{GRAU};font-size:11px;letter-spacing:.5px;padding:10px 10px 3px;'
                     f'border-bottom:1px solid {LINIE}">{_e(t(titel).upper())}</td></tr>')
        for i, r in enumerate(eigene):
            farbe = WERTUNG_FARBE.get(r.get("wertung"))
            d = _e(_delta(r, v, s))
            if farbe:
                mass = r.get("delta") or 0       # Pfeil = Richtung der angezeigten Zahl, Farbe = Bewertung
                d = f'<span style="color:{farbe};font-weight:bold">{"▲ " if mass > 0 else "▼ "}{d}</span>'
            rumpf.append(_tr([_td(_e(_zeilen_text(r, s))), _td(_e(_wert(r, "alt", s)), True), _td(_e(_wert(r, "neu", s)), True),
                              _td(d, True)], i))
            if r["schluessel"] == "entitaeten" and v.get("neu") is not None:
                rumpf.append(_tr([_td(_e(t("neu / weggefallen")), extra=f";padding-left:24px;color:{GRAU}"), _td(""), _td(""),
                                  _td(f"{_e(s.z(v['neu']))} / {_e(s.z(v['weggefallen']))}", True)], i))
    teile.append(_tab(rumpf, kopf))
    return "".join(teile)


def html_mail(b, s=None):
    s = s or _S(_sprache_von(b))
    t = s.t
    ampel = b.get("ampel")
    farbe = AMPEL_FARBE.get(ampel, "#757575")
    p = [f'<div style="{SCHRIFT};max-width:680px">',
         f'<h2 style="margin:0 0 6px;font-size:20px">{_e(t("RS DB Hygiene – Statusbericht"))}</h2>',
         _klein(_e(_kopfzeile(b, s)), "0 0 12px"),
         '<table cellpadding="0" cellspacing="0" border="0" style="border-collapse:collapse;margin:0 0 4px"><tr>'
         f'<td bgcolor="{farbe}" style="background:{farbe};color:#fff;padding:5px 14px;border-radius:12px;font-weight:bold">'
         f'{_e(t("Ampel: {x}", _ampel(b, s)))}</td></tr></table>',
         '<ul style="margin:8px 0 0;padding-left:20px">' + "".join(f'<li style="margin:2px 0">{_e(g)}</li>'
                                                                  for g in b.get("ampel_gruende") or []) + "</ul>",
         _html_vergleich(b, s),
         _block(t("Abdeckung")),
         _tabelle([(t("Aktive Entitäten"), s.z(_g(b, "abdeckung", "entitaeten"))),
                   (t("Mit eigener Regel"), f"{s.z(_g(b, 'abdeckung', 'eigene_regel'))} ({s.z(_g(b, 'abdeckung', 'eigene_regel_pct'), 1)} %)"),
                   (t("Nur Standard"), s.z(_g(b, "abdeckung", "nur_standard"))),
                   (_neu_seit(b, s), s.z(_g(b, "abdeckung", "neu_seit_stichtag"))),
                   (t("davon ohne Regel"), s.z(_g(b, "abdeckung", "neu_ohne_regel")))]),
         _block(t("Drift")),
         _tabelle([(t("Tote Regelmuster"), s.z(_g(b, "drift", "tote_muster"))),
                   (t("Regeln ohne Treffer"), s.z(_g(b, "drift", "regeln_ohne_treffer"))),
                   (t("Verdacht auf Umbenennung"), s.z(_g(b, "drift", "umbenennung_verdacht_anzahl"))),
                   (t("Verwaiste Entitäten"), s.z(_g(b, "drift", "verwaist"))),
                   (t("Langzeitstatistik ohne Entität"), s.z(_g(b, "drift", "lts_ohne_entitaet"))),
                   (_schreibraten_text(b, s), s.z(_g(b, "drift", "schreibrate_sprung_anzahl")))]),
         _block(t("Wirkung")),
         _tabelle([(t("Datenbank heute"), f"{s.z(_g(b, 'wirkung', 'db_gb'), 2)} GB"),
                   (t("Prognose: Datenbank {x}", _tage(_g(b, "wirkung", "prognose_tage"), True, s)),
                    f"{s.z(_g(b, 'wirkung', 'prognose_gb'), 2)} GB"),
                   (t("Zuwachs je Woche gemessen"), f"{s.z(_g(b, 'wirkung', 'zuwachs_mb_woche'), 1)} MB"),
                   (t("Zuwachs je Woche erwartet"), f"{s.z(_g(b, 'wirkung', 'zuwachs_prognose_mb_woche'), 1)} MB"),
                   (t("Gelöschte Zeilen"), s.z(_g(b, "wirkung", "geloescht_zeilen")))]),
         _klein(_e(t(PROGNOSE_TEXT)) + "<br>" + _prognose_hinweis(b, s, True) + "<br>"
                + _e(t(ZUWACHS_TEXT)), "6px 0 0"),
         _block(t("Läufe")),
         _tabelle([(t("Gesamt"), s.z(_g(b, "laeufe", "gesamt"))), (t("ok"), s.z(_g(b, "laeufe", "ok"))),
                   (t("Fehler"), s.z(_g(b, "laeufe", "fehler"))), (t("abgebrochen"), s.z(_g(b, "laeufe", "abgebrochen"))),
                   (t("Nächte ohne Lauf"), s.z(_g(b, "laeufe", "naechte_ohne_lauf")))]),
         _block(t("Regelcheck")),
         _klein(_e(t("Offene Hinweise des Regelwerk-Checks, siehe Reiter „Regeln“."))),
         _tab([_tr([_td(f'<b style="color:{f}">{_e(t(name))}</b>'), _td(_e(s.z(_g(b, "regelcheck", stufe))), True),
                    _td(_e(t(erkl)), extra=f";color:{GRAU};font-size:13px")], i)
               for i, (stufe, f, name, erkl) in enumerate(REGELCHECK)]),
         _block(t("Empfehlungen")),
         _klein(_e(t("Aktuell offene Regel-Empfehlungen der App, siehe Reiter „Empfehlungen“.")))]
    emp = b.get("empfehlungen") or []
    if emp:
        p.append(_tab([_tr([_td(_e(e.get("text"))), _td(_e(_entitaeten(e.get("entitaeten"), s)), True),
                            _td(_e(t("ca. {n} MB", s.z(e.get("ersparnis_mb"), 1))), True)], i) for i, e in enumerate(emp)],
                      "<tr>" + _th(_e(t("Empfehlung"))) + _th(_e(t("Entitäten")), True) + _th(_e(t("Ersparnis")), True) + "</tr>"))
    else:
        p.append(f'<p style="margin:4px 0">{_e(t("keine"))}</p>')
    p.append(_klein(_e(t("Erstellt von der App RS DB Hygiene {x}", _g(b, "stand", "app_version") or "")), "20px 0 0"))
    p.append("</div>")
    return "".join(p)


def mail(b, sprache=None):
    """{"betreff", "text", "html"} zum Bericht b. Wirft nie. sprache (Punkt 400) hat Vorrang vor b["stand"]["sprache"]."""
    b = b if isinstance(b, dict) else {}
    s = _S(sprache or _sprache_von(b))
    try:
        return {"betreff": betreff(b, s=s), "text": text(b, s), "html": html_mail(b, s)}
    except Exception as f:  # noqa: BLE001 – eine kaputte Darstellung darf den Bericht nicht verhindern
        hinweis = s.t("Die Mail zum Statusbericht konnte nicht zusammengesetzt werden ({x}). Bitte das Log der App prüfen.",
                      type(f).__name__)
        return {"betreff": s.t("RS DB Hygiene – Statusbericht (Darstellungsfehler)"), "text": hinweis, "html": f"<p>{_e(hinweis)}</p>"}
