"""Regelwerk-Check – Befunde und Vorschläge zum bestehenden Regelwerk (liest nur).

Gegenstück zu den Empfehlungen (optimierung.vorschlaege), die nur neue Regeln für Daten ohne eigene Kurzzeit vorschlagen:
Der Check prüft die aktiven Regeln selbst – wirkungslose und überflüssige Regeln, doppelte Muster, Vorrang zwischen Typen,
tote Muster, zusammenlegbare Regeln und lange Listen, die ein Platzhalter ersetzen kann.

Alles rechnet auf dem Probelauf (Analyse-Cache, nur aktive Regeln), ohne neue Abfrage der HA-Datenbank. Jede Variante eines
Vorschlags wird bewertet, indem die betroffenen Entitäten (und Event-Typen) mit dem heutigen und dem geänderten Regelwerk
aufgelöst werden: ändert sich nirgends ein wirksamer Wert, ist sie wirkungsneutral; sonst nennt sie die Unterschiede.

Stufen: rot = Datenverlust möglich (geltende Regel hält kürzer als die überstimmte),
gelb = Pflege (unwirksam ohne Datenverlust, Liste unvollständig), grau = Hinweis.
Hält nur eine bewusste Einzelentscheidung (entity-, Geräte-, Schutz- oder E:-Regel) kürzer oder ist die überstimmte
Regel dynamisch, ist das kein Rot. Regeln mit genau den Werten von HA:standard (grau). Zusammenlegen nur
noch innerhalb eines Geräts und als Hinweis (grau), Platzhalter-Vorschläge für Entity-Listen entfallen; stattdessen „in Geräteregel
umwandeln“ (grau) und „Liste unvollständig“ (gelb), wenn eine Entität desselben Geräts bzw. derselben Domain fehlt.
Regel hält kürzer als das, was ohne sie gälte, spart aber kaum Platz (Option regelcheck_kaum_volumen_mb) – grau.
Aktive Regel, die keine Entität bzw. keinen Event-Typ trifft (ohne Treffer) – grau.
Dashboard-Karte, Helfer oder Automation braucht mehr Verlauf, als die geltende Regel hält (kartenbedarf, abfragebedarf) – grau.
"""
import fnmatch
import hashlib
import math
from collections import Counter

import bytewerte
import kartenbedarf
import optimierung
import regeln as rg
import tote

PRAEFIX = "check:"           # Kennung im gemeinsamen Ignorier-Speicher der Empfehlungen
MIN_EVENT_LISTE = 10         # Event-Regeln ab so vielen genauen Namen → Vorschlag „*“
UEBERSTIMMT_FAKTOR = 3       # „meist überstimmt“: mindestens dreimal so oft überstimmt wie gewonnen …
UEBERSTIMMT_MIN = 20         # … und mindestens so viele Entitäten
ZUSAMMEN_TYPEN = ("schutz", "entity", "glob", "klasse", "herkunft", "event")
DOPPELT_TYPEN = ("schutz", "entity", "geraet", "glob", "klasse", "herkunft", "event")   # entity (Überschneidung = Pflege, gelb)
# Sieger, die eine bewusste Einzelentscheidung sind – hält einer davon kürzer, ist das kein ungewollter
# Datenverlust (rot), sondern Pflege (gelb). Ebenso, wenn die überstimmte Regel dynamisch ist (Treffer wechseln je Analyse).
BEWUSST_TYPEN = ("entity", "geraet", "schutz")
MIN_LISTE_GERAET = 2         # „Liste unvollständig“ ab so vielen gelisteten Entitäten eines Geräts …
ANTEIL_LISTE_GERAET = 0.5    # … die mindestens diesen Anteil seiner Entitäten abdecken
MIN_LISTE_DOMAIN = 10        # Listen ohne Gerät (z. B. alle Automationen) ab so vielen Einträgen …
ANTEIL_LISTE_DOMAIN = 0.8    # … und mindestens diesem Anteil der Domain (Entitäten ohne Gerät)
KAUM_VOLUMEN_MB = 20         # Vorgabe der Option regelcheck_kaum_volumen_mb (0 = Befund aus)
DYNAMISCH = ("vielschreiber", "unbenutzt")   # Typen, deren Treffermenge sich mit jeder Analyse ändert
STUFE_RANG = {"rot": 0, "gelb": 1, "grau": 2}
WERT_NAME = {"kurzzeit": "Kurzzeit", "attribute": "Attribute", "langzeit": "Langzeit"}
BEISPIELE = 30
BEDARF_STELLEN = 12          # so viele Fundstellen nennt ein Befund einzeln
# Bedarf an Verlauf: Kurztext, Kurztext unsicher, Titel, Titel unsicher, Abhilfe.
# Ganze Sätze statt Bausteine, weil jeder Text der Schlüssel seiner Übersetzung ist
BEDARF_TEXT = {
    "karte": ("Karte zeigt mehr", "Karte zeigt evtl. mehr",
              "Regel {regel}: Dashboard-Karte zeigt mehr Verlauf, als die Regel hält",
              "Regel {regel}: Dashboard-Karte zeigt möglicherweise mehr Verlauf, als die Regel hält",
              "Abhilfe: die Regel verlängern, für die Entität eine eigene Regel anlegen oder den Zeitraum der Karte verkürzen. "
              "Schon gelöschte Werte kommen dadurch nicht zurück."),
    "helfer": ("Helfer braucht mehr", "Helfer braucht evtl. mehr",
               "Regel {regel}: Helfer braucht mehr Verlauf, als die Regel hält",
               "Regel {regel}: Helfer braucht möglicherweise mehr Verlauf, als die Regel hält",
               "Abhilfe: die Regel verlängern, für die Entität eine eigene Regel anlegen oder das Zeitfenster des Helfers verkürzen. "
               "Schon gelöschte Werte kommen dadurch nicht zurück."),
    "abfrage": ("Automation liest mehr", "Automation liest evtl. mehr",
                "Regel {regel}: Automation oder Skript liest mehr Verlauf, als die Regel hält",
                "Regel {regel}: Automation oder Skript liest möglicherweise mehr Verlauf, als die Regel hält",
                "Abhilfe: die Regel verlängern, für die Entität eine eigene Regel anlegen oder den Zeitraum der Abfrage verkürzen. "
                "Schon gelöschte Werte kommen dadurch nicht zurück."),
}
# (Art, Wert, sicher) → Zeile einer Fundstelle; Helfer lesen nur die Kurzzeit
BEDARF_ZEILE = {
    ("karte", "kurzzeit", True): "{entity}: Karte „{name}“ im Dashboard „{ort}“ zeigt {bedarf}, die Kurzzeit hält {tage}",
    ("karte", "langzeit", True): "{entity}: Karte „{name}“ im Dashboard „{ort}“ zeigt {bedarf}, die Langzeit hält {tage}",
    ("karte", "kurzzeit", False): "{entity}: Karte „{name}“ im Dashboard „{ort}“ zeigt möglicherweise {bedarf}, die Kurzzeit hält {tage}",
    ("karte", "langzeit", False): "{entity}: Karte „{name}“ im Dashboard „{ort}“ zeigt möglicherweise {bedarf}, die Langzeit hält {tage}",
    ("helfer", "kurzzeit", True): "{entity}: Helfer „{name}“ rechnet über {bedarf}, die Kurzzeit hält {tage}",
    ("abfrage", "kurzzeit", True): "„{name}“ in {ort} liest {bedarf}, die Kurzzeit hält {tage}: {entity}",
    ("abfrage", "langzeit", True): "„{name}“ in {ort} liest {bedarf}, die Langzeit hält {tage}: {entity}",
    ("abfrage", "kurzzeit", False): "„{name}“ in {ort} liest möglicherweise {bedarf}, die Kurzzeit hält {tage}: {entity}",
    ("abfrage", "langzeit", False): "„{name}“ in {ort} liest möglicherweise {bedarf}, die Langzeit hält {tage}: {entity}",
}
_CACHE = {"schl": None, "daten": None}


def _platzhalter(m):
    return any(c in m for c in "*?[")


def _ausnahme(r):
    """Ausnahme-Regel aus der Auflösung eines Vorrang-Befunds – nie zusammenlegen oder in Platzhalter umbauen (verlöre den Vorrang)."""
    return r["typ"] == "entity" and r["name"].startswith("Ausnahme: ")


def _aktiv(bestand):
    return [r for r in bestand["regeln"] if r["aktiv"]]


def _kennzahl(regeln):
    """Regeln (ohne HA-Standard) und Muster – für „vorher → nachher“."""
    l = [r for r in regeln if r["typ"] != "ha_standard"]
    return {"regeln": len(l), "muster": sum(len(r["muster"]) for r in l)}


def _anwenden(bestand, aenderung):
    """Regelliste nach einer Änderung {entfernen: [ids], setzen: [Regeln], vor: [id, Ziel-ID]} – ersetzte Regeln behalten
    ihren Platz, „vor“ stellt eine Regel direkt vor eine andere."""
    weg, setzen = set(aenderung.get("entfernen") or []), {r["id"]: r for r in aenderung.get("setzen") or []}
    out = []
    for r in bestand["regeln"]:
        if r["id"] in weg:
            continue
        out.append(setzen.pop(r["id"], r))
    out.extend(setzen.values())
    if aenderung.get("vor"):
        rid, ziel = aenderung["vor"]
        regel = next(r for r in out if r["id"] == rid)
        out.remove(regel)
        out.insert(next(i for i, r in enumerate(out) if r["id"] == ziel), regel)
    return {**bestand, "regeln": out}


def _vorfilter(r, ents):
    """Entitäten, die eine Regel treffen kann (optimierung.vorfilter; Vielschreiber mit Hysterese bis 80 %; unbenutzt
    mit den Treffern des Kerns – leeres Muster = alle, sonst glob als Einschränkung)."""
    if r["typ"] == "vielschreiber":
        s = int(r["muster"][0]) * rg.HYSTERESE
        return [e for e in ents if (e["rows_24h"] or 0) >= s]
    if r["typ"] in ("event", "ha_standard"):
        return []
    return optimierung.vorfilter(r, ents)


