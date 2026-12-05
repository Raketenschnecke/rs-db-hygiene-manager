"""Warnungen vor riskanten Regeln und Läufen (Punkt 54) – liest nur.

Gelöscht wird nie etwas Inkonsistentes, aber Daten können fehlen, die HA anderswo braucht:
  - Langzeit kurz oder „keine“ bei Zählern (total/total_increasing): Energie-Dashboard verliert Historie
  - Kurzzeit sehr kurz: Verlauf leer
  - Quellen von Helfern, die aus dem Verlauf rechnen (history_stats, statistics, filter, trend): falsche Werte
  - Event-Regeln mit breiten Platzhaltern: treffen auch System-Events
derivative, integration und utility_meter rechnen aus laufenden Änderungen und sind nicht betroffen.
"""
import fnmatch
import json
import os
import re
import time

import herkunft
import regeln as rg

KURZ_MIN_TAGE = 7
LANG_MIN_TAGE = 365
HELFER_PLATTFORMEN = ("history_stats", "statistics", "filter", "trend")
SYSTEM_EVENTS = ("homeassistant_", "component_loaded", "core_config_updated", "service_", "entity_registry_updated",
                 "device_registry_updated", "area_registry_updated", "floor_registry_updated", "label_registry_updated",
                 "category_registry_updated", "repairs_issue_registry_updated", "recorder_", "user_", "panels_updated",
                 "themes_updated", "lovelace_updated", "data_entry_flow_progressed", "config_entry_discovered",
                 "logbook_entry", "persistent_notifications_updated")
_CACHE = {"zeit": 0, "kontext": None}