def _text(x):
    k, l = rg.anzeige(x["kurzzeit"]["wert"]), rg.anzeige(x["langzeit"]["wert"])
    # Attribute nur nennen, wenn sie nicht einfach der Kurzzeit folgen
    a = x["attribute"]["wert"]
    attr = "" if a == "wie_kurzzeit" else f" / Attribute {rg.anzeige(a)}"
    return f"{k}{attr} / {l}" + (" 🔒" if x.get("schutz") else "")


def _stempel(x, pkd):
    # Attribute zählen mit ihren wirksamen Tagen (höchstens die Kurzzeit) – „30 Tage“ bei Kurzzeit 7 Tage ist dasselbe wie „wie Kurzzeit“
    tage, _h = rg.wirksame_tage(x, pkd)
    return (x["kurzzeit"]["wert"], tage["attribute"], x["langzeit"]["wert"], bool(x.get("schutz")))


def diff(alt, neu, regeln, ctx):
    """Unterschiede der wirksamen Werte zwischen zwei Regelwerken – nur dort, wo eine der geänderten Regeln greifen kann."""
    ents, ids = [], set()
    for r in regeln:
        for e in _vorfilter(r, ctx["ents"]):
            if e["entity_id"] not in ids:
                ids.add(e["entity_id"])
                ents.append(e)
    a, n = rg.Aufloeser(alt), rg.Aufloeser(neu)
    geaendert = []
    for e in ents:
        x, y = a.loese_e(e), n.loese_e(e)
        if _stempel(x, ctx["pkd"]) != _stempel(y, ctx["pkd"]):
            geaendert.append({"entity_id": e["entity_id"], "rows_24h": e["rows_24h"] or 0, "vorher": _text(x), "nachher": _text(y),
                              "regel_vorher": x["kurzzeit"]["regel"] or x["langzeit"]["regel"],
                              "regel_nachher": y["kurzzeit"]["regel"] or y["langzeit"]["regel"]})
    ev = []
    if any(r["typ"] in ("event", "ha_standard") for r in regeln):
        pkd = ctx["pkd"]
        for t in ctx["events"]:
            x, y = rg.event_regel(alt, t["event_type"], pkd), rg.event_regel(neu, t["event_type"], pkd)
            if x["wert"] != y["wert"]:
                ev.append({"event_type": t["event_type"], "pro_tag": t.get("pro_tag") or 0,
                           "vorher": rg.anzeige(x["wert"]), "nachher": rg.anzeige(y["wert"])})
    geaendert.sort(key=lambda g: -g["rows_24h"])
    ev.sort(key=lambda g: -g["pro_tag"])
    return {"anzahl": len(geaendert), "zeilen_tag": sum(g["rows_24h"] for g in geaendert), "beispiele": geaendert[:BEISPIELE],
            "events": len(ev), "ev_beispiele": ev[:BEISPIELE]}


def knopftext(aenderung, bestand):
    """Beschriftung des Knopfs im Dialog – sagt, was die Variante mit den Regeln macht (statt nur „Übernehmen“)."""
    alt = {r["id"]: r for r in bestand["regeln"]}
    if aenderung.get("vor"):
        return f"{aenderung['vor'][0]} vor {aenderung['vor'][1]} stellen"
    weg, setzen = aenderung.get("entfernen") or [], aenderung.get("setzen") or []
    if weg and not setzen:
        return f"Regel {weg[0]} löschen" if len(weg) == 1 else f"Regeln {', '.join(weg)} löschen"
    if weg and setzen:
        return f"Zu {setzen[0]['id']} zusammenlegen"
    r = setzen[0]
    a = alt.get(r["id"])
    if not a:
        return f"Regel {r['id']} anlegen"
    if r["typ"] == "geraet" and a["typ"] != "geraet":
        return f"{r['id']} in Geräteregel umwandeln"
    if r["typ"] != a["typ"] or any(_platzhalter(m) for m in r["muster"]) and not any(_platzhalter(m) for m in a["muster"]):
        return f"Platzhalter in {r['id']} setzen"
    if set(r["muster"]) < set(a["muster"]):
        return f"Muster aus {r['id']} entfernen"
    if set(r["muster"]) > set(a["muster"]):
        return f"In {r['id']} aufnehmen"
    if any(r[x] != a[x] for x in rg.WERTE):
        return f"Werte von {r['id']} ändern"
    return "Übernehmen"


def folgen(aenderung, bestand):
    """Was die Variante am Regelwerk ändert – je Regel ausdrücklich: gelöscht, neu oder geändert (mit dem Was)."""
    alt = {r["id"]: r for r in bestand["regeln"]}
    out = [{"art": "geloescht", "id": i, "name": alt[i]["name"], "text": "wird gelöscht"}
           for i in aenderung.get("entfernen") or [] if i in alt]
    if aenderung.get("vor"):
        rid, ziel = aenderung["vor"]
        out.append({"art": "geaendert", "id": rid, "name": alt[rid]["name"], "text": f"rückt in der Reihenfolge vor {ziel}"})
    for r in aenderung.get("setzen") or []:
        a = alt.get(r["id"])
        if not a:
            out.append({"art": "neu", "id": r["id"], "name": r["name"],
                        "text": f"wird neu angelegt (Typ {r['typ']}, {len(r['muster'])} Muster, {_wertetext(r)})"})
            continue
        t = []
        dazu, weg = [m for m in r["muster"] if m not in a["muster"]], [m for m in a["muster"] if m not in r["muster"]]
        if r["typ"] != a["typ"]:
            t.append(f"Typ {a['typ']} → {r['typ']}")
        if dazu:
            t.append(f"+{len(dazu)} Muster")
        if weg:
            t.append(f"−{len(weg)} Muster" + (f" ({', '.join(weg)})" if len(weg) <= 3 else ""))
        for x in ("kurzzeit", "attribute", "langzeit"):   # Attribute
            if r[x] != a[x]:
                t.append(f"{WERT_NAME[x]} {rg.anzeige(a[x]) if a[x] else '–'} → {rg.anzeige(r[x]) if r[x] else '–'}")
        if r["name"] != a["name"]:
            t.append(f"Name „{r['name']}“")
        out.append({"art": "geaendert", "id": r["id"], "name": a["name"], "text": "wird geändert: " + (", ".join(t) or "–")})
    return out


def variante(titel, aenderung, ctx, erklaerung=""):
    """Eine Variante samt Bewertung: wirkungsneutral oder mit den Unterschieden."""
    bestand = ctx["bestand"]
    # Gespeicherte Regeln bekommen das Suffix der Vorhaltedauer „– 30T/2J“ (auch bei geänderten Werten)
    if aenderung.get("setzen"):
        aenderung = {**aenderung, "setzen": [r if r["typ"] == "ha_standard" else {**r, "name": rg.name_mit_suffix(r["name"], r)}
                                             for r in aenderung["setzen"]]}
    neu = _anwenden(bestand, aenderung)
    alt_r = {r["id"]: r for r in bestand["regeln"]}
    betroffen = [alt_r[i] for i in [*(aenderung.get("entfernen") or []), *(aenderung.get("vor") or [])[:1]] if i in alt_r]
    for r in aenderung.get("setzen") or []:
        betroffen.append(r)
        if r["id"] in alt_r:
            betroffen.append(alt_r[r["id"]])
    d = diff(bestand, neu, betroffen, ctx)
    return {"titel": titel, "erklaerung": erklaerung, "aenderung": aenderung, "diff": d, "knopf": knopftext(aenderung, bestand), "folgen": folgen(aenderung, bestand),
            "neutral": not d["anzahl"] and not d["events"],
            "vorher": _kennzahl(bestand["regeln"]), "nachher": _kennzahl(neu["regeln"])}


def _befund(ctx, art, stufe, regeln, kurz, titel, gruende, varianten=(), **mehr):
    vid = f"{PRAEFIX}{art}:{'+'.join(regeln)}"
    return {"id": vid, "art": art, "stufe": stufe, "regeln": list(regeln), "kurz": kurz, "titel": titel, "gruende": gruende,
            "varianten": [v for v in varianten if v], "ignoriert": vid in ctx["ignoriert"], **mehr}


def _tage_text(t):
    if t < 2:
        return f"{round(t * 24)} Stunden"
    return f"{t:.1f}".rstrip("0").rstrip(".").replace(".", ",") + " Tage"


def _bedarf_zeilen(stellen):
    """[(Text, Pfad in HA oder "")]: eine Zeile je Karte und Helfer; Abfragen treffen oft viele Entitäten und
    stehen deshalb zusammengefasst."""
    out, abfragen = [], {}
    for b, wert, tage in stellen:
        satz, werte = BEDARF_ZEILE[b.art, wert, b.sicher], (_tage_text(b.tage), _tage_text(tage))
        if b.art == "abfrage":
            abfragen.setdefault((satz, b.name, b.ort, *werte, b.link), []).append(b.entity_id)
        else:
            out.append((satz.format(entity=b.entity_id, name=b.name, ort=b.ort, bedarf=werte[0], tage=werte[1]), b.link))
    for (satz, name, ort, bedarf, tage, link), ids in abfragen.items():
        mehr = f" … (+{len(ids) - BEDARF_STELLEN})" if len(ids) > BEDARF_STELLEN else ""
        out.append((satz.format(entity=", ".join(ids[:BEDARF_STELLEN]) + mehr, name=name, ort=ort, bedarf=bedarf, tage=tage), link))
    return out


def _bedarf_befund(ctx, rid, art, stellen):
    sicher = any(b.sicher for b, _wert, _tage in stellen)
    stellen = sorted(stellen, key=lambda s: (not s[0].sicher, -s[0].tage, s[0].entity_id))
    kurz, kurz_evtl, titel, titel_evtl, abhilfe = BEDARF_TEXT[art]
    zeilen = _bedarf_zeilen(stellen)
    gruende = [text for text, _link in zeilen[:BEDARF_STELLEN]]
    if len(zeilen) > BEDARF_STELLEN:
        gruende.append(f"und {len(zeilen) - BEDARF_STELLEN} weitere Fundstellen")
    gruende.append(abhilfe)
    b = _befund(ctx, art, "grau", [rid], kurz if sicher else kurz_evtl, (titel if sicher else titel_evtl).format(regel=rid), gruende,
                stellen=len(stellen), orte=len({s[0].ort for s in stellen}),
                links=[link for _text, link in zeilen[:BEDARF_STELLEN]])
    # Ausblenden gilt nur für die heutigen Fundstellen: Kommt eine Entität oder ein längerer Zeitraum dazu, erscheint der Befund wieder
    stand = "|".join(sorted({f"{s[0].entity_id}={s[0].tage:g}" for s in stellen}))
    b["id"] += ":" + hashlib.sha256(stand.encode()).hexdigest()[:10]
    b["ignoriert"] = b["id"] in ctx["ignoriert"]
    return b


def _verlauf_befund(ctx, stellen):
    """Ein Befund für HA:standard statt je Quelle einer: dort hilft kein „Regel bearbeiten“ (es träfe alles ohne eigene Regel), sondern eine
    neue oder erweiterte Regel für einzelne Entitäten. Deshalb eine Zeile je Entität und Datenart mit allen Quellen, einzeln ausblendbar."""
    ents = {e["entity_id"].lower(): e for e in ctx["ents"]}
    je = {}
    for b, wert, tage in stellen:
        je.setdefault((b.entity_id, wert), (tage, []))[1].append(b)
    zeilen = []
    for (eid, wert), (tage, quellen) in je.items():
        e = ents[eid]
        quellen.sort(key=lambda b: (-b.tage, not b.sicher, b.art, b.name))
        # Die Kennung enthält den Bedarf: Braucht eine Quelle später mehr, erscheint die ausgeblendete Zeile wieder
        zid = PRAEFIX + ":".join(("verlauf", eid, wert, format(quellen[0].tage, "g")))
        zeilen.append({"id": zid, "entity_id": e["entity_id"], "geraet": e.get("herkunft") or "",
                       "integration": e.get("plattform") or "", "wert": wert, "haelt": tage, "braucht": math.ceil(quellen[0].tage), "sicher": quellen[0].sicher,
                       "ignoriert": zid in ctx["ignoriert"],
                       "quellen": [{"art": b.art, "name": b.name, "ort": b.ort, "tage": b.tage, "sicher": b.sicher, "link": b.link} for b in quellen]})
    zeilen.sort(key=lambda z: (z["integration"], z["geraet"].lower(), z["entity_id"], z["wert"]))
    offen = sum(not z["ignoriert"] for z in zeilen)
    b = _befund(ctx, "verlauf", "grau", [rg.HA_STANDARD_ID], f"Verlauf zu kurz ({offen or len(zeilen)})", "HA-Standard: Verlauf zu kurz", [], zeilen=zeilen)
    b["ignoriert"] = not offen
    return b


LISTEN_TYPEN = ("entity", "glob", "schutz")      # Regeln, die einzelne Entitäten als feste Einträge aufnehmen


def passende_regeln(bestand, ents, ids, pkd, bedarf=None):
    """Regeln mit Entitätenliste, auch passive, für „Regel erweitern“: Nähe zur Auswahl und was sich für sie ändern würde.
    [{id, geraet, integration, enthalten, verkuerzt: [{wert, alt, neu}], reicht}]
      geraet, integration  wie viele weitere Entitäten desselben Geräts bzw. derselben Integration die Regel trifft
      enthalten            wie viele der gewählten sie schon trifft
      verkuerzt            Werte in Tagen, die für mindestens eine gewählte Entität kürzer würden (None = unbegrenzt)
      reicht               bedarf {Entität: {Datenart: Tage}} danach gedeckt; ohne bedarf None
    Eine passive Regel wird bewertet, als wäre sie aktiv."""
    gewaehlt = set(ids)
    wahl = [e for e in ents if e["entity_id"] in gewaehlt and e.get("werte")]
    geraete, integrationen = ({e[k] for e in wahl if e.get(k)} for k in ("device_id", "plattform"))
    nachbarn = [e for e in ents if e["entity_id"] not in gewaehlt and (e.get("device_id") in geraete or e.get("plattform") in integrationen)]
    platz = {r["id"]: (rg.rang(r), i) for i, r in enumerate(bestand["regeln"])}
    out = []
    for r in bestand["regeln"]:
        if r["typ"] not in LISTEN_TYPEN:
            continue
        feste = set(r["muster"])
        trifft = (lambda e, f=feste: e["entity_id"] in f) if r["typ"] == "entity" else (lambda e, r=r: _trifft_regel(r, e))
        nah = [e for e in nachbarn if trifft(e)]
        verkuerzt, reicht = {}, True
        for e in wahl:
            neu = _tage_mit_regel(r, e, platz, pkd)
            for a in rg.WERTE:
                alt = e["werte"][a]["tage"]
                if (a == "langzeit" and not e.get("lts_rows")) or neu[a] is None or (alt is not None and neu[a] >= alt):
                    continue
                bisher = verkuerzt.get(a)
                if bisher is None or (bisher["alt"] is not None and (alt is None or alt > bisher["alt"])):
                    verkuerzt[a] = {"wert": a, "alt": alt, "neu": neu[a]}
            reicht = reicht and all(neu[a] is None or neu[a] >= tage for a, tage in (bedarf or {}).get(e["entity_id"], {}).items())
        out.append({"id": r["id"], "geraet": sum(e.get("device_id") in geraete for e in nah), "integration": sum(e.get("plattform") in integrationen for e in nah),
                    "enthalten": sum(trifft(e) for e in wahl), "verkuerzt": list(verkuerzt.values()), "reicht": reicht if bedarf else None})
    return out


def _tage_mit_regel(r, e, platz, pkd):
    """Wirksame Tage der Entität, wenn r sie zusätzlich trifft. Regeln, die weiter vorn gelten, behalten ihren Vorrang."""
    werte = e["werte"]
    # Glob-Regeln gelten weder für Zähler noch für verwaiste Entitäten (wie Aufloeser.loese)
    greift = r["typ"] != "glob" or ((e.get("status") or "aktiv") == "aktiv" and not (e.get("state_class") or "").startswith("total"))
    neu = {a: {"wert": r[a] if greift and r[a] and platz[r["id"]] <= platz.get(werte[a]["regel"], (math.inf,)) else werte[a]["wert"]} for a in rg.WERTE}
    return rg.wirksame_tage(neu, pkd)[0]


def _ohne_muster(r, muster):
    rest = [m for m in r["muster"] if m not in muster]
    return {"setzen": [{**r, "muster": rest}]} if rest else {"entfernen": [r["id"]]}


def _wertetext(r):
    if r["typ"] == "schutz":
        return "Schutz"
    teile = [rg.anzeige(r[a]) if a != "attribute" else f"Attribute {rg.anzeige(r[a])}" for a in ("kurzzeit", "attribute", "langzeit") if r[a]]
    return " / ".join(teile) if r["typ"] != "event" else rg.anzeige(r["kurzzeit"])



def _naechste_id(regeln):
    n = max([int(r["id"][1:]) for r in regeln if r["id"][:1] == "R" and r["id"][1:].isdigit()] or [0])
    return f"R{n + 1:02d}"


def _ausnahme_variante(ru, rs, eids, ctx):
    """entity-Regel mit den Werten von ru für eids – eine schon vom Check angelegte Ausnahme für ru wird erweitert
    (keine fremde entity-Regel mit zufällig gleichen Werten, sonst landen Entitäten in einer thematisch anderen Regel)."""
    bestand = ctx["bestand"]
    werte = {a: ru[a] for a in rg.WERTE}
    gleich = next((r for r in bestand["regeln"] if r["aktiv"] and r["typ"] == "entity" and r["name"].startswith(f"Ausnahme: {ru['name']}")
                   and all(r[a] == werte[a] for a in rg.WERTE)), None)
    if gleich:
        return variante(f"{ru['id']} soll gelten: {len(eids)} Entitäten in {gleich['id']} aufnehmen",
                        {"setzen": [{**gleich, "muster": list(dict.fromkeys(gleich["muster"] + eids))}]}, ctx,
                        f"{gleich['id']} (entity) hat dieselben Werte wie {ru['id']} und Vorrang vor {rs['id']} – keine neue Regel nötig.")
    rid = _naechste_id(bestand["regeln"])
    neu = {"id": rid, "name": f"Ausnahme: {ru['name']} (vor {rs['id']})", "typ": "entity", "muster": eids, "aktiv": True,
           "notiz": f"Regelwerk-Check: {ru['id']} gilt hier statt {rs['id']}", **werte}
    return variante(f"{ru['id']} soll gelten: neue Regel {rid} (entity) mit den Werten von {ru['id']}",
                    {"setzen": [neu]}, ctx, f"entity hat Vorrang vor {rs['typ']} – nur diese {len(eids)} Entitäten ändern sich.")


def _werte_text(arten):
    """Aufzählung der Werte in fester Reihenfolge, z. B. „Kurzzeit, Attribute und Langzeit“."""
    namen = [WERT_NAME[a] for a in rg.WERTE if a in arten]
    return " und ".join([", ".join(namen[:-1]), namen[-1]] if len(namen) > 1 else namen)


def _angleichen_varianten(ru, rs, arten, ctx):
    """Werte angleichen – wirkt auf alle Treffer der geänderten Regel, die Liste zeigt es."""
    namen = _werte_text(arten)
    return [variante(f"{rs['id']} übernimmt {namen} von {ru['id']}", {"setzen": [{**rs, **{a: ru[a] for a in arten}}]}, ctx,
                     f"ändert {rs['id']} für alle Entitäten, die sie bestimmt."),
            variante(f"{ru['id']} übernimmt {namen} von {rs['id']}", {"setzen": [{**ru, **{a: rs[a] for a in arten}}]}, ctx,
                     f"dann gibt es keinen Unterschied mehr; ändert {ru['id']} für alle Entitäten, die sie bestimmt.")]


def _trifft_e(r, muster, e):
    """Trifft die Regel r mit nur diesem Muster die Entität e?"""
    return _trifft_regel({**r, "muster": [muster]}, e)


def _trifft_regel(r, e):
    return bool(rg.Aufloeser._trifft(r, e["entity_id"], e["entity_id"].split(".", 1)[0], e.get("device_class") or "",
                                     e.get("status") or "aktiv", e.get("rows_24h"), e.get("plattform") or "", e.get("device_id")))