def _json(pfad):
    try:
        with open(pfad, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def energie_quellen(config):
    """Alle statistic_ids, die das Energie-Dashboard nutzt (.storage/energy, Felder stat_*)."""
    ids = set()

    def sammle(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if k.startswith("stat_") and isinstance(v, str):
                    ids.add(v)
                else:
                    sammle(v)
        elif isinstance(o, list):
            for x in o:
                sammle(x)
    sammle(_json(os.path.join(config, ".storage", "energy")).get("data", {}))
    return ids


_YAML_PLATTFORM = re.compile(r"^(\s*)-?\s*platform:\s*(" + "|".join(HELFER_PLATTFORMEN) + r")\b", re.M)
_YAML_QUELLE = re.compile(r"^\s*(?:entity_id|source):\s*['\"]?([a-z0-9_]+\.[a-z0-9_]+)", re.M)


def helfer_quellen(config):
    """{entity_id: [„history_stats (UI: Name)“ bzw. „statistics (sensors.yaml)“, …]} – UI-Helfer und YAML."""
    out = {}
    for e in _json(os.path.join(config, ".storage", "core.config_entries")).get("data", {}).get("entries", []):
        if e.get("domain") in HELFER_PLATTFORMEN:
            o = e.get("options") or {}
            for q in (o.get("entity_id"), o.get("source")):
                for x in (q if isinstance(q, list) else [q]):
                    if isinstance(x, str) and "." in x:
                        out.setdefault(x, []).append(f"{e['domain']} (UI: {e.get('title') or o.get('name') or '?'})")
    for pfad in herkunft.yaml_dateien(config):
        try:
            with open(pfad, encoding="utf-8", errors="ignore") as f:
                text = f.read()
        except OSError:
            continue
        treffer = list(_YAML_PLATTFORM.finditer(text))
        for i, m in enumerate(treffer):
            block = text[m.end(): treffer[i + 1].start() if i + 1 < len(treffer) else m.end() + 1500]
            block = re.split(r"\n\s*-\s*platform:", block)[0]
            for q in _YAML_QUELLE.findall(block):
                out.setdefault(q, []).append(f"{m.group(2)} ({os.path.relpath(pfad, config)})")
    return out


def kontext(config="/homeassistant"):
    """Energie-Quellen und Helfer-Quellen, 5 min zwischengespeichert."""
    if not _CACHE["kontext"] or time.time() - _CACHE["zeit"] > 300:
        _CACHE.update(zeit=time.time(), kontext={"energie": energie_quellen(config), "helfer": helfer_quellen(config)})
    return _CACHE["kontext"]


def _tage(wert):
    if wert in (None, "", "global", "unbegrenzt", "wie_kurzzeit"):
        return None
    return 0 if wert == "keine" else rg.in_tagen(wert)


def _liste(xs, n=6):
    xs = sorted(xs)
    return ", ".join(xs[:n]) + (f" … (+{len(xs) - n})" if len(xs) > n else "")


def pruefe_regel(regel, pl, ktx):
    """Warnungen für eine (normalisierte) Regel gegen die Entitäten bzw. Events des Probelaufs."""
    w = []
    if regel["typ"] == "event":
        breit = [m for m in regel["muster"] if any(c in m for c in "*?[")]
        if breit:
            typen = [e["event_type"] for e in pl.get("events", []) if any(fnmatch.fnmatchcase(e["event_type"], m) for m in regel["muster"])]
            system = [t for t in typen if t.startswith(SYSTEM_EVENTS)]
            if len(typen) > 3 or system:
                w.append({"art": "event_breit", "text": f"Das Muster {', '.join(breit)} trifft {len(typen)} Event-Typen"
                          + (f", darunter System-Events ({_liste(system, 4)})" if system else "")
                          + ". Ihr Logbuch-Verlauf wird mit gekürzt.", "entitaeten": typen})
        return w
    allein = rg.Aufloeser({"standard": rg.STANDARD, "regeln": [{**regel, "aktiv": True}]})
    k, lz = _tage(regel.get("kurzzeit")), _tage(regel.get("langzeit"))
    kurz, zaehler, energie, helfer = [], [], [], {}
    for e in pl.get("entitaeten", []):
        x = allein.loese_e(e)
        if not any(x[a]["regel"] for a in rg.WERTE):
            continue
        eid = e["entity_id"]
        if k is not None and k < KURZ_MIN_TAGE and regel["typ"] != "verwaist" and x["kurzzeit"]["regel"]:
            kurz.append(eid)
        if lz is not None and lz < LANG_MIN_TAGE and x["langzeit"]["regel"] and (e.get("state_class") or "").startswith("total"):
            (energie if eid in ktx["energie"] else zaehler).append(eid)
        if eid in ktx["helfer"] and x["kurzzeit"]["regel"] and k is not None:
            helfer[eid] = ktx["helfer"][eid]
    if kurz:
        w.append({"art": "kurzzeit_kurz", "text": f"Kurzzeit unter {KURZ_MIN_TAGE} Tagen bei {len(kurz)} Entitäten ({_liste(kurz)}): "
                  "Verlaufsdiagramme zeigen danach nur noch wenige Tage.", "entitaeten": kurz})
    if energie:
        w.append({"art": "energie", "text": f"Langzeit {rg.anzeige(regel['langzeit'])} bei {len(energie)} Quellen des Energie-Dashboards "
                  f"({_liste(energie)}): Dort verschwindet die Historie vor dieser Grenze endgültig.", "entitaeten": energie})
    if zaehler:
        w.append({"art": "zaehler", "text": f"Langzeit {rg.anzeige(regel['langzeit'])} bei {len(zaehler)} Zählern (state_class total) "
                  f"({_liste(zaehler)}): Die Langzeit-Historie der Zähler geht vor dieser Grenze verloren.", "entitaeten": zaehler})
    # Punkt 111: Treffer, die eine Schutz-Regel ohnehin festhält – dort wirkt diese Regel nicht
    if regel["typ"] != "schutz":
        geschuetzt = {}
        for e in pl.get("entitaeten", []):
            if e.get("schutz") and e.get("schutz") != regel.get("id"):
                x = allein.loese_e(e)
                if any(x[a]["regel"] for a in rg.WERTE):
                    geschuetzt.setdefault(e["schutz"], []).append(e["entity_id"])
        for sid, ids in geschuetzt.items():
            w.append({"art": "schutz", "text": f"{len(ids)} Treffer sind durch die Schutz-Regel {sid} geschützt ({_liste(ids)}): "
                      "Dort wirkt diese Regel nicht – Kurzzeit global und Langzeit unbegrenzt bleiben.", "entitaeten": ids})
    if helfer:
        w.append({"art": "helfer", "text": f"{len(helfer)} Entitäten sind Quelle von Helfern, die aus dem Verlauf rechnen: "
                  + "; ".join(f"{eid} → {', '.join(h)}" for eid, h in list(helfer.items())[:4]) + (" …" if len(helfer) > 4 else "")
                  + ". Die Kurzzeit muss mindestens deren Zeitfenster abdecken (max_age, duration), sonst rechnen sie falsch.",
                  "entitaeten": list(helfer)})
    return w


def risiken_plan(p, pl, ktx):
    """Zusammenfassung „Risiken dieses Laufs“ für den Tab Löschen."""
    r = []
    sc = {e["entity_id"]: (e.get("state_class") or "") for e in pl.get("entitaeten", [])}
    im_lauf = [c for c in p.get("entitaeten", []) if c.get("keep_days")]
    kurz = [c["entity_id"] for c in im_lauf if c.get("kurzzeit_tage", 99) < KURZ_MIN_TAGE]
    if kurz:
        r.append({"text": f"{len(kurz)} Entitäten behalten weniger als {KURZ_MIN_TAGE} Tage Verlauf", "beispiele": kurz[:6], "anzahl": len(kurz)})
    helfer = [c["entity_id"] for c in im_lauf if c["entity_id"] in ktx["helfer"]]
    if helfer:
        r.append({"text": f"{len(helfer)} Entitäten sind Quelle von Helfern mit Verlauf (history_stats, statistics, filter, trend)",
                  "beispiele": helfer[:6], "anzahl": len(helfer)})
    b = [a for a in p.get("auftraege_b", []) if a.get("art_lauf") not in ("nächster Lauf", "übersprungen")]
    lts = [a for a in b if a["art"] == "lts" and sc.get(a["name"], "").startswith("total")]
    en = [a["name"] for a in lts if a["name"] in ktx["energie"]]
    if en:
        r.append({"text": f"{len(en)} Quellen des Energie-Dashboards verlieren Langzeit-Historie", "beispiele": en[:6], "anzahl": len(en), "schwer": True})
    rest = [a["name"] for a in lts if a["name"] not in ktx["energie"]]
    if rest:
        r.append({"text": f"{len(rest)} Zähler (state_class total) verlieren Langzeit-Historie", "beispiele": rest[:6], "anzahl": len(rest)})
    alle = [a["name"] for a in b if a["art"] == "lts" and a.get("alle")]
    if alle:
        r.append({"text": f"{len(alle)} Statistiken werden vollständig gelöscht (Langzeit „keine“)", "beispiele": alle[:6], "anzahl": len(alle)})
    sysev = [a["name"] for a in b if a["art"] == "events" and a["name"].startswith(SYSTEM_EVENTS)]
    if sysev:
        r.append({"text": f"{len(sysev)} System-Event-Typen werden gekürzt", "beispiele": sysev[:6], "anzahl": len(sysev)})
    aus = [c["entity_id"] for c in p.get("entitaeten", []) if c.get("ausnahme")]
    if aus:
        r.append({"text": f"{len(aus)} Entitäten überschreiten einmalig die Obergrenze (Ausnahme)", "beispiele": aus[:6], "anzahl": len(aus), "schwer": True})
    return r


def _tage_text(n, dativ=False):
    """7300 → „7.300 Tage (20 Jahre)“, 400 → „400 Tage“ (wie tageJahre in der GUI, nur ganze Jahre).

    dativ=True (nach „mit“, „nach“; Punkt 88): „7.300 Tagen (20 Jahren)“; Einzahl bleibt „1 Tag“ bzw. „1 Jahr“."""
    tage = "Tag" if n == 1 else ("Tagen" if dativ else "Tage")
    t = f"{n:,} {tage}".replace(",", ".")
    if n >= 365 and n % 365 == 0:
        j = n // 365
        t += f" ({j} {'Jahr' if j == 1 else ('Jahren' if dativ else 'Jahre')})"
    return t


PKD_MIN_EINRICHTUNG = 3650   # Punkt 133: mindestens 10 Jahre


def einrichtung_pruefung(recorder):
    """Punkt 133 (0.5.3): Ist der Recorder so eingerichtet, wie die App es voraussetzt?

    (1) Einträge: auto_purge und auto_repack auf false, purge_keep_days gesetzt; db_url darf fehlen (HA nimmt dann
    home-assistant_v2.db), wenn gesetzt, muss es SQLite auf home-assistant_v2.db sein (!secret wird nicht geprüft).
    (2) purge_keep_days mindestens 3650 Tage. Liefert eine Warnung {art: "einrichtung", …} oder None.
    Die GUI zeigt sie mit Link auf die FAQ „Erstinbetriebnahme“ (`hilfe`), sperrt aber nichts.
    """
    gesetzt = recorder.get("gesetzt") or []
    maengel = []
    if not recorder.get("block"):
        maengel.append("Abschnitt recorder: nicht gefunden (HA-Standard: alles nach 10 Tagen löschen)")
    else:
        for k in ("auto_purge", "auto_repack"):
            if k not in gesetzt:
                maengel.append(f"{k} fehlt (HA-Standard: an)")
            elif recorder.get(k):
                maengel.append(f"{k} ist an statt false")
        if "purge_keep_days" not in gesetzt:
            maengel.append("purge_keep_days fehlt (HA-Standard: 10 Tage)")
        url = recorder.get("db_url")
        if url and not url.startswith("!") and not (url.startswith("sqlite:") and url.endswith("/home-assistant_v2.db")):
            maengel.append(f"db_url zeigt nicht auf die SQLite-Datei home-assistant_v2.db ({url.split('://')[0]})")
    pkd = int(recorder.get("purge_keep_days") or 10)
    if pkd < PKD_MIN_EINRICHTUNG and ("purge_keep_days" in gesetzt):
        maengel.append(f"purge_keep_days {_tage_text(pkd)} statt mindestens {_tage_text(PKD_MIN_EINRICHTUNG)}")
    if not maengel:
        return None
    return {"art": "einrichtung", "titel": "Recorder nicht für die App eingerichtet:", "maengel": maengel,
            "text": " · ".join(maengel) + ".",
            "hilfe": "h-faq-erstinbetrieb", "hilfe_text": "Hilfe: Erstinbetriebnahme"}


def pkd_pruefung(recorder, option_pkd, regel_daten, beispiele=5):
    """Punkt 85: Ist purge_keep_days in der configuration.yaml kleiner als das, was die App erwartet?

    (a) App-Option purge_keep_days größer als der HA-Wert – ab 0.4.8 nur noch ein Hinweis, die Option wird dann ignoriert (Punkt 103), (b) aktive Regeln, deren Kurzzeit bzw. Vorhaltezeit (Events)
    länger ist als der HA-Wert. Die Langzeit ist nicht betroffen: HA löscht Langzeitstatistik nie selbst.
    Liefert eine Liste {art, titel, text}; leer = alles passt. Ab 0.4.4 (Punkt 89) steht der Titel getrennt vom Text,
    die GUI zeigt je Warnung ein eigenes Banner mit fettem Titel.
    """
    ha, auto = int(recorder["purge_keep_days"]), recorder.get("auto_purge", True)
    wann = ("automatisch (auto_purge ist an)" if auto
            else "bei jedem Aufruf von recorder.purge ohne keep_days (auto_purge ist aus)")
    out = []
    w = einrichtung_pruefung(recorder)
    if w:
        out.append(w)
    opt = int(option_pkd or 0)
    if opt > ha:
        # Punkt 103 (0.4.8): Die configuration.yaml hat Vorrang – ein größerer Wert in der App-Option wird ignoriert
        out.append({"art": "option", "ha": ha, "app": opt, "titel": "purge_keep_days:", "text":
                    f"Die App-Option purge_keep_days ({_tage_text(opt)}) ist größer als der Wert in der configuration.yaml "
                    f"({_tage_text(ha)}) und wird ignoriert – die configuration.yaml hat Vorrang, die App rechnet mit {_tage_text(ha, True)}. "
                    "So verschwindet der Hinweis: die App-Option auf 0 stellen (oder auf einen kleineren Wert, wenn die App bewusst "
                    "kürzer rechnen soll)."})
    zu_lang = []
    std = (regel_daten.get("standard") or {}).get("kurzzeit")
    if rg.in_tagen(std) and rg.in_tagen(std) > ha:
        zu_lang.append(("Standard", f"Kurzzeit {rg.anzeige(std)}", rg.in_tagen(std)))
    for r in regel_daten.get("regeln", []):
        t = rg.in_tagen(r.get("kurzzeit"))
        if r.get("aktiv", True) and t and t > ha:
            art = "Vorhaltezeit (Events)" if r["typ"] == "event" else "Kurzzeit"
            zu_lang.append((f"{r['id']}" + (f" {r['name']}" if r.get("name") and r["name"] != r["id"] else ""),
                            f"{art} {rg.anzeige(r['kurzzeit'])}", t))
    if zu_lang:
        zu_lang.sort(key=lambda x: -x[2])
        n, groesste = len(zu_lang), zu_lang[0][2]
        liste = "; ".join(f"{name} ({was})" for name, was, _t in zu_lang[:beispiele]) + (f" und {n - beispiele} weitere" if n > beispiele else "")
        out.append({"art": "regeln", "ha": ha, "anzahl": n, "groesste": groesste, "titel": "Regeln länger als purge_keep_days:", "text":
                    f"{n} aktive {'Regel will' if n == 1 else 'Regeln wollen'} länger aufbewahren, als HA es tut (purge_keep_days "
                    f"{_tage_text(ha)} in der configuration.yaml): {liste}. HA löscht diese Daten trotzdem nach {_tage_text(ha, True)} – {wann}. "
                    f"So verschwindet die Warnung: purge_keep_days in der configuration.yaml auf mindestens {groesste} setzen, "
                    "„ha core check“ ausführen und HA neu starten – oder die genannten Regeln auf höchstens "
                    f"{_tage_text(ha)} kürzen."})
    return out


# Punkt 419 (0.7.1b30): Vorlauf bis zur ersten Löschung durch eine Löschgrenze
VORLAUF_GELB_TAGE = 60       # Entscheidung Andreas 03.12.2026: gelb ab 60 Tagen Vorlauf, rot ab 14 Tagen (fest, keine Option)
VORLAUF_ROT_TAGE = 14
# Punkt 461 (0.7.3b1): Eine Quittung „ha_standard:<art>:<grenze>“ ist die Bestätigung dieser Grenze (Dialog HA-Standard beim Kürzen
# oder „Verstanden“ im Banner) – gekoppelt an die Grenze, ändert sie sich, gilt sie nicht mehr. Bestätigt: kein Dauer-Rot mehr,
# solange noch ältere Daten liegen nur ein grauer Hinweis (Übergang bis zum ersten Löschlauf), danach nichts.
UEBERGANG_TOLERANZ_TAGE = 2  # Analyse vom Vortag und Löschlauf um Mitternacht: so viele Tage jenseits der Grenze gelten noch als eingeschwungen
NEU_BEISPIELE = 8            # Punkt 461 D: so viele Bündel im Text der Warnung „neue Entitäten“
_NEU_ID = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")


def _lokaler_tag(ts):
    """Lokaler Kalendertag (Tage seit 1.1.1970, Ortszeit) – wie analyse.lokaler_tag und probelauf.heute_lokal."""
    return int((ts + time.localtime(ts).tm_gmtoff) // 86400)


def _datum_tag(tag):
    """Lokaler Kalendertag → „01.12.2026“."""
    return time.strftime("%d.%m.%Y", time.gmtime(tag * 86400))


def _aelteste(werte):
    werte = [w for w in werte if w is not None]
    return min(werte) if werte else None


def bestaetigung(quittiert, art, grenze):
    """Punkt 477 (0.7.3b3): Zeitpunkt der Bestätigung, die für die Grenze von HA:standard gilt (art kurzzeit oder langzeit),
    sonst None. Maßgeblich ist nur die zuletzt bestätigte Grenze dieser Art (main.vorlauf_quittieren verwirft ältere; liegen aus
    früheren Versionen noch mehrere vor, zählt die jüngste). Sie deckt auch jede längere Grenze ab: länger halten löscht weniger,
    als schon bestätigt ist – eine Warnung wäre ein Fehlalarm."""
    praefix = ":".join(("ha_standard", art, ""))
    letzte = None
    for schl, zeit in (quittiert or {}).items():
        if not isinstance(schl, str) or not schl.startswith(praefix) or isinstance(zeit, bool) or not isinstance(zeit, (int, float)):
            continue
        try:
            g = int(schl[len(praefix):])
        except ValueError:
            continue
        if letzte is None or zeit > letzte[1]:
            letzte = (g, zeit)
    return letzte[1] if letzte is not None and int(grenze) >= letzte[0] else None


def vorlauf_pruefung(recorder, pl, regel_daten, quittiert=None, jetzt=None):
    """Punkt 419 (0.7.1b30): Warnt, bevor eine Löschgrenze zum ersten Mal Daten trifft, die heute in der DB liegen.

    Quelle „pkd“: purge_keep_days aus der configuration.yaml – HA löscht danach States, Events und 5-Min-Statistik, bei
    auto_purge jede Nacht (04:12), sonst bei jedem recorder.purge ohne keep_days (z. B. Repack-Automation). Ältester
    Datensatz = ältester Tag über States, 5-Min-Statistik (aller Entitäten, auch verwaister) und Events des Probelaufs.
    Langzeitstatistik löscht HA nie selbst.
    Quelle „ha_standard“: die aktive Regel HA:standard – die App löscht danach. Kurzzeit nur, wenn sie kürzer als
    purge_keep_days ist (sonst löscht die App nicht, Quelle pkd greift); betroffen sind nur Entitäten und Event-Typen, deren
    wirksamer Wert aus HA:standard stammt (ohne geschützte). Langzeit getrennt, wenn HA:standard eine Langzeit-Dauer hat.
    Der App-Standard (Kurzzeit ohne Regel) löscht nie und zählt nicht.

    Vorlauf = Grenze − Alter des ältesten betroffenen Tages. ≤ 0: Die Grenze ist erreicht (HA bzw. die App löscht laufend,
    bei auto_purge aus erst beim nächsten Purge). Gelb ab VORLAUF_GELB_TAGE, rot ab VORLAUF_ROT_TAGE.
    quittiert: {schlüssel: Zeitpunkt} – „Quelle:Art:Grenze“; quittierte Warnungen bleiben in der Liste (Feld quittiert), die
    GUI blendet sie aus, der Bericht wertet sie nicht für die Ampel. Ändert sich die Grenze, gilt die Quittung nicht mehr –
    außer bei HA:standard (Punkt 477): Dort gilt die zuletzt bestätigte Grenze je Art auch für jede längere (bestaetigung()).
    Liefert eine Liste {art: "vorlauf", quelle, wert, stufe, tage, grenze, aeltester_tag, anzahl, schluessel, quittiert, titel,
    text, tabelle}; leer = keine Grenze in Sicht oder kein Probelauf.
    tabelle (Punkt 420): Spaltenfilter und Sortierspalte für den Knopf „Betroffene Entitäten“ (Tabelle Entitäten), älteste zuerst:
    nur Entitäten, deren erster Datensatz in den nächsten VORLAUF_GELB_TAGE die Grenze erreicht (Punkt 424 auch für HA:standard –
    Kurzzeit- bzw. Langzeit-Regel HA:standard plus Datum kz_first_ts bzw. lts_first_ts; purge_keep_days nur Datum kz_first_ts).
    anzahl bleibt die Zahl aller Entitäten/Event-Typen unter der Regel (Umfang der Regel); anzahl_fenster (Punkt 426, nur HA:standard)
    = davon im Warnzeitraum (Kurzzeit: Entitäten und Event-Typen, Langzeit: Entitäten), im Text als „davon n in den nächsten 60 Tagen“.
    """
    if not isinstance(pl, dict) or not pl.get("entitaeten") and not pl.get("events"):
        return []
    quittiert = quittiert if isinstance(quittiert, dict) else {}
    jetzt = time.time() if jetzt is None else jetzt
    heute = _lokaler_tag(jetzt)
    ents = [e for e in pl.get("entitaeten") or [] if isinstance(e, dict)]
    evs = [v for v in pl.get("events") or [] if isinstance(v, dict)]
    out = []

    def tag_von(ts):
        try:
            return _lokaler_tag(float(ts))
        except (TypeError, ValueError, OverflowError, OSError):
            return None

    def warnung(quelle, wert, grenze, aeltester, anzahl, titel_bald, text_bald, titel_da, text_da, tabelle=None, fenster=None):
        if grenze is None or aeltester is None:
            return
        tage = aeltester + int(grenze) - heute
        if tage > VORLAUF_GELB_TAGE:
            return
        schl = f"{quelle}:{wert}:{int(grenze)}"
        da = tage <= 0
        # Punkt 477 (0.7.3b3): bei HA:standard gilt nur die zuletzt bestätigte Grenze, sie deckt auch jede längere ab
        best = bestaetigung(quittiert, wert, grenze) if quelle == "ha_standard" else None
        w = {"art": "vorlauf", "quelle": quelle, "wert": wert, "stufe": "rot" if tage <= VORLAUF_ROT_TAGE else "gelb",
             "tage": tage, "grenze": int(grenze), "aeltester_tag": aeltester, "anzahl": anzahl, "anzahl_fenster": fenster, "schluessel": schl,
             "quittiert": best is not None if quelle == "ha_standard" else schl in quittiert,
             "titel": titel_da if da else titel_bald, "text": text_da if da else text_bald, "tabelle": tabelle}
        if best is not None:
            # Punkt 461: bestätigte Grenze – nie gelb/rot. Punkt 479 (0.7.3b4, Andreas 05.12.2026 „sonst Blindflug“): vor der ersten
            # Löschung (Vorlauf 1–60 Tage) ein grauer Hinweis mit dem Datum, auch nach jeder Änderung; eingeschwungen keiner, im
            # Übergang (Daten über die Grenze hinaus noch da) der graue Übergangshinweis. Ausblenden über die Quittung
            # info_schluessel – sie hängt an der Grenze, nach jeder Änderung erscheint der Hinweis wieder.
            if -UEBERGANG_TOLERANZ_TAGE < tage <= 0:
                return
            zeit = best
            am = _datum_tag(_lokaler_tag(float(zeit))) if isinstance(zeit, (int, float)) else "–"
            info = ":".join(("ha_standard_info", wert, str(int(grenze))))
            if tage > 0:
                if wert == "langzeit":
                    text = (f"In {_tage_text(tage, True)} (am {_datum_tag(heute + tage)}) löscht die App erstmals Langzeitstatistik nach der "
                            f"Regel HA:standard (Langzeit {_tage_text(int(grenze))}, ältester betroffener Datensatz vom {_datum_tag(aeltester)}). "
                            f"Grenze bestätigt am {am}.")
                else:
                    text = (f"In {_tage_text(tage, True)} (am {_datum_tag(heute + tage)}) löscht die App erstmals Daten nach der "
                            f"Regel HA:standard (Kurzzeit {_tage_text(int(grenze))}, ältester betroffener Datensatz vom {_datum_tag(aeltester)}). "
                            f"Grenze bestätigt am {am}.")
                w.update(stufe="grau", bestaetigt=True, bestaetigt_zeit=zeit, titel="Regel HA:standard (bestätigt), erste Löschung:",
                         text=text, info_schluessel=info, ausgeblendet=info in quittiert)
                out.append(w)
                return
            if wert == "langzeit":
                text = (f"Der nächste Löschlauf entfernt Langzeitstatistik älter als {_tage_text(int(grenze))} nach der Regel HA:standard "
                        f"(ältester betroffener Datensatz vom {_datum_tag(aeltester)}). Grenze bestätigt am {am}; "
                        "danach verschwindet der Hinweis von selbst.")
            else:
                text = (f"Der nächste Löschlauf entfernt Daten älter als {_tage_text(int(grenze))} nach der Regel HA:standard "
                        f"(ältester betroffener Datensatz vom {_datum_tag(aeltester)}). Grenze bestätigt am {am}; "
                        "danach verschwindet der Hinweis von selbst.")
            w.update(stufe="grau", bestaetigt=True, bestaetigt_zeit=zeit, titel="Regel HA:standard (bestätigt):", text=text,
                     info_schluessel=info, ausgeblendet=info in quittiert)
        out.append(w)

    # Quelle pkd: HA selbst
    pkd = int(recorder.get("purge_keep_days") or 10)
    auto = recorder.get("auto_purge", True)
    alt_tag = _aelteste([tag_von(e.get("st_first_ts")) for e in ents] + [tag_von(e.get("kurz_first_ts")) for e in ents]
                        + [v.get("erster_tag") for v in evs if isinstance(v.get("erster_tag"), int)])
    if alt_tag is not None:
        n = alt_tag + pkd - heute
        wann = ("jede Nacht um 04:12 (auto_purge ist an)" if auto
                else "bei jedem Aufruf von recorder.purge ohne keep_days, auch beim Repack (auto_purge ist aus)")
        da = (f"HA löscht laufend Daten älter als {_tage_text(pkd)} (purge_keep_days in der configuration.yaml) – {wann}. "
              "Wer ältere Daten behalten will: purge_keep_days in der configuration.yaml erhöhen." if auto else
              f"In der DB liegen Daten älter als purge_keep_days ({_tage_text(pkd)}, ältester Datensatz vom {_datum_tag(alt_tag)}). "
              f"Der nächste Aufruf von recorder.purge ohne keep_days (auch beim Repack) löscht sie – {wann}. "
              "Wer diese Daten behalten will: purge_keep_days in der configuration.yaml erhöhen.")
        warnung("pkd", "kurzzeit", pkd, alt_tag, None,
                "Löschgrenze von HA erreicht bald alte Daten:",
                f"In {_tage_text(max(n, 1), True)} löscht HA erstmals Daten: purge_keep_days {_tage_text(pkd)} in der configuration.yaml, "
                f"ältester Datensatz vom {_datum_tag(alt_tag)}. HA löscht dann {wann}. Wer die Daten behalten will: purge_keep_days "
                "in der configuration.yaml erhöhen, „ha core check“ ausführen und HA neu starten.",
                "Löschgrenze von HA erreicht:",
                da,
                # Punkt 420: Entitäten, deren älteste Kurzzeitdaten in den nächsten VORLAUF_GELB_TAGE die Grenze erreichen
                {"filter": {"kz_first_ts": "<" + _datum_tag(heute - pkd + VORLAUF_GELB_TAGE + 1)}, "sort": "kz_first_ts"})

    # Quelle ha_standard: die App nach der Regel HA:standard
    std = next((r for r in (regel_daten or {}).get("regeln", []) if isinstance(r, dict) and r.get("id") == rg.HA_STANDARD_ID), None)
    if std and std.get("aktiv"):
        pkd_pl = int(((pl.get("stand") or {}).get("purge_keep_days")) or pkd)
        kz = [e for e in ents if not e.get("schutz")
              and ((e.get("werte") or {}).get("kurzzeit") or {}).get("regel") == rg.HA_STANDARD_ID]
        ev_std = [v for v in evs if v.get("regel") == rg.HA_STANDARD_ID]
        k = rg.in_tagen(std.get("kurzzeit"))
        if k is not None and k < pkd_pl and (kz or ev_std):
            alt_k = _aelteste([tag_von(e.get("kz_first_ts")) for e in kz]
                              + [v.get("erster_tag") for v in ev_std if isinstance(v.get("erster_tag"), int)])
            n = (alt_k + k - heute) if alt_k is not None else None
            anz = len(kz) + len(ev_std)
            # Punkt 426: davon im Warnzeitraum (erster Datensatz erreicht die Grenze in den nächsten VORLAUF_GELB_TAGE), wie der Tabellenfilter
            tage_k = [tag_von(e.get("kz_first_ts")) for e in kz] + [v.get("erster_tag") for v in ev_std]
            fen_k = sum(1 for t in tage_k if isinstance(t, int) and t + k - heute <= VORLAUF_GELB_TAGE)
            if k > VORLAUF_GELB_TAGE:
                bald = (f"In {_tage_text(max(n or 1, 1), True)} löscht die App erstmals Daten nach der Regel HA:standard (Kurzzeit "
                        f"{rg.anzeige(std.get('kurzzeit'))}): ältester betroffener Datensatz vom {_datum_tag(alt_k or heute)}, "
                        f"{anz} Entitäten und Event-Typen ohne eigene Regel, davon {fen_k} in den nächsten {VORLAUF_GELB_TAGE} Tagen betroffen. "
                        "Wer die Daten behalten will: eine eigene Regel anlegen, "
                        "die Kurzzeit von HA:standard verlängern oder HA:standard deaktivieren.")
                da_t = (f"Die App löscht nach der Regel HA:standard laufend Daten älter als {rg.anzeige(std.get('kurzzeit'))} "
                        f"(Kurzzeit, {anz} Entitäten und Event-Typen ohne eigene Regel, davon {fen_k} in den nächsten {VORLAUF_GELB_TAGE} Tagen betroffen). "
                        "Wer ältere Daten behalten will: eine eigene "
                        "Regel anlegen, die Kurzzeit von HA:standard verlängern oder HA:standard deaktivieren.")
            else:   # Punkt 461: Grenze bis VORLAUF_GELB_TAGE – dann liegen immer alle im Warnzeitraum, die Zählung sagt nichts
                bald = (f"In {_tage_text(max(n or 1, 1), True)} löscht die App erstmals Daten nach der Regel HA:standard (Kurzzeit "
                        f"{rg.anzeige(std.get('kurzzeit'))}): ältester betroffener Datensatz vom {_datum_tag(alt_k or heute)}, "
                        f"{anz} Entitäten und Event-Typen ohne eigene Regel. "
                        "Wer die Daten behalten will: eine eigene Regel anlegen, "
                        "die Kurzzeit von HA:standard verlängern oder HA:standard deaktivieren.")
                da_t = (f"Die App löscht nach der Regel HA:standard laufend Daten älter als {rg.anzeige(std.get('kurzzeit'))} "
                        f"(Kurzzeit, {anz} Entitäten und Event-Typen ohne eigene Regel). "
                        "Wer ältere Daten behalten will: eine eigene "
                        "Regel anlegen, die Kurzzeit von HA:standard verlängern oder HA:standard deaktivieren.")
            warnung("ha_standard", "kurzzeit", k, alt_k, anz,
                    "Regel HA:standard erreicht bald alte Daten:", bald,
                    "Regel HA:standard löscht:", da_t,
                    # Punkt 420; Punkt 424: nur Entitäten, deren älteste Kurzzeitdaten in den nächsten VORLAUF_GELB_TAGE die Grenze erreichen
                    {"filter": {"kurzzeit": "regel:" + rg.HA_STANDARD_ID,
                                "kz_first_ts": "<" + _datum_tag(heute - k + VORLAUF_GELB_TAGE + 1)}, "sort": "kz_first_ts"}, fen_k)
        lz = rg.in_tagen(std.get("langzeit"))
        if lz is not None:
            lt = [e for e in ents if not e.get("schutz") and e.get("lts_first_ts")
                  and ((e.get("werte") or {}).get("langzeit") or {}).get("regel") == rg.HA_STANDARD_ID
                  and ((e.get("werte") or {}).get("langzeit") or {}).get("tage") is not None]
            if lt:
                alt_l = _aelteste([tag_von(e.get("lts_first_ts")) for e in lt])
                n = (alt_l + lz - heute) if alt_l is not None else None
                fen_l = sum(1 for e in lt if isinstance(tag_von(e.get("lts_first_ts")), int)
                            and tag_von(e.get("lts_first_ts")) + lz - heute <= VORLAUF_GELB_TAGE)     # Punkt 426
                if lz > VORLAUF_GELB_TAGE:
                    bald = (f"In {_tage_text(max(n or 1, 1), True)} löscht die App erstmals Langzeitstatistik nach der Regel HA:standard "
                            f"(Langzeit {rg.anzeige(std.get('langzeit'))}): ältester betroffener Datensatz vom {_datum_tag(alt_l or heute)}, "
                            f"{len(lt)} Entitäten ohne eigene Regel, davon {fen_l} in den nächsten {VORLAUF_GELB_TAGE} Tagen betroffen. "
                            "Wer die Daten behalten will: eine eigene Regel anlegen, "
                            "die Langzeit von HA:standard verlängern oder HA:standard deaktivieren.")
                    da_t = (f"Die App löscht nach der Regel HA:standard laufend Langzeitstatistik älter als {rg.anzeige(std.get('langzeit'))} "
                            f"({len(lt)} Entitäten ohne eigene Regel, davon {fen_l} in den nächsten {VORLAUF_GELB_TAGE} Tagen betroffen). "
                            "Wer ältere Daten behalten will: eine eigene Regel anlegen, "
                            "die Langzeit von HA:standard verlängern oder HA:standard deaktivieren.")
                else:   # Punkt 461: wie Kurzzeit
                    bald = (f"In {_tage_text(max(n or 1, 1), True)} löscht die App erstmals Langzeitstatistik nach der Regel HA:standard "
                            f"(Langzeit {rg.anzeige(std.get('langzeit'))}): ältester betroffener Datensatz vom {_datum_tag(alt_l or heute)}, "
                            f"{len(lt)} Entitäten ohne eigene Regel. "
                            "Wer die Daten behalten will: eine eigene Regel anlegen, "
                            "die Langzeit von HA:standard verlängern oder HA:standard deaktivieren.")
                    da_t = (f"Die App löscht nach der Regel HA:standard laufend Langzeitstatistik älter als {rg.anzeige(std.get('langzeit'))} "
                            f"({len(lt)} Entitäten ohne eigene Regel). "
                            "Wer ältere Daten behalten will: eine eigene Regel anlegen, "
                            "die Langzeit von HA:standard verlängern oder HA:standard deaktivieren.")
                warnung("ha_standard", "langzeit", lz, alt_l, len(lt),
                        "Regel HA:standard erreicht bald alte Langzeitstatistik:", bald,
                        "Regel HA:standard löscht Langzeitstatistik:", da_t,
                        # Punkt 420; Punkt 424: nur Entitäten im Warnzeitraum (wie Kurzzeit)
                        {"filter": {"langzeit": "regel:" + rg.HA_STANDARD_ID,
                                    "lts_first_ts": "<" + _datum_tag(heute - lz + VORLAUF_GELB_TAGE + 1)}, "sort": "lts_first_ts"}, fen_l)
        # Punkt 461 D: Neuzugänge nach der Bestätigung der Kurzzeit-Grenze, gebündelt nach Gerät (ersatzweise Integration)
        if k is not None and k < pkd_pl:
            neu = neuzugaenge(kz, k, quittiert, heute, tag_von)
            if neu:
                out.append(neu)
    out.sort(key=lambda w: w["tage"])
    return out


def neu_schluessel(art, ident, grenze):
    """Punkt 461 D: Quittung „Standard passt“ je Bündel – gilt bis zur nächsten Änderung der Kurzzeit von HA:standard."""
    return ":".join(("ha_standard", "neu", art, ident, str(int(grenze))))


def neuzugaenge(kz, k, quittiert, heute, tag_von):
    """Punkt 461 D: Entitäten, deren erster Datensatz nach der Bestätigung der Kurzzeit-Grenze k liegt und deren Kurzzeit von
    HA:standard kommt (kz: schon ohne Schutz), gebündelt nach Gerät bzw. Integration. Ohne Bestätigung None (dann meldet die
    Warnung zur Grenze selbst alle). Quittierte Bündel („Standard passt“) und verwaiste/deaktivierte Entitäten zählen nicht.
    Liefert eine Warnung (gelb, nie rot) mit Feld buendel [{schluessel, art, id, name, anzahl, erster_tag, frist_tag}] oder None."""
    zeit = bestaetigung(quittiert, "kurzzeit", k)       # Punkt 477: auch eine Verlängerung nach der Bestätigung
    if not isinstance(zeit, (int, float)):
        return None
    stichtag = _lokaler_tag(float(zeit))
    buendel = {}
    for e in kz:
        if e.get("status") != "aktiv":
            continue
        try:            # 0.7.3b2: nach Zeitpunkt der Bestätigung, nicht nach Tag – sonst fehlen Neuzugänge vom selben Tag
            ts = float(e.get("kz_first_ts"))
        except (TypeError, ValueError):
            continue
        t = tag_von(ts)
        if t is None or ts <= float(zeit):
            continue
        if e.get("device_id") and _NEU_ID.match(str(e["device_id"])):
            art, ident = "geraet", str(e["device_id"])
            name = e.get("herkunft") if e.get("herkunft_art") == "geraet" and e.get("herkunft") else ident
        else:
            ident = str(e.get("plattform") or e.get("domain") or (e.get("entity_id") or "").split(".")[0] or "unbekannt")
            if not _NEU_ID.match(ident):
                continue
            art, name = "integration", ident
        schl = neu_schluessel(art, ident, k)
        if schl in quittiert:
            continue
        b = buendel.setdefault(schl, {"schluessel": schl, "art": art, "id": ident, "name": name, "anzahl": 0, "erster_tag": t})
        b["anzahl"] += 1
        b["erster_tag"] = min(b["erster_tag"], t)
    if not buendel:
        return None
    liste = sorted(buendel.values(), key=lambda b: (b["erster_tag"], (b["name"] or "").lower()))
    for b in liste:
        b["frist_tag"] = b["erster_tag"] + int(k)
    n_ent = sum(b["anzahl"] for b in liste)
    frist = liste[0]["frist_tag"]
    n_g = sum(1 for b in liste if b["art"] == "geraet")
    wer = ", ".join(f"{b['name']} ({b['anzahl']})" for b in liste[:NEU_BEISPIELE]) + (" …" if len(liste) > NEU_BEISPIELE else "")
    return {"art": "vorlauf", "quelle": "ha_standard", "wert": "neu", "stufe": "gelb", "tage": frist - heute, "grenze": int(k),
            "aeltester_tag": liste[0]["erster_tag"], "anzahl": n_ent, "anzahl_fenster": None,
            "schluessel": ":".join(("ha_standard", "neu", str(int(k)))), "quittiert": False, "buendel": liste,
            "anzahl_geraete": n_g, "anzahl_integrationen": len(liste) - n_g, "stichtag": stichtag,
            "titel": "Neue Entitäten fallen auf HA:standard:",
            "text": (f"Seit der Bestätigung am {_datum_tag(stichtag)} sind {n_ent} Entitäten aus {len(liste)} Geräten bzw. Integrationen "
                     f"neu hinzugekommen, für die die Kurzzeit von HA:standard ({_tage_text(int(k))}) gilt – erste Löschung am "
                     f"{_datum_tag(frist)}: {wer}. Je Gerät eine Geräteregel anlegen oder „Standard passt“ wählen (Knopf „Neue Entitäten“)."
                     if frist > heute else
                     f"Seit der Bestätigung am {_datum_tag(stichtag)} sind {n_ent} Entitäten aus {len(liste)} Geräten bzw. Integrationen "
                     f"neu hinzugekommen, für die die Kurzzeit von HA:standard ({_tage_text(int(k))}) gilt – die App löscht ihre Daten "
                     f"bereits: {wer}. Je Gerät eine Geräteregel anlegen oder „Standard passt“ wählen (Knopf „Neue Entitäten“)."),
            "tabelle": {"filter": {"kurzzeit": "regel:" + rg.HA_STANDARD_ID, "kz_first_ts": ">" + _datum_tag(stichtag)},
                        "sort": "kz_first_ts"}}