def _nur_eigene_muster(r, eids, ctx):
    """Muster von r, ohne die r keine der eids mehr trifft – nur wenn sie sonst nichts treffen, sonst []."""
    weg = []
    for m in r["muster"]:
        treffer = {e["entity_id"] for e in ctx["ents"] if _trifft_e(r, m, e)}
        if treffer & eids:
            if treffer - eids:
                return []          # das Muster trifft auch andere Entitäten
            weg.append(m)
    return weg


def _ueberschneidung_varianten(ru, rs, eids, arten, ctx):
    """ru und rs (gleicher Typ) treffen beide eids, es gilt rs, weil sie weiter vorn steht. Wege, ru gelten zu lassen,
    rs bewusst gelten zu lassen oder die Werte anzugleichen."""
    u, s = ru["id"], rs["id"]
    out = []
    aus_rs, aus_ru = _nur_eigene_muster(rs, set(eids), ctx), _nur_eigene_muster(ru, set(eids), ctx)
    if aus_rs:
        out.append(variante(f"{u} soll gelten: {', '.join(aus_rs[:6])}{' …' if len(aus_rs) > 6 else ''} aus {s} entfernen",
                            _ohne_muster(rs, aus_rs), ctx, f"{s} trifft damit sonst nichts."))
    else:
        v = variante(f"{u} soll gelten: {u} vor {s} stellen", {"vor": [u, s]}, ctx,
                     "Gilt auch für künftige Entitäten, die beide Regeln treffen.")
        out.append(v)
        # Die Ausnahme nur anbieten, wenn das Umstellen auch andere Entitäten ändert – sonst wäre sie nur eine Regel mehr
        if ru["typ"] != "entity" and v["diff"]["anzahl"] > len(eids):
            out.append(_ausnahme_variante(ru, rs, eids, ctx))
    if aus_ru:
        out.append(variante(f"{s} soll gelten: {', '.join(aus_ru[:6])}{' …' if len(aus_ru) > 6 else ''} aus {u} entfernen",
                            _ohne_muster(ru, aus_ru), ctx, f"{u} trifft damit sonst nichts."))
    return out + _angleichen_varianten(ru, rs, arten, ctx)


def _vorrang_varianten(ru, rs, eids, arten, ctx):
    """ru wird bei eids von rs (anderer, ranghöherer Typ) überstimmt. Drei Wege, ru gelten zu lassen bzw. anzugleichen."""
    out = [_ausnahme_variante(ru, rs, eids, ctx), *_angleichen_varianten(ru, rs, arten, ctx)]
    # Die Entitäten aus rs herausnehmen: die Muster von rs entfernen, die diese Entitäten treffen – dann greift ru dort
    nach_eid = {e["entity_id"]: e for e in ctx["ents"]}
    weg = [m for m in rs["muster"] if any(_trifft_e(rs, m, nach_eid[eid]) for eid in eids if eid in nach_eid)]
    if weg:
        breit = any(_platzhalter(m) for m in weg)
        out.append(variante(f"{rs['id']}: {len(eids)} Entitäten herausnehmen – {len(weg)} Muster aus {rs['id']} entfernen",
                            _ohne_muster(rs, weg), ctx,
                            f"{ru['id']} greift dann bei diesen Entitäten. Entfernt: {', '.join(weg[:6])}{' …' if len(weg) > 6 else ''}."
                            + (f" Ein Platzhalter trifft womöglich weitere Entitäten – die Liste zeigt jede Änderung." if breit else "")))
    return out



def zusammengelegt(gruppe, name=None):
    """Erste Regel der Gruppe mit allen Mustern (Reihenfolge der Liste, ohne Dopplungen) und vereinten Notizen."""
    erste = gruppe[0]
    muster = list(dict.fromkeys(m for r in gruppe for m in r["muster"]))
    if not name:
        if erste["typ"] == "herkunft":
            liste = ", ".join(muster[:4]) + (f" … (+{len(muster) - 4})" if len(muster) > 4 else "")
            name = f"Integrationen {liste}"
        else:
            name = " + ".join(r["name"] for r in gruppe)
            if len(name) > 80:
                name = f"{erste['name']} (+{len(gruppe) - 1} zusammengelegt)"
    notizen = list(dict.fromkeys(r["notiz"] for r in gruppe if r["notiz"]))
    # Notizen weglassen, die schon in einer anderen stecken („Empfehlung des RS DB HM“ in „… HM: eine Regel …“)
    notiz = " · ".join(n for n in notizen if not any(n != m and n in m for m in notizen))
    return {**erste, "name": rg.name_mit_suffix(name, erste), "muster": muster, "notiz": notiz}


def zusammenlegen_variante(gruppe, ctx, name=None):
    """Variante „zusammenlegen“: zuerst in die erste Regel; ändert das etwas (eine Regel dazwischen mit anderem Wert), in die letzte."""
    ids = [r["id"] for r in gruppe]
    v = variante(f"{len(gruppe)} Regeln zu {ids[0]} zusammenlegen",
                 {"setzen": [zusammengelegt(gruppe, name)], "entfernen": ids[1:]}, ctx,
                 "Gleicher Typ und gleiche Werte – innerhalb eines Typs zählt nur die Reihenfolge.")
    if v["neutral"] or len(gruppe) < 2:
        return v
    hinten = [gruppe[-1], *gruppe[:-1]]
    w = variante(f"{len(gruppe)} Regeln zu {ids[-1]} zusammenlegen",
                 {"setzen": [{**zusammengelegt(hinten, name), "muster": list(dict.fromkeys(m for r in gruppe for m in r["muster"]))}],
                  "entfernen": ids[:-1]}, ctx,
                 "Gleicher Typ und gleiche Werte; an der Stelle der letzten Regel, weil dazwischen eine Regel mit anderem Wert steht.")
    return w if w["neutral"] else v


# Datenverlust
# Grundsatz Ampel: rot nur, wenn das Regelwerk möglicherweise ungewollt Daten durch den Manager
# löschen lässt. Ein Vorrang-/Unwirksam-Befund ist deshalb nur rot, wenn die geltende Regel bei mindestens einer Entität
# (bzw. einem Event-Typ) für einen Wert KÜRZER hält als die überstimmte; sonst gelb (Pflege, kein drohender Datenverlust).

VERLUST_TEXT = "möglicher ungewollter Datenverlust – die geltende Regel hält kürzer als die überstimmte"
KEIN_VERLUST_TEXT = "kein drohender Datenverlust – die geltende Regel hält mindestens so lange wie die überstimmte"


def wirksam(art, wert, pkd, kurz=None):
    """Wirksame Tage eines Regelwerts wie regeln.wirksame_tage (None = unbegrenzt); unbekannt → False."""
    if wert is None:
        return False
    if art == "kurzzeit":
        return pkd if wert == "global" else 0 if wert == "keine" else min(rg.in_tagen(wert) or 0, pkd)
    if art == "attribute":
        k = pkd if kurz is None else kurz
        return k if wert == "wie_kurzzeit" else 0 if wert == "keine" else min(rg.in_tagen(wert) or 0, k)
    return None if wert == "unbegrenzt" else 0 if wert == "keine" else rg.in_tagen(wert)


def kuerzer(sieger, unterlegen):
    """True, wenn der Sieger kürzer hält (None = unbegrenzt). Unbekannter Wert (alte Analyse) zählt vorsichtshalber als kürzer."""
    if sieger is False or unterlegen is False:
        return True
    if unterlegen is None:
        return sieger is not None
    return sieger is not None and sieger < unterlegen



def befunde(pl, bestand, ignoriert=(), live=None, umbenannt=None, kaum_mb=KAUM_VOLUMEN_MB, karten=()):
    """umbenannt: {alte ID: heutige ID} aus den Tagesständen (main._umbenennungen); None/leer = keine erkannt.
    kaum_mb: Schwelle „kaum Volumen“ in MB, 0/None = Befund aus.
    karten: Verlauf, den Karten, Helfer und Abfragen brauchen (kartenbedarf.lies, abfragebedarf.lies)."""
    ents = pl.get("entitaeten", [])
    ctx = {"bestand": bestand, "ents": ents, "events": pl.get("events", []), "ignoriert": set(ignoriert),
           "pkd": int((pl.get("stand") or {}).get("purge_keep_days") or 3650),
           "ids": {e["entity_id"] for e in ents}}
    bz = tote.bezug(ents, live)      # Tot = nicht in Registry und ohne Zustand (live), ersatzweise laut Analyse
    aktiv = _aktiv(bestand)
    nach_id = {r["id"]: r for r in aktiv}
    stufe = {r["id"]: rg.rang(r) for r in aktiv}
    pos = {r["id"]: i for i, r in enumerate(bestand["regeln"])}
    out = []

    # Gewinne und Überstimmungen je Regel aus dem Probelauf (je Entität und Wert)
    gewinnt, ueberstimmt, von = Counter(), Counter(), {}
    verlust = set()   # Regeln, die irgendwo von einer kürzer haltenden Regel überstimmt werden
    bewusst = {}      # Dto., aber nur durch bewusste Einzelentscheidungen bzw. als dynamische Regel → {Regel: {Sieger}}
    konflikt = {}   # (X, Y) → [Beispiele]: X wird von Y (anderer Typ) mit anderem Wert überstimmt
    arten_je = {}   # (X, Y) → {Werte, in denen sich die beiden unterscheiden}
    ueber = {}      # (X, Y) → {Entität: Beispiel}: X wird von Y (GLEICHER Typ, anderes Muster) mit anderem Wert überstimmt

    def merke(ziel, u, s, e, a, wa, wu, kurz):
        arten_je.setdefault((u, s), set()).add(a)
        je = ziel.setdefault((u, s), {})
        alt = je.get(e["entity_id"])
        if not alt or kurz and not alt[4]:    # die Tabelle zeigt einen Wert je Entität, ein kürzer gehaltener geht vor
            je[e["entity_id"]] = (a, wa, wu, e.get("rows_24h") or 0, kurz)

    for e in ents:
        w = e.get("werte") or {}
        sieger = {(w.get(a) or {}).get("regel") for a in ("kurzzeit", "attribute", "langzeit")} - {None}   # Auch Attribute
        for s in sieger:
            gewinnt[s] += 1
        unterlegen = {}
        for a in ("kurzzeit", "attribute", "langzeit"):
            x = w.get(a) or {}
            for u in x.get("ueberstimmt") or []:
                if u["regel"] in sieger or not u.get("regel"):
                    continue
                kz = (w.get("kurzzeit") or {}).get("tage")
                kurz = kuerzer(x["tage"] if "tage" in x else False, wirksam(a, u.get("wert"), ctx["pkd"], kz))
                if kurz:
                    sr, rs_, ru_ = x.get("regel") or "", nach_id.get(x.get("regel")), nach_id.get(u["regel"])
                    # gleicher Typ (z. B. zwei entity-Regeln mit derselben Entität) ist ein Widerspruch, keine bewusste Ausnahme
                    gleich = bool(rs_ and ru_ and rs_["typ"] == ru_["typ"])
                    if sr.startswith("E:") or (rs_ and rs_["typ"] in BEWUSST_TYPEN and not gleich) or (ru_ and ru_["typ"] in DYNAMISCH):
                        bewusst.setdefault(u["regel"], set()).add(sr)     # Bewusst, kein ungewollter Verlust
                    else:
                        verlust.add(u["regel"])
                unterlegen.setdefault(u["regel"], []).append((a, x.get("regel"), x.get("anzeige"), u.get("anzeige"), kurz))
        for u, l in unterlegen.items():
            ueberstimmt[u] += 1
            for _a, s, _wa, _wu, _k in l:
                von.setdefault(u, Counter())[s] += 1
            # Rangkonflikt: Sieger ist ein anderer Typ (nicht Schutz, nicht E:) und setzt einen anderen Wert
            ru = nach_id.get(u)
            # Unbenutzt wie vielschreiber dynamisch – eine Ausnahme-Regel (entity, feste Liste) wäre für wechselnde Treffer falsch
            if not ru or ru["typ"] in DYNAMISCH + ("ha_standard", "schutz") or u.startswith("E:"):
                continue
            for a, s, wa, wu, kurz in l:
                rs = nach_id.get(s)
                # Gleicher Typ, teilweise überschneidende Muster, anderer Wert – die vordere setzt sich still durch
                if rs and rs["typ"] == ru["typ"] and wa != wu and not s.startswith("E:") and rs["typ"] not in DYNAMISCH + ("ha_standard", "schutz"):
                    merke(ueber, u, s, e, a, wa, wu, kurz)
                # entity-Regeln (auch Ausnahmen aus diesem Check) sind bewusste Einzelentscheidungen – kein Konflikt
                if not rs or rs["typ"] in ("schutz", "ha_standard", "entity", "geraet") or s.startswith("E:") or rs["typ"] == ru["typ"] or wa == wu:
                    continue
                merke(konflikt, u, s, e, a, wa, wu, kurz)
    # Event-Regeln: Gewinne und Überstimmungen je Event-Typ
    for t in ctx["events"]:
        x = rg.event_regel(bestand, t["event_type"], ctx["pkd"])
        if x["regel"]:
            gewinnt[x["regel"]] += 1
        for u in x["ueberstimmt"]:
            if u["regel"] != rg.HA_STANDARD_ID:
                ueberstimmt[u["regel"]] += 1
                if kuerzer(x["tage"], wirksam("kurzzeit", u.get("wert"), ctx["pkd"])):
                    verlust.add(u["regel"])
                von.setdefault(u["regel"], Counter())[x["regel"]] += 1

    def text_von(rid, n=4):
        return ", ".join(f"{s} ({c})" for s, c in von.get(rid, Counter()).most_common(n))

    # gleiche Muster in aktiven Regeln desselben Typs: [(frühere, spätere, muster)]
    doppelt = []
    for t in DOPPELT_TYPEN:
        l = sorted((r for r in aktiv if r["typ"] == t), key=lambda r: pos[r["id"]])
        for i, a in enumerate(l):
            for b in l[i + 1:]:
                gemeinsam = [m for m in b["muster"] if m in a["muster"]]
                if gemeinsam:
                    doppelt.append((a, b, gemeinsam))

    # 1. wirkungslos: trifft etwas, gewinnt nirgends
    wirkungslos = set()
    for r in aktiv:
        # Unbenutzt nie als „unwirksam“ melden – heute überstimmte Treffer sagen nichts über die nächste Analyse
        if r["typ"] in ("ha_standard", "unbenutzt") or gewinnt[r["id"]] or not ueberstimmt[r["id"]]:
            continue
        wirkungslos.add(r["id"])
        var = []
        for a, b, gem in doppelt:
            if b["id"] == r["id"]:
                var.append(variante(f"{', '.join(gem)} aus {a['id']} entfernen – {r['id']} wirkt dann",
                                    _ohne_muster(a, gem), ctx,
                                    f"{a['id']} steht weiter vorn und enthält dasselbe Muster – deshalb kommt {r['id']} nie zum Zug."))
        var.append(variante(f"{r['id']} entfernen", {"entfernen": [r["id"]]}, ctx, "Die Regel bewirkt heute nichts."))
        einheit = "Event-Typen" if r["typ"] == "event" else "Entitäten"
        # Rot nur, wenn eine geltende Regel irgendwo kürzer hält (möglicher ungewollter Datenverlust)
        rot_ = r["id"] in verlust
        # Kürzer hält nur eine bewusste Einzelentscheidung bzw. die Regel ist dynamisch → gelb mit eigenem Text
        bew = sorted(bewusst.get(r["id"]) or ())
        verlust_text = VERLUST_TEXT if rot_ else (f"kein ungewollter Datenverlust – kürzer hält bewusst {', '.join(bew[:6])}"
                                                  " (Einzel-, Geräte- oder Schutzregel bzw. dynamische Regel)" if bew else KEIN_VERLUST_TEXT)
        out.append(_befund(ctx, "wirkungslos", "rot" if rot_ else "gelb", [r["id"]], "unwirksam", f"Regel {r['id']}: unwirksam",
                           [f"trifft {ueberstimmt[r['id']]} {einheit}, ist aber bei allen unwirksam – sie setzt nirgends einen Wert",
                            f"Vorrang haben: {text_von(r['id'])}",
                            verlust_text], var))

    # 1b. ohne Treffer: trifft nichts. Tote und umbenannte feste IDs haben eigene Befunde
    nur_zaehler = Counter(rid for e in ents for rid in e.get("geschuetzt") or [])
    for r in aktiv:
        rid = r["id"]
        if r["typ"] in ("ha_standard", *rg.WECHSELNDE_TYPEN) or gewinnt[rid] or ueberstimmt[rid] or tote.tote_muster(r, bz):
            continue
        grund = ("Kein Event-Typ der letzten Analyse passt zu ihren Mustern." if r["typ"] == "event"
                 else f"Ihre Muster passen nur auf Zähler ({nur_zaehler[rid]}) – die sind vor Musterregeln geschützt." if nur_zaehler[rid]
                 else "Keine Entität der letzten Analyse passt zu ihren Mustern.")
        out.append(_befund(ctx, "ohne_treffer", "grau", [rid], "ohne Treffer", f"Regel {rid}: ohne Treffer",
                           [grund, "Typische Ursachen: Integration oder Gerät entfernt, Tippfehler im Muster. "
                                   "Steht die Regel vorsorglich da, „Bewusst so“ wählen."],
                           [variante(f"{rid} entfernen", {"entfernen": [rid]}, ctx, "Die Regel bewirkt heute nichts.")]))

    # 2. gleiche Muster in zwei Regeln desselben Typs (soweit nicht schon als wirkungslos gemeldet)
    for a, b, gem in doppelt:
        if b["id"] in wirkungslos or a["id"] in wirkungslos:     # unwirksame vordere Regel gilt dort nicht
            continue
        rot_ = b["id"] in verlust      # die vordere Regel hält kürzer als die hintere → möglicher ungewollter Datenverlust
        out.append(_befund(ctx, "doppelt", "rot" if rot_ else "gelb", [a["id"], b["id"]], "Muster doppelt",
                           f"Regeln {a['id']} und {b['id']}: Muster doppelt",
                           [f"{', '.join(gem)} steht in beiden Regeln (Typ {a['typ']}); für diese Treffer gilt {a['id']} – sie steht weiter vorn",
                            VERLUST_TEXT if rot_ else KEIN_VERLUST_TEXT],
                           [variante(f"{', '.join(gem)} aus {b['id']} entfernen", _ohne_muster(b, gem), ctx,
                                     f"Bei {b['id']} wirkt das Muster nur, wo {a['id']} einen Wert nicht setzt."),
                            variante(f"{', '.join(gem)} aus {a['id']} entfernen", _ohne_muster(a, gem), ctx,
                                     f"Dann gelten für diese Treffer die Werte von {b['id']}.")]))

    # 2b. Überschneidung – zwei Regeln desselben Typs mit verschiedenen Mustern treffen teilweise dieselben
    #     Entitäten und setzen dort verschiedene Werte; es gilt still die vordere. Gleich lange Vorhaltung = folgenlos, kein Befund
    #     Nicht, wenn das Paar schon als „Muster doppelt“ gemeldet ist oder eine der Regeln unwirksam ist.
    doppelt_paare = {(a["id"], b["id"]) for a, b, _g in doppelt}
    for (u, s_), betr in sorted(ueber.items(), key=lambda kv: -len(kv[1])):
        if (s_, u) in doppelt_paare or (u, s_) in doppelt_paare or u in wirkungslos or s_ in wirkungslos:
            continue
        ru, rs = nach_id[u], nach_id[s_]
        bsp = sorted(betr.items(), key=lambda kv: (not kv[1][4], -kv[1][3]))
        n_ = f"{len(betr)} {'Entität' if len(betr) == 1 else 'Entitäten'}"
        n_kurz = sum(1 for x in betr.values() if x[4])
        out.append(_befund(ctx, "ueberschneidung", "rot" if n_kurz else "gelb", [u, s_], "Überschneidung",   # wie vorrang: [unwirksam, wirksam]
                           f"Regeln {s_} und {u}: Überschneidung bei {n_}",
                           [f"{s_} und {u} (beide Typ {'integration' if rs['typ'] == 'herkunft' else rs['typ']}) treffen {n_} gemeinsam, mit "
                            f"verschiedenen Werten. Dort gilt {s_} – sie steht weiter vorn; {u} wirkt nur bei ihren übrigen Treffern.",
                            f"Bei {n_kurz} davon hält {s_} kürzer als {u} – möglicher ungewollter Datenverlust." if n_kurz else KEIN_VERLUST_TEXT,
                            f"Soll {s_} dort gelten, „bewusst so“ wählen – sonst einen Vorschlag."],
                           _ueberschneidung_varianten(ru, rs, [eid for eid, _x in bsp], sorted(arten_je[(u, s_)]), ctx), wahl_pflicht=True,
                           beispiele=[{"entity_id": eid, "wert": WERT_NAME[a],
                                       "gilt": wa, "statt": wu, "rows_24h": n, "kuerzer": k} for eid, (a, wa, wu, n, k) in bsp[:BEISPIELE]]))

    # 2c. Langzeit kürzer als Kurzzeit – die Statistik verschwindet vor den Rohdaten, aus denen sie entsteht
    for r in aktiv:
        if r["typ"] in ("schutz", "event") or r["id"].startswith("E:") or r["id"] in wirkungslos:   # unwirksam: erst das klären
            continue
        kw, lw = r.get("kurzzeit"), r.get("langzeit")
        k = ctx["pkd"] if kw == "global" else rg.in_tagen(kw) if kw not in (None, "keine") else None
        lz = rg.in_tagen(lw) if lw not in (None, "keine", "unbegrenzt") else None
        if k is None or lz is None or lz >= min(k, ctx["pkd"]):
            continue
        var = [variante(f"Langzeit von {r['id']} auf {rg.anzeige(kw)} setzen", {"setzen": [{**r, "langzeit": kw}]}, ctx,
                        "Dann bleibt die Langzeitstatistik mindestens so lange wie die Kurzzeitdaten.")] if kw not in ("global",) else []
        out.append(_befund(ctx, "lz_kurz", "gelb", [r["id"]], "Langzeit < Kurzzeit", f"Regel {r['id']}: Langzeit kürzer als Kurzzeit",
                           [f"Kurzzeit {rg.anzeige(kw)}, Langzeit {rg.anzeige(lw)}: Die Langzeitstatistik wird vor den Kurzzeitdaten gelöscht.",
                            "Meist ist das ein Versehen – üblich ist eine Langzeit, die mindestens so lang ist wie die Kurzzeit."], var))

    # 3. Vorrang zwischen Typen mit anderem Wert – auflösen, wie der Nutzer es will (keine Vorauswahl):
    #    Ausnahme (entity-Regel mit den Werten der unterlegenen Regel, bestehende gleichwertige wird erweitert) oder Werte angleichen
    for (u, s), betr in sorted(konflikt.items(), key=lambda kv: -len(kv[1])):
        ru, rs = nach_id[u], nach_id[s]
        bsp = sorted(betr.items(), key=lambda kv: (not kv[1][4], -kv[1][3]))
        arten = sorted(arten_je[(u, s)])
        n_ = f"{len(betr)} {'Entität' if len(betr) == 1 else 'Entitäten'}"
        n_kurz = sum(1 for x in betr.values() if x[4])      # Dort hält die geltende Regel kürzer
        out.append(_befund(ctx, "vorrang", "rot" if n_kurz else "gelb", [u, s], "teilweise unwirksam",
                           f"Regel {u}: bei {n_} unwirksam – {s} hat Vorrang",
                           [f"{u} ist bei {n_} unwirksam: dort gilt {s} mit anderem Wert, weil Typ {rs['typ']} Vorrang vor Typ {ru['typ']} hat "
                            f"(der Typ bestimmt den Vorrang, nicht die Reihenfolge). Bei allen übrigen Entitäten wirkt {u} weiter.",
                            f"Bei {n_kurz} davon hält {s} kürzer als {u} – möglicher ungewollter Datenverlust." if n_kurz else KEIN_VERLUST_TEXT,
                            f"Soll {s} dort gelten, „bewusst so“ wählen – sonst einen Vorschlag."],
                           _vorrang_varianten(ru, rs, [eid for eid, _x in bsp], arten, ctx), wahl_pflicht=True,
                           beispiele=[{"entity_id": eid, "wert": WERT_NAME[a],
                                       "gilt": wa, "statt": wu, "rows_24h": n, "kuerzer": k} for eid, (a, wa, wu, n, k) in bsp[:BEISPIELE]]))

    # 4. tote Muster: genaue IDs (entity, glob, schutz), die es in HA nicht mehr gibt.
    # Einträge, deren Entität laut den Tagesständen heute unter neuer ID steht, sind kein totes Muster, sondern ein
    # eigener Befund „umbenannt“ – dieselbe Trennung wie die Chips im Regelwerk-Check. Ohne Variante: Klick auf den Chip öffnet in der
    # App den Dialog „Umbenannte Entitäten“ für diese Regel (Ersetzen dort über tote.ersetze mit Sicherung).
    # Der Befund „umbenannt“ entsteht für alle Regeln (auch passive), damit die Summe der Chips je Regel zum Knopf passt.
    umb = umbenannt or {}
    # Stufe wie im Statusbericht – rot, wenn die neue ID dadurch kürzer gehalten (oder nicht mehr geschützt)
    # wird als unter dem alten Namen, sonst gelb; passive Regeln wirken nicht → grau
    aufl, kuerzer_alt = None, {}
    def umb_kuerzer(m):
        nonlocal aufl
        if m not in kuerzer_alt:
            e_neu = nach_eid_alle.get(umb[m])
            try:
                aufl = aufl or rg.Aufloeser(bestand)
                kuerzer_alt[m] = bool(e_neu) and rg.umbenennung_kuerzer(aufl, e_neu, m, ctx["pkd"])
            except (KeyError, TypeError, ValueError, AttributeError):
                kuerzer_alt[m] = False
        return kuerzer_alt[m]
    nach_eid_alle = {e["entity_id"]: e for e in ents}
    for r in bestand["regeln"]:
        um = [t["muster"] for t in tote.tote_muster(r, bz) if umb.get(t["muster"])]
        if um:
            paare = [f"{m} → {umb[m]}" for m in um]
            n_kurz = sum(1 for m in um if umb_kuerzer(m)) if r.get("aktiv") else 0
            st = "grau" if not r.get("aktiv") else "rot" if n_kurz else "gelb"
            out.append(_befund(ctx, "umbenannt", st, [r["id"]], f"umbenannt ({len(um)})", f"Regel {r['id']}: {len(um)} umbenannte Entitäten",
                               [f"{len(um)} von {len(r['muster'])} Entity-IDs stehen in HA heute unter neuer ID: {', '.join(paare[:6])}{' …' if len(paare) > 6 else ''}",
                                (f"Bei {n_kurz} davon hält das Regelwerk die neue ID kürzer als die alte – möglicher ungewollter Datenverlust."
                                 if n_kurz else "Die Regel ist passiv – sie wirkt heute nicht." if not r.get("aktiv")
                                 else "Die neue ID wird nicht kürzer gehalten – kein drohender Datenverlust, aber die Regel sollte nachgezogen werden."),
                                "Sammelweise ersetzen: Knopf „Umbenannte Entitäten …“ im Regelwerk-Check."],
                               umbenannt=len(um), umbenannt_kuerzer=n_kurz))
    for r in aktiv:
        tot = [t for t in tote.tote_muster(r, bz) if not umb.get(t["muster"])]
        if tot:
            namen = [t["muster"] for t in tot]
            nach_grund = Counter(tote.GRUND_TEXT[t["grund"]] for t in tot)
            out.append(_befund(ctx, "tot", "grau", [r["id"]], "tote Muster", f"Regel {r['id']}: {len(tot)} Muster ohne Entität",
                               [f"{len(tot)} von {len(r['muster'])} Entity-IDs gibt es in HA nicht mehr: {', '.join(namen[:6])}{' …' if len(namen) > 6 else ''}",
                                "Befund: " + ", ".join(f"{n}× {g}" for g, n in nach_grund.items()) + ". Sammelweise entfernen: Knopf „Tote Muster …“ im Regelwerk-Check."],
                               [variante(f"{len(tot)} Muster aus {r['id']} entfernen" if len(tot) < len(r["muster"]) else f"{r['id']} entfernen",
                                         _ohne_muster(r, namen), ctx)], tote=len(tot)))

    # Gerät je Entität (laut Analyse, nur nicht verwaiste) und die Entitäten je Gerät
    geraet_von = {e["entity_id"]: e.get("device_id") for e in ents if not rg.ist_verwaist(e.get("status"))}
    zaehler_ids = {e["entity_id"] for e in ents if (e.get("state_class") or "").startswith("total")}
    je_geraet = {}
    for eid, d in geraet_von.items():
        if d:
            je_geraet.setdefault(d, set()).add(eid)
    nach_eid = {e["entity_id"]: e for e in ents}

    # 5. zusammenlegen: gleicher Typ, gleiche Werte. Regeln sind bewusst je Gerät angelegt, damit sie sich
    # später zuordnen lassen: nur, wenn alle Regeln der Gruppe dasselbe eine Gerät treffen, bzw. bei klasse/event; nur Hinweis
    gruppen = {}
    for r in aktiv:
        if r["typ"] in ZUSAMMEN_TYPEN and not r["id"].startswith(("E:",)) and r["id"] not in wirkungslos and not _ausnahme(r):
            gruppen.setdefault((r["typ"], r["kurzzeit"], r["attribute"], r["langzeit"]), []).append(r)
    for (typ, *_w), l in gruppen.items():
        if len(l) < 2:
            continue
        if typ not in ("klasse", "event"):
            geraete_l = {geraet_von.get(e["entity_id"]) for r in l for e in _vorfilter(r, ents)}
            if len(geraete_l) != 1 or None in geraete_l:
                continue
        l.sort(key=lambda r: pos[r["id"]])
        v = zusammenlegen_variante(l, ctx)
        out.append(_befund(ctx, "zusammen", "grau", [r["id"] for r in l], f"zusammenlegen ({len(l)})",
                           f"Regeln {', '.join(r['id'] for r in l)}: zusammenlegen (Typ {'integration' if typ == 'herkunft' else typ}, gleiche Werte {_wertetext(l[0])})",
                           [f"{', '.join(r['id'] for r in l)}: gleicher Typ, gleiche Werte – eine Regel mit allen Mustern genügt",
                            "Im Dialog lässt sich die Auswahl einschränken und der Name ändern."],
                           [v], name_vorschlag=zusammengelegt(l)["name"]))

    # 6. Entity-Listen statt Platzhalter-Vorschlag (der brach bei Umbenennungen und verlor die Zuordnung zum Gerät)
    #    a) „Liste unvollständig“ (gelb): eine heute vorhandene Entität desselben Geräts (bzw. bei Listen ohne Gerät derselben
    #       Domain) fehlt in der Liste und fällt auf HA:standard – typisch für neu hinzugekommene Entitäten
    #    b) „in Geräteregel umwandeln“ (grau): die Liste nennt genau alle Entitäten eines oder mehrerer Geräte
    for r in aktiv:
        if r["typ"] != "entity" or r["id"].startswith("E:") or _ausnahme(r) or any(_platzhalter(m) for m in r["muster"]):
            continue
        if r["id"] in wirkungslos:      # eine unwirksame Regel erst klären, nicht umbauen
            continue
        liste = set(r["muster"])
        fehlt = []
        geraete_r = {}
        for m in r["muster"]:
            d = geraet_von.get(m)
            if d:
                geraete_r.setdefault(d, set()).add(m)
        for d, drin in geraete_r.items():
            alle = je_geraet.get(d, set())
            if len(drin) >= MIN_LISTE_GERAET and len(drin) >= ANTEIL_LISTE_GERAET * len(alle):
                fehlt += sorted(alle - liste)
        ohne = [m for m in r["muster"] if m in geraet_von and not geraet_von[m]]
        doms = {m.split(".", 1)[0] for m in ohne}
        if len(ohne) >= MIN_LISTE_DOMAIN and len(doms) == 1 and len(ohne) == len(r["muster"]):
            dom = next(iter(doms))
            alle_dom = {eid for eid, d in geraet_von.items() if not d and eid.split(".", 1)[0] == dom}
            if len(ohne) >= ANTEIL_LISTE_DOMAIN * len(alle_dom):
                fehlt += sorted(alle_dom - liste)
        # nur, was heute auf den Standard fällt (keine eigene Regel bestimmt die Kurzzeit)
        fehlt = [eid for eid in dict.fromkeys(fehlt)
                 if ((nach_eid.get(eid, {}).get("werte") or {}).get("kurzzeit") or {}).get("regel") in (None, rg.HA_STANDARD_ID)]
        if fehlt:
            out.append(_befund(ctx, "unvollstaendig", "gelb", [r["id"]], f"Liste unvollständig ({len(fehlt)})",
                               f"Regel {r['id']}: Liste unvollständig – {len(fehlt)} {'Entität fehlt' if len(fehlt) == 1 else 'Entitäten fehlen'}",
                               [f"Zum selben Gerät bzw. zur selben Domain gehören heute auch: {', '.join(fehlt[:6])}{' …' if len(fehlt) > 6 else ''}",
                                "Sie fallen auf HA:standard, weil die Liste sie nicht nennt – typisch für neu hinzugekommene Entitäten. "
                                "Soll der Standard gelten, den Befund ausblenden."],
                               [variante(f"{len(fehlt)} {'Entität' if len(fehlt) == 1 else 'Entitäten'} in {r['id']} aufnehmen",
                                         {"setzen": [{**r, "muster": r["muster"] + fehlt}]}, ctx)], fehlend=fehlt))
        # b) genau alle Entitäten der Geräte (ohne Zähler: geraet trifft wie glob keine Zähler – die bleiben als entity-Regel)
        ohne_z = liste - zaehler_ids
        if not geraete_r or any(not geraet_von.get(m) for m in ohne_z):
            continue
        if any((je_geraet.get(d, set()) - zaehler_ids) != (ohne_z & je_geraet.get(d, set())) for d in geraete_r):
            continue
        geraete_l = sorted({geraet_von[m] for m in ohne_z})
        if not geraete_l or len(ohne_z) < MIN_LISTE_GERAET:     # eine einzelne Entität bleibt eine bewusste Einzelregel
            continue
        setzen = [{**r, "typ": "geraet", "muster": geraete_l}]
        zl = sorted(liste & zaehler_ids)
        if zl:
            setzen.append({**r, "id": _naechste_id(bestand["regeln"]), "name": f"{r['name']} (Zähler)", "muster": zl,
                           "notiz": f"Regelwerk-Check: Zähler aus {r['id']} (Geräteregeln treffen keine Zähler)"})
        v = variante(f"{r['id']}: {len(r['muster'])} Entity-IDs → {len(geraete_l)} {'Gerät' if len(geraete_l) == 1 else 'Geräte'}",
                     {"setzen": setzen}, ctx)
        if not v["neutral"]:      # nur vorschlagen, wenn die Umwandlung heute nichts an den Werten ändert
            continue
        namen = sorted({(nach_eid.get(m) or {}).get("herkunft") or geraet_von[m] for m in ohne_z})
        out.append(_befund(ctx, "geraeteregel", "grau", [r["id"]], "→ Geräteregel",
                           f"Regel {r['id']}: in Geräteregel umwandeln ({len(geraete_l)} {'Gerät' if len(geraete_l) == 1 else 'Geräte'})",
                           [f"Die Liste nennt alle Entitäten von {', '.join(namen[:4])}{' …' if len(namen) > 4 else ''}.",
                            "Als Regel vom Typ geraet gilt sie auch für Entitäten, die das Gerät später bekommt, und bleibt bei "
                            "Umbenennungen gültig." + (f" Die {len(zl)} Zähler bleiben in einer eigenen entity-Regel (Geräteregeln treffen keine Zähler)." if zl else "")],
                           [v]))

    # 7. Event-Regel mit langer Liste genauer Namen → „*“
    for r in aktiv:
        if r["typ"] != "event" or len(r["muster"]) < MIN_EVENT_LISTE or any(_platzhalter(m) for m in r["muster"]):
            continue
        out.append(_befund(ctx, "ev_platzhalter", "grau", [r["id"]], "✱ Platzhalter", f"Regel {r['id']}: alle Event-Typen per *",
                           [f"{len(r['muster'])} Event-Typen einzeln aufgezählt; * erfasst auch alle übrigen und künftige",
                            "Genaue Namen in anderen Event-Regeln behalten ihren Vorrang (genauer Name vor Platzhalter)."],
                           [variante(f"{r['id']}: Muster *", {"setzen": [{**r, "muster": ["*"]}]}, ctx)]))

    # 7b. Regel setzt genau die Werte von HA:standard (Attribut-Standard eingerechnet) – nach dem Wechsel auf einen
    #     kurzen Standard bewirkt sie meist nichts mehr, erhöht aber Regelzahl und Pflege. Schutz und Event-Regeln ausgenommen.
    gleich_std = set()
    ha = nach_id.get(rg.HA_STANDARD_ID)
    if ha:
        pkd = ctx["pkd"]
        std = {"kurzzeit": ha.get("kurzzeit"), "attribute": ha.get("attribute") or bestand.get("attribut_standard") or rg.ATTR_STANDARD,
               "langzeit": ha.get("langzeit") or "unbegrenzt"}
        for r in aktiv:
            if r["typ"] in ("ha_standard", "schutz", "event", "verwaist") or r["id"] in wirkungslos or not any(r[a] for a in rg.WERTE):
                continue
            k_r = wirksam("kurzzeit", r["kurzzeit"] or std["kurzzeit"], pkd)
            k_s = wirksam("kurzzeit", std["kurzzeit"], pkd)
            if not all(wirksam(a, r[a], pkd, k_r) == wirksam(a, std[a], pkd, k_s) for a in rg.WERTE if r[a]):
                continue
            gleich_std.add(r["id"])
            v = variante(f"{r['id']} entfernen", {"entfernen": [r["id"]]}, ctx)
            out.append(_befund(ctx, "gleich_standard", "grau", [r["id"]], "= Standard", f"Regel {r['id']}: gleich dem Standard",
                               [f"setzt dieselben Werte wie HA:standard ({_wertetext(r)})",
                                "Entfernen ist wirkungsneutral – ihre Entitäten bekommen über den Standard dieselben Werte." if v["neutral"]
                                else "Achtung: Ohne sie gälte bei einigen Entitäten eine andere Regel (siehe Vorschau) – dann hebt sie diese "
                                     "bewusst auf den Standard und ist nicht überflüssig."], [v]))

    # 7c. Regel hält kürzer, als ohne sie gälte, spart aber kaum Platz – fällt sie weg, verlängert sich nur die
    #     Vorhaltung (nie rot). Maß: Mehrmenge im Dauerzustand (Bytes je Tag × zusätzliche Tage), unabhängig vom Prognosezeitraum.
    kaum = set()
    if kaum_mb:
        pkd, ziel = ctx["pkd"], int((pl.get("stand") or {}).get("ziel_tage") or ctx["pkd"])
        a_heute = rg.Aufloeser(bestand)
        for r in aktiv:
            if (r["typ"] in DYNAMISCH + ("ha_standard", "schutz", "event", "verwaist") or r["id"] in wirkungslos
                    or r["id"] in gleich_std or not gewinnt[r["id"]]):
                continue
            mehr = _mehrmenge(r, ctx, a_heute, rg.Aufloeser(_anwenden(bestand, {"entfernen": [r["id"]]})), pkd, ziel)
            if mehr is None or mehr <= 0 or mehr >= kaum_mb * 1e6:
                continue
            kaum.add(r["id"])
            v = variante(f"{r['id']} entfernen", {"entfernen": [r["id"]]}, ctx)
            out.append(_befund(ctx, "kaum_volumen", "grau", [r["id"]], "kaum Volumen", f"Regel {r['id']}: kürzer, aber kaum Volumen",
                               [f"bei Wegfall ≈ {_mb(mehr)} mehr in der Datenbank (Dauerzustand, Schwelle {kaum_mb} MB)",
                                "Ohne sie gälten für ihre Entitäten die längeren Werte der nächsten Regel bzw. des Standards – "
                                "es geht nichts verloren, die Daten bleiben nur länger."], [v], mehr_bytes=round(mehr)))

    # 8. überflüssig: ohne die Regel gälte überall dasselbe – auch ohne dynamische Regeln (vielschreiber, unbenutzt: ihre Treffer schwanken)
    ohne_viel = {**bestand, "regeln": [r for r in bestand["regeln"] if r["typ"] not in DYNAMISCH]}
    for r in aktiv:
        if (r["typ"] in DYNAMISCH + ("ha_standard", "schutz") or r["id"] in wirkungslos or r["id"] in gleich_std or r["id"] in kaum
                or not gewinnt[r["id"]]):
            continue
        v = variante(f"{r['id']} entfernen", {"entfernen": [r["id"]]}, ctx)
        if not v["neutral"]:
            continue
        d2 = diff(ohne_viel, _anwenden(ohne_viel, {"entfernen": [r["id"]]}), [r], ctx)
        if d2["anzahl"] or d2["events"]:
            continue
        out.append(_befund(ctx, "ueberfluessig", "grau", [r["id"]], "überflüssig", f"Regel {r['id']}: überflüssig",
                           [f"gewinnt bei {gewinnt[r['id']]}, aber ohne sie gälte dort dasselbe (über die nächste Regel bzw. den Standard)"], [v]))

    # 8b. Karte, Helfer oder Automation braucht mehr Verlauf, als die Regel hält. Ohne eigene Regel gilt der Standard, dann steht der Befund bei HA:standard
    je_regel = {}
    for rid, stellen in kartenbedarf.zu_kurz(karten, ents).items():
        je_regel.setdefault(rid if rid in nach_id else rg.HA_STANDARD_ID, []).extend(stellen)
    if stellen := je_regel.pop(rg.HA_STANDARD_ID, None):
        out.append(_verlauf_befund(ctx, stellen))
    for rid, stellen in je_regel.items():
        for art in BEDARF_TEXT:
            if teil := [s for s in stellen if s[0].art == art]:
                out.append(_bedarf_befund(ctx, rid, art, teil))

    # 9. meist überstimmt (nur Hinweis)
    for r in aktiv:
        g, u = gewinnt[r["id"]], ueberstimmt[r["id"]]
        if r["typ"] == "ha_standard" or r["id"] in wirkungslos or not g or u < UEBERSTIMMT_MIN or u < UEBERSTIMMT_FAKTOR * g:
            continue
        out.append(_befund(ctx, "ueberstimmt", "grau", [r["id"]], "meist überstimmt", f"Regel {r['id']}: meist überstimmt",
                           [f"gewinnt bei {g}, überstimmt bei {u}", f"Vorrang haben: {text_von(r['id'])}"]))

    out.sort(key=lambda b: (STUFE_RANG[b["stufe"]], min(pos.get(i, 999) for i in b["regeln"])))
    # Anzahl toter Muster über alle Regeln (auch passive) – so viele zeigt der Knopf „Tote Muster“ und die Sammelliste.
    # Ohne die umbenannten; die zählt umbenannt_gesamt (Knopf „Umbenannte Entitäten“)
    eintraege = [t["muster"] for lst in tote.finde(bestand, bz).values() for t in lst]
    umbenannt_gesamt = sum(1 for m in eintraege if umb.get(m))
    return {"befunde": out, "zusammenfassung": {**zusammenfassung(out, bestand), "tote_gesamt": len(eintraege) - umbenannt_gesamt,
                                                "umbenannt_gesamt": umbenannt_gesamt}}


def _mb(b):
    return f"{b / 1e6:.1f} MB".replace(".", ",") if b < 10e6 else f"{round(b / 1e6)} MB"


def _mehrmenge(r, ctx, a_heute, a_ohne, pkd, ziel):
    """Bytes, um die die DB im Dauerzustand größer wäre, wenn r wegfällt (Summe über die Entitäten, die r trifft).
    None, wenn ohne r irgendwo kürzer (r verlängert dann bewusst) oder unbegrenzt gälte (keine kleine Mehrmenge)."""
    summe = 0.0
    for e in _vorfilter(r, ctx["ents"]):
        if e.get("status") != "aktiv" or not e.get("rows_24h"):
            continue          # schreibt nicht (mehr) – im Dauerzustand ohne Zufluss
        x, y = a_heute.loese_e(e), a_ohne.loese_e(e)
        if r["id"] not in {x[a]["regel"] for a in rg.WERTE}:
            continue
        tx, _h = rg.wirksame_tage(x, pkd)
        ty, _h = rg.wirksame_tage(y, pkd)
        stat = bool(e.get("lts_rows") or e.get("kurz_rows"))
        teile = e.get("prognose_teile") or {}
        ap = min(tx["attribute"], ziel)
        attr_tag = (teile.get("attribute", 0) / ap if ap and teile.get("attribute")
                    else e["rows_24h"] * bytewerte.B_ATTR_FALLBACK * bytewerte.B_ATTR_FAKTOR)
        dk, da = ty["kurzzeit"] - tx["kurzzeit"], ty["attribute"] - tx["attribute"]
        if (ty["langzeit"] is None) != (tx["langzeit"] is None):
            if ty["langzeit"] is None:
                return None                       # ohne r unbegrenzt – keine kleine Mehrmenge
            return None                           # ohne r endlich statt unbegrenzt – r verlängert
        dl = 0 if ty["langzeit"] is None else ty["langzeit"] - tx["langzeit"]
        if min(dk, da, dl) < 0:
            return None
        summe += (dk * (e["rows_24h"] * bytewerte.B_STATE + (bytewerte.KURZ_PRO_TAG * bytewerte.B_KURZ if stat else 0))
                  + da * attr_tag + (dl * bytewerte.LTS_PRO_TAG * bytewerte.B_LTS if stat else 0))
    return summe


def zusammenfassung(liste, bestand):
    """Zähler je Stufe und Regeln/Muster, wenn alle nicht ausgeblendeten Vorschläge (erste Variante) übernommen würden –
    nacheinander, Vorschläge zu schon geänderten Regeln entfallen."""
    # tote Muster zählen für sich (magenta), nicht als Hinweis: umbenannte ebenso
    n = Counter(b["art"] if b["art"] in ("tot", "umbenannt") else b["stufe"] for b in liste if not b["ignoriert"])
    daten, beruehrt = bestand, set()
    for b in liste:
        # ohne Befunde, bei denen der Nutzer erst wählen muss (Vorrang) – dort gibt es keine Standard-Variante
        if b["ignoriert"] or not b["varianten"] or b.get("wahl_pflicht") or b["stufe"] == "grau" and b["art"] != "tot":
            continue
        a = b["varianten"][0]["aenderung"]
        ids = set(a.get("entfernen") or []) | {r["id"] for r in a.get("setzen") or []}
        if ids & beruehrt:
            continue
        beruehrt |= ids
        daten = _anwenden(daten, a)
    # Unwirksame/teilweise unwirksame Regeln ohne drohenden Datenverlust – färben die Berichtsampel gelb
    # Auch eine Überschneidung ohne Datenverlust (die hintere Regel ist dort unwirksam)
    unwirksam_gelb = sum(1 for b in liste if not b["ignoriert"] and b["art"] in ("wirkungslos", "vorrang", "ueberschneidung") and b["stufe"] == "gelb")
    # Umbenannte zählen weiter getrennt (der Statusbericht hat dafür einen eigenen Ampelgrund); umbenannt_rot für die Farbe
    umbenannt_rot = sum(1 for b in liste if not b["ignoriert"] and b["art"] == "umbenannt" and b["stufe"] == "rot")
    return {"rot": n["rot"], "unwirksam_gelb": unwirksam_gelb, "tot": n["tot"], "umbenannt": n["umbenannt"], "umbenannt_rot": umbenannt_rot,
            "gelb": n["gelb"], "grau": n["grau"], "ausgeblendet": sum(1 for b in liste if b["ignoriert"]),
            "vorher": _kennzahl(bestand["regeln"]), "nachher": _kennzahl(daten["regeln"])}


def berechne(pl, bestand, ignoriert, schluessel, live=None, umbenannt=None, kaum_mb=KAUM_VOLUMEN_MB, karten=()):
    """befunde() mit Zwischenspeicher je Stand (Analyse, Regeln, Ignorier-Liste, Live-Stand der Entitäten, Umbenennungen, Dashboard-Karten)."""
    if _CACHE["schl"] != schluessel:
        _CACHE.update(schl=schluessel, daten=befunde(pl, bestand, ignoriert, live, umbenannt, kaum_mb, karten))
    return _CACHE["daten"]


def finde(daten, vid):
    return next((b for b in daten["befunde"] if b["id"] == vid), None)


def ctx_fuer(pl, bestand):
    ents = pl.get("entitaeten", [])
    return {"bestand": bestand, "ents": ents, "events": pl.get("events", []), "ignoriert": set(),
            "pkd": int((pl.get("stand") or {}).get("purge_keep_days") or 3650), "ids": {e["entity_id"] for e in ents}}


def variante_fuer(pl, bestand, befund, nr=0, auswahl=None, name=None):
    """Variante eines Befunds; bei „zusammen“ für eine Teilauswahl (mindestens zwei Regeln) und mit eigenem Namen."""
    if befund["art"] == "zusammen" and (auswahl or name):
        ctx = ctx_fuer(pl, bestand)
        nach_id = {r["id"]: r for r in bestand["regeln"]}
        ids = [i for i in befund["regeln"] if not auswahl or i in auswahl]
        if len(ids) < 2:
            raise ValueError("Zum Zusammenlegen mindestens zwei Regeln wählen")
        return zusammenlegen_variante([nach_id[i] for i in ids], ctx, (name or "").strip() or None)
    if not befund["varianten"]:
        raise ValueError("Zu diesem Befund gibt es keine Änderung")
    return befund["varianten"][min(max(0, nr), len(befund["varianten"]) - 1)]


def anwenden(bestand, v):
    return _anwenden(bestand, v["aenderung"])
