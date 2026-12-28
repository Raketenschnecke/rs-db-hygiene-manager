"""Warnungen vor riskanten Regeln und Läufen – liest nur.

Gelöscht wird nie etwas Inkonsistentes, aber Daten können fehlen, die HA anderswo braucht:
  - Langzeit kurz oder „keine“ bei Zählern (total/total_increasing): Energie-Dashboard verliert Historie
  - Kurzzeit sehr kurz: Verlauf leer
  - Quellen von Helfern, die aus dem Verlauf rechnen (history_stats, statistics, filter): falsche Werte
  - Event-Regeln mit breiten Platzhaltern: treffen auch System-Events
derivative, integration, trend und utility_meter rechnen aus laufenden Änderungen und sind nicht betroffen.
"""
import datetime
import fnmatch
import os
import re
import time

import herkunft
import regeln as rg

KURZ_MIN_TAGE = 7
LANG_MIN_TAGE = 365
HELFER_PLATTFORMEN = ("history_stats", "statistics", "filter")
SYSTEM_EVENTS = ("homeassistant_", "component_loaded", "core_config_updated", "service_", "entity_registry_updated",
                 "device_registry_updated", "area_registry_updated", "floor_registry_updated", "label_registry_updated",
                 "category_registry_updated", "repairs_issue_registry_updated", "recorder_", "user_", "panels_updated",
                 "themes_updated", "lovelace_updated", "data_entry_flow_progressed", "config_entry_discovered",
                 "logbook_entry", "persistent_notifications_updated")
_CACHE = {"zeit": 0, "kontext": None}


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
    sammle(herkunft.json_lesen(os.path.join(config, ".storage", "energy")).get("data", {}))
    return ids


_YAML_PLATTFORM = re.compile(r"^(\s*)-?\s*platform:\s*(" + "|".join(HELFER_PLATTFORMEN) + r")\b", re.M)
_YAML_QUELLE = re.compile(r"^\s*(?:entity_id|source):\s*['\"]?([a-z0-9_]+\.[a-z0-9_]+)", re.M)


def helfer_quellen(config):
    """{entity_id: [„history_stats (UI: Name)“ bzw. „statistics (sensors.yaml)“, …]} – UI-Helfer und YAML."""
    out = {}
    for e in herkunft.json_lesen(os.path.join(config, ".storage", "core.config_entries")).get("data", {}).get("entries", []):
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
    # Treffer, die eine Schutz-Regel ohnehin festhält – dort wirkt diese Regel nicht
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
        r.append({"text": f"{len(helfer)} Entitäten sind Quelle von Helfern mit Verlauf (history_stats, statistics, filter)",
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

    dativ=True (nach „mit“, „nach“): „7.300 Tagen (20 Jahren)“; Einzahl bleibt „1 Tag“ bzw. „1 Jahr“."""
    tage = "Tag" if n == 1 else ("Tagen" if dativ else "Tage")
    t = f"{n:,} {tage}".replace(",", ".")
    if n >= 365 and n % 365 == 0:
        j = n // 365
        t += f" ({j} {'Jahr' if j == 1 else ('Jahren' if dativ else 'Jahre')})"
    return t


PKD_MIN_EINRICHTUNG = 3650   # Mindestens 10 Jahre


def einrichtung_pruefung(recorder):
    """Ist der Recorder so eingerichtet, wie die App es voraussetzt?

    (1) Einträge: auto_purge und auto_repack auf false, purge_keep_days gesetzt; db_url darf fehlen (HA nimmt dann
    home-assistant_v2.db), wenn gesetzt, muss es SQLite auf home-assistant_v2.db sein (!secret wird nicht geprüft).
    (2) purge_keep_days mindestens 3650 Tage. Liefert eine Warnung {art: "einrichtung", …} oder None.
    Die GUI zeigt sie mit Link auf die FAQ „Erstinbetriebnahme“ (`hilfe`), sperrt aber nichts.
    """
    gesetzt = recorder.get("gesetzt") or []
    maengel = []
    if not recorder.get("block"):
        maengel.append("Abschnitt recorder: weder in configuration.yaml noch in Packages gefunden (HA-Standard: alles nach 10 Tagen löschen)")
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
    quelle = recorder.get("quelle")
    if quelle and quelle != "configuration.yaml":
        maengel.insert(0, f"Gelesen aus {quelle}")
    return {"art": "einrichtung", "titel": "Recorder nicht für die App eingerichtet:", "maengel": maengel,
            "text": " · ".join(maengel) + ".",
            "hilfe": "h-faq-erstinbetrieb", "hilfe_text": "Hilfe: Erstinbetriebnahme"}


def pkd_pruefung(recorder, option_pkd, regel_daten, beispiele=5):
    """Ist purge_keep_days in der configuration.yaml kleiner als das, was die App erwartet?

    (a) App-Option purge_keep_days größer als der HA-Wert – nur noch ein Hinweis, die Option wird dann ignoriert, (b) aktive Regeln, deren Kurzzeit bzw. Vorhaltezeit (Events)
    länger ist als der HA-Wert. Die Langzeit ist nicht betroffen: HA löscht Langzeitstatistik nie selbst.
    Liefert eine Liste {art, titel, text}; leer = alles passt. Steht der Titel getrennt vom Text,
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
        # Die configuration.yaml hat Vorrang – ein größerer Wert in der App-Option wird ignoriert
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


# Vorlauf bis zur ersten Löschung durch eine Löschgrenze
# Gelb ab 14, rot ab 7 Tagen Vorlauf (ein bzw. zwei Berichtsintervalle),
# für purge_keep_days und HA:standard gleich (fest, keine Option)
VORLAUF_GELB_TAGE = 14
VORLAUF_ROT_TAGE = 7
# Eine Quittung „Quelle:Art:Grenze“ („Verstanden“ im Banner, bei HA:standard auch „Kürzen bestätigen“ im Dialog) blendet
# die Warnung aus, bis sich die Grenze ändert (main verwirft die Quittungen von HA:standard bei jeder Änderung der Regel) oder
# ein Kandidat in eine Stufe kommt, in der er am Tag der Quittung noch nicht war (neu im Fenster oder gelb → rot).
NEU_BEISPIELE = 8            # So viele Bündel im Text der Warnung „neue Entitäten“
_NEU_ID = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
LISTE_PRAEFIX = "vorlauf:"   # f_liste=vorlauf:<Schlüssel der Warnung> filtert die Tabelle Entitäten auf die Entitäten der Warnung


def _lokaler_tag(ts):
    """Lokaler Kalendertag (Tage seit 1.1.1970, Ortszeit) – wie analyse.lokaler_tag und probelauf.heute_lokal."""
    return int((ts + time.localtime(ts).tm_gmtoff) // 86400)


def _datum_tag(tag):
    """Lokaler Kalendertag → „01.12.2026“."""
    return time.strftime("%d.%m.%Y", time.gmtime(tag * 86400))


def _aelteste(werte):
    werte = [w for w in werte if w is not None]
    return min(werte) if werte else None


def quittiert_fuer(quittiert, schl, ab_tag):
    """Gilt die Quittung schl für die Warnung? Ja, wenn vorhanden und nicht vor ab_tag (lokaler Kalendertag) gesetzt.
    ab_tag = der Tag, ab dem die Warnung so aussieht wie heute (alle Kandidaten in ihrer heutigen Stufe), None = keine Grenze."""
    zeit = (quittiert or {}).get(schl)
    if zeit is None or isinstance(zeit, bool):
        return False
    if ab_tag is None or not isinstance(zeit, (int, float)):
        return True
    return _lokaler_tag(float(zeit)) >= ab_tag


def _stufe_ab(tage, heute):
    """Erster Tag, an dem ein Kandidat mit Vorlauf tage in seiner heutigen Stufe war (rot ab 7, gelb ab 14 Tagen vor der Löschung)."""
    return heute + tage - (VORLAUF_ROT_TAGE if tage <= VORLAUF_ROT_TAGE else VORLAUF_GELB_TAGE)


def _zahl_text(n: int) -> str:
    return f"{n:,}".replace(",", ".")


def _menge_text(entitaeten: int, event_typen: int = 0) -> str:
    """„27 Entitäten“, „1 Event-Typ“ oder „27 Entitäten und 2 Event-Typen“."""
    teile = []
    if entitaeten or not event_typen:
        teile.append(f"{_zahl_text(entitaeten)} {'Entität' if entitaeten == 1 else 'Entitäten'}")
    if event_typen:
        teile.append(f"{_zahl_text(event_typen)} {'Event-Typ' if event_typen == 1 else 'Event-Typen'}")
    return " und ".join(teile)


def _text_ha_standard(kand: list[tuple[int, str | None]], heute: int, grenze: int, dauer: str, umfang: str, langzeit: bool = False) -> str:
    """Text der Vorlauf-Warnung zu HA:standard: wie viele Entitäten als Nächstes erstmals gelöscht werden, seit wann sie Daten
    haben, wie viele es im ganzen Warnfenster sind und für wie viele die Regel gilt (umfang). Die Kandidaten wechseln täglich
    (jeden Tag andere Neuzugänge), daher Anzahl und Datum statt „erstmals nach der Regel“ – sonst wirkt der gleichbleibende
    Vorlauf wie ein Fehler. Ganze Sätze je Fall, weil das Wörterbuch der Oberfläche ganze Texte übersetzt."""
    n = kand[0][0]
    erste = [ident for t, ident in kand if t == n]
    ev_erste, ev_alle = erste.count(None), sum(1 for _t, ident in kand if ident is None)
    x, seit = _menge_text(len(erste) - ev_erste, ev_erste), _datum_tag(heute + n - int(grenze))
    gesamt = _menge_text(len(kand) - ev_alle, ev_alle) if ev_alle else _zahl_text(len(kand))
    if langzeit and n == 1:
        return (f"Morgen erste Löschung der Langzeitstatistik für {x} (Daten seit {seit}), in den nächsten {VORLAUF_GELB_TAGE} Tagen für "
                f"insgesamt {gesamt}. HA:standard (Langzeit {dauer}) gilt für {umfang}. Wer die Daten behalten will: eine eigene Regel "
                "anlegen, die Langzeit von HA:standard verlängern oder HA:standard deaktivieren.")
    if langzeit:
        return (f"In {_tage_text(n, True)} erste Löschung der Langzeitstatistik für {x} (Daten seit {seit}), in den nächsten "
                f"{VORLAUF_GELB_TAGE} Tagen für insgesamt {gesamt}. HA:standard (Langzeit {dauer}) gilt für {umfang}. Wer die Daten "
                "behalten will: eine eigene Regel anlegen, die Langzeit von HA:standard verlängern oder HA:standard deaktivieren.")
    if n == 1:
        return (f"Morgen erste Löschung für {x} (Daten seit {seit}), in den nächsten {VORLAUF_GELB_TAGE} Tagen für insgesamt {gesamt}. "
                f"HA:standard (Kurzzeit {dauer}) gilt für {umfang}. Wer die Daten behalten will: eine eigene Regel anlegen, "
                "die Kurzzeit von HA:standard verlängern oder HA:standard deaktivieren.")
    return (f"In {_tage_text(n, True)} erste Löschung für {x} (Daten seit {seit}), in den nächsten {VORLAUF_GELB_TAGE} Tagen für insgesamt "
            f"{gesamt}. HA:standard (Kurzzeit {dauer}) gilt für {umfang}. Wer die Daten behalten will: eine eigene Regel anlegen, "
            "die Kurzzeit von HA:standard verlängern oder HA:standard deaktivieren.")


def _im_fenster(kandidaten: list[tuple[int | None, str | None]]) -> list[tuple[int, str | None]]:
    """Kandidaten (Vorlauf in Tagen, entity_id; None = Event-Typ) im Warnfenster, aufsteigend nach Vorlauf: erste Löschung in
    1 bis VORLAUF_GELB_TAGE Tagen. ≤ 0 = die Grenze löscht schon Daten dieser Entität bzw. dieses Event-Typs, dafür warnt die
    App nicht mehr."""
    return sorted(((t, ident) for t, ident in kandidaten if isinstance(t, int) and 1 <= t <= VORLAUF_GELB_TAGE),
                  key=lambda k: k[0])


def _tabelle(schluessel: str, ids: list[str], sort: str) -> dict | None:
    """Knopf „Betroffene Entitäten“: Filter auf genau die gezählten Entitäten (main löst den Schlüssel auf). Ein Datumsfilter
    auf den ältesten Datensatz reicht nicht: Bei Entitäten, deren Daten schon gelöscht werden, rückt er nach und fällt in
    denselben Zeitraum. Event-Typen stehen nicht in der Tabelle; ohne Entität gibt es keinen Knopf."""
    return {"filter": {"liste": LISTE_PRAEFIX + schluessel}, "sort": sort} if ids else None


def erstellt_aus_registry(pfad):
    """{entity_id: Zeitpunkt} aus created_at der Entity-Registry; nicht lesbar → {}.
    Einträge aus der Zeit vor created_at führt HA mit 1970-01-01 – sie gelten damit als alt."""
    out = {}
    eintraege = herkunft.json_lesen(pfad).get("data", {}).get("entities", [])
    for e in eintraege if isinstance(eintraege, list) else []:
        if not isinstance(e, dict) or not isinstance(e.get("entity_id"), str) or not isinstance(e.get("created_at"), str):
            continue
        try:
            out[e["entity_id"]] = datetime.datetime.fromisoformat(e["created_at"]).timestamp()
        except (ValueError, OverflowError, OSError):
            continue
    return out


def _erster_ts(ts, erstellt_ts, alt_tag, grenze, heute):
    """Geschätzter erster Datensatz einer Entität für die Grenze; None = die Grenze löscht ihre Daten schon.
    ts ist der älteste Datensatz, der heute in der DB liegt. Schreibt eine Entität nur selten, rückt er nach jeder Löschung
    vor – allein genommen erschiene sie dann immer wieder als neu. Löscht die Grenze schon (ältester Datensatz alt_tag
    liegt mindestens grenze Tage zurück), zählt daher die Entstehung laut Registry: Wer vor alt_tag entstand, dessen
    Daten werden schon gelöscht. Ohne Registry-Eintrag bleibt nur ts."""
    try:
        ts = float(ts)
    except (TypeError, ValueError):
        return None
    if erstellt_ts is None or alt_tag + int(grenze) > heute:
        return ts
    if _lokaler_tag(erstellt_ts) < alt_tag:
        return None
    return min(float(erstellt_ts), ts)


def bestaetigung(quittiert, art, grenze):
    """Zeitpunkt der Quittung zur Grenze von HA:standard (art kurzzeit oder langzeit), sonst None.
    Maßgeblich ist nur die zuletzt quittierte Grenze dieser Art (main.vorlauf_quittieren verwirft ältere; liegen aus früheren
    Versionen noch mehrere vor, zählt die jüngste). Die Quittung gilt nur für genau diese Grenze – eine Verlängerung ist eine
    Änderung und bringt die Warnung zurück."""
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
    return letzte[1] if letzte is not None and int(grenze) == letzte[0] else None


def vorlauf_pruefung(recorder, pl, regel_daten, quittiert=None, jetzt=None, erstellt=None):
    """Warnt, bevor eine Löschgrenze zum ersten Mal Daten einer Entität bzw. eines Event-Typs trifft.

    Quelle „pkd“: purge_keep_days aus der configuration.yaml – HA löscht danach States, Events und 5-Min-Statistik, bei
    auto_purge jede Nacht (04:12), sonst bei jedem recorder.purge ohne keep_days (z. B. Repack-Automation). Erster Datensatz
    je Entität = ältester Tag über States und 5-Min-Statistik, je Event-Typ der erste Tag des Probelaufs.
    Langzeitstatistik löscht HA nie selbst.
    Quelle „ha_standard“: die aktive Regel HA:standard – die App löscht danach. Kurzzeit nur, wenn sie kürzer als
    purge_keep_days ist (sonst löscht die App nicht, Quelle pkd greift); betroffen sind nur Entitäten und Event-Typen, deren
    wirksamer Wert aus HA:standard stammt (ohne geschützte). Langzeit getrennt, wenn HA:standard eine Langzeit-Dauer hat.
    Der App-Standard (Kurzzeit ohne Regel) löscht nie und zählt nicht.

    Kandidaten sind Entitäten bzw. Event-Typen, deren erste Löschung 1 bis VORLAUF_GELB_TAGE Tage entfernt ist. Wird für sie
    schon gelöscht (Vorlauf ≤ 0), fallen sie heraus; ohne Kandidaten gibt es für die Grenze keine Warnung. Läuft die Löschung
    einer Grenze schon, zählt für Entitäten die Entstehung laut Registry (erstellt, _erster_ts); Event-Typen haben keine
    und zählen dann nicht mehr. Stufe, Vorlauf und Datum kommen vom frühesten Kandidaten: gelb ab VORLAUF_GELB_TAGE, rot ab
    VORLAUF_ROT_TAGE.
    quittiert: {schlüssel: Zeitpunkt} – „Quelle:Art:Grenze“; quittierte Warnungen bleiben in der Liste (Feld quittiert), die
    GUI blendet sie aus, der Bericht wertet sie nicht für die Ampel. Die Quittung gilt, solange jeder Kandidat am Tag der
    Quittung schon in seiner heutigen Stufe war; ändert sich die Grenze, gilt sie nicht mehr.
    erstellt: {entity_id: Zeitpunkt} aus der Registry (erstellt_aus_registry), None = unbekannt.
    Liefert eine Liste {art: "vorlauf", quelle, wert, stufe, tage, grenze, aeltester_tag, anzahl, anzahl_fenster, anzahl_erster_tag, schluessel,
    quittiert, titel, text, ids, tabelle}; leer = keine erste Löschung in Sicht oder kein Probelauf.
    anzahl = Zahl aller Entitäten/Event-Typen unter der Regel (Umfang der Regel, nur HA:standard), anzahl_fenster = Kandidaten,
    anzahl_erster_tag = Kandidaten mit dem kürzesten Vorlauf (ihre erste Löschung steht als Nächstes an).
    ids = die Entitäten unter den Kandidaten, tabelle = Filter und Sortierspalte für den Knopf „Betroffene Entitäten“ (_tabelle).
    """
    if not isinstance(pl, dict) or not pl.get("entitaeten") and not pl.get("events"):
        return []
    quittiert = quittiert if isinstance(quittiert, dict) else {}
    erstellt = erstellt if isinstance(erstellt, dict) else {}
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

    def vorlauf_ent(e, ts, alt, grenze):
        """Vorlauf bis zur ersten Löschung der Entität (Tage) oder None; ts = ihr ältester Datensatz in der DB."""
        est = _erster_ts(ts, erstellt.get(e.get("entity_id")), alt, grenze, heute)
        t = tag_von(est) if est is not None else None
        return None if t is None else t + int(grenze) - heute

    def vorlauf_events(liste, alt, grenze):
        # Event-Typen haben keinen Entstehungszeitpunkt: Läuft die Löschung schon, ist ein neuer Typ nicht von einem seltenen zu unterscheiden
        if alt + int(grenze) <= heute:
            return []
        return [(v["erster_tag"] + int(grenze) - heute, None) for v in liste if isinstance(v.get("erster_tag"), int)]

    def warnung(quelle, wert, grenze, kand, anzahl, titel, text, sort):
        schl = f"{quelle}:{wert}:{int(grenze)}"
        tage = [t for t, _ident in kand]
        ids = [ident for _t, ident in kand if ident is not None]
        n = tage[0]
        out.append({"art": "vorlauf", "quelle": quelle, "wert": wert, "stufe": "rot" if n <= VORLAUF_ROT_TAGE else "gelb",
                    "tage": n, "grenze": int(grenze), "aeltester_tag": heute + n - int(grenze), "anzahl": anzahl,
                    "anzahl_fenster": len(kand), "anzahl_erster_tag": tage.count(n), "schluessel": schl,
                    "quittiert": quittiert_fuer(quittiert, schl, max(_stufe_ab(t, heute) for t in tage)),
                    "titel": titel, "text": text, "ids": ids, "tabelle": _tabelle(schl, ids, sort)})

    # Quelle pkd: HA selbst
    pkd = int(recorder.get("purge_keep_days") or 10)
    auto = recorder.get("auto_purge", True)
    # Ältester Datensatz je Entität für pkd: States und 5-Min-Statistik
    pkd_ts = [_aelteste([x for x in (e.get("st_first_ts"), e.get("kurz_first_ts")) if isinstance(x, (int, float))]) for e in ents]
    alt_tag = _aelteste([tag_von(ts) for ts in pkd_ts]
                        + [v.get("erster_tag") for v in evs if isinstance(v.get("erster_tag"), int)])
    if alt_tag is not None:
        kand = _im_fenster([(vorlauf_ent(e, ts, alt_tag, pkd), e.get("entity_id")) for e, ts in zip(ents, pkd_ts)] + vorlauf_events(evs, alt_tag, pkd))
        if kand:
            wann = ("jede Nacht um 04:12 (auto_purge ist an)" if auto
                    else "bei jedem Aufruf von recorder.purge ohne keep_days, auch beim Repack (auto_purge ist aus)")
            warnung("pkd", "kurzzeit", pkd, kand, None, "Löschgrenze von HA erreicht bald alte Daten:",
                    f"In {_tage_text(kand[0][0], True)} löscht HA erstmals Daten: purge_keep_days {_tage_text(pkd)} in der configuration.yaml, "
                    f"erster betroffener Datensatz vom {_datum_tag(heute + kand[0][0] - pkd)}, {len(kand)} Entitäten bzw. Event-Typen "
                    f"in den nächsten {VORLAUF_GELB_TAGE} Tagen. HA löscht dann {wann}. Wer die Daten behalten will: purge_keep_days "
                    "in der configuration.yaml erhöhen, „ha core check“ ausführen und HA neu starten.",
                    "kz_first_ts")


    # Quelle ha_standard: die App nach der Regel HA:standard
    std = next((r for r in (regel_daten or {}).get("regeln", []) if isinstance(r, dict) and r.get("id") == rg.HA_STANDARD_ID), None)
    if std and std.get("aktiv"):
        pkd_pl = int(((pl.get("stand") or {}).get("purge_keep_days")) or pkd)
        kz = [e for e in ents if not e.get("schutz")
              and ((e.get("werte") or {}).get("kurzzeit") or {}).get("regel") == rg.HA_STANDARD_ID]
        ev_std = [v for v in evs if v.get("regel") == rg.HA_STANDARD_ID]
        k = rg.in_tagen(std.get("kurzzeit"))
        alt_k = None
        if k is not None and k < pkd_pl and (kz or ev_std):
            alt_k = _aelteste([tag_von(e.get("kz_first_ts")) for e in kz]
                              + [v.get("erster_tag") for v in ev_std if isinstance(v.get("erster_tag"), int)])
        if alt_k is not None:
            anz = len(kz) + len(ev_std)
            # Neue Entitäten nach der Bestätigung dieser Grenze meldet neuzugaenge je Gerät – hier nicht doppelt
            bestaetigt = bestaetigung(quittiert, "kurzzeit", k)
            tage_k = []
            for e in kz:
                if isinstance(bestaetigt, (int, float)) and e.get("status") == "aktiv":
                    est = _erster_ts(e.get("kz_first_ts"), erstellt.get(e.get("entity_id")), alt_k, k, heute)
                    if est is not None and est > float(bestaetigt):
                        continue
                tage_k.append((vorlauf_ent(e, e.get("kz_first_ts"), alt_k, k), e.get("entity_id")))
            kand = _im_fenster(tage_k + vorlauf_events(ev_std, alt_k, k))
            if kand:
                warnung("ha_standard", "kurzzeit", k, kand, anz, "Regel HA:standard erreicht bald alte Daten:",
                        _text_ha_standard(kand, heute, k, rg.anzeige(std.get("kurzzeit")), _menge_text(len(kz), len(ev_std))),
                        "kz_first_ts")
        lz = rg.in_tagen(std.get("langzeit"))
        if lz is not None:
            lt = [e for e in ents if not e.get("schutz") and e.get("lts_first_ts")
                  and ((e.get("werte") or {}).get("langzeit") or {}).get("regel") == rg.HA_STANDARD_ID
                  and ((e.get("werte") or {}).get("langzeit") or {}).get("tage") is not None]
            alt_l = _aelteste([tag_von(e.get("lts_first_ts")) for e in lt])
            kand = _im_fenster([(vorlauf_ent(e, e.get("lts_first_ts"), alt_l, lz), e.get("entity_id")) for e in lt]) if alt_l is not None else []
            if kand:
                warnung("ha_standard", "langzeit", lz, kand, len(lt), "Regel HA:standard erreicht bald alte Langzeitstatistik:",
                        _text_ha_standard(kand, heute, lz, rg.anzeige(std.get("langzeit")), _menge_text(len(lt)), True),
                        "lts_first_ts")
        # Neuzugänge nach der Bestätigung der Kurzzeit-Grenze, gebündelt nach Gerät (ersatzweise Integration)
        if alt_k is not None:
            neu = neuzugaenge(kz, k, quittiert, heute, tag_von, erstellt, alt_k)
            if neu:
                out.append(neu)
    out.sort(key=lambda w: w["tage"])
    return out


def neu_schluessel(art, ident, grenze):
    """Quittung „Standard passt“ je Bündel – gilt bis zur nächsten Änderung der Kurzzeit von HA:standard."""
    return ":".join(("ha_standard", "neu", art, ident, str(int(grenze))))


def neuzugaenge(kz, k, quittiert, heute, tag_von, erstellt=None, alt_k=None):
    """Entitäten, deren erster Datensatz nach der Bestätigung der Kurzzeit-Grenze k liegt und deren Kurzzeit von
    HA:standard kommt (kz: schon ohne Schutz), gebündelt nach Gerät bzw. Integration. Ohne Bestätigung None (dann meldet die
    Warnung zur Grenze selbst alle). Quittierte Bündel („Standard passt“) und verwaiste/deaktivierte Entitäten zählen nicht.
    Nur Entitäten vor ihrer ersten Löschung (in 1 bis VORLAUF_GELB_TAGE Tagen), rot ab VORLAUF_ROT_TAGE; ein „Standard passt“
    aus der gelben Zeit gilt nicht für Rot. Erster Datensatz wie in vorlauf_pruefung (_erster_ts, alt_k = ältester Tag der Grenze).
    Liefert eine Warnung mit den Feldern ids und buendel [{schluessel, art, id, name, anzahl, erster_tag, frist_tag}] oder None."""
    zeit = bestaetigung(quittiert, "kurzzeit", k)       # Quittung genau dieser Grenze
    if not isinstance(zeit, (int, float)):
        return None
    erstellt = erstellt if isinstance(erstellt, dict) else {}
    stichtag = _lokaler_tag(float(zeit))
    buendel = {}
    ids = []
    for e in kz:
        if e.get("status") != "aktiv":
            continue
        # nach Zeitpunkt der Bestätigung, nicht nach Tag – sonst fehlen Neuzugänge vom selben Tag
        if alt_k is None:
            try:
                ts = float(e.get("kz_first_ts"))
            except (TypeError, ValueError):
                continue
        else:
            ts = _erster_ts(e.get("kz_first_ts"), erstellt.get(e.get("entity_id")), alt_k, k, heute)
            if ts is None:
                continue
        t = tag_von(ts)
        if t is None or ts <= float(zeit) or not 1 <= t + int(k) - heute <= VORLAUF_GELB_TAGE:     # Nur vor der ersten Löschung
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
        if quittiert_fuer(quittiert, schl, t + int(k) - VORLAUF_ROT_TAGE if t + int(k) - heute <= VORLAUF_ROT_TAGE else None):
            continue
        b = buendel.setdefault(schl, {"schluessel": schl, "art": art, "id": ident, "name": name, "anzahl": 0, "erster_tag": t})
        b["anzahl"] += 1
        ids.append(e.get("entity_id"))
        b["erster_tag"] = min(b["erster_tag"], t)
    if not buendel:
        return None
    liste = sorted(buendel.values(), key=lambda b: (b["erster_tag"], (b["name"] or "").lower()))
    for b in liste:
        b["frist_tag"] = b["erster_tag"] + int(k)
    n_ent = sum(b["anzahl"] for b in liste)
    frist = liste[0]["frist_tag"]
    n_g = sum(1 for b in liste if b["art"] == "geraet")
    schl_neu = ":".join(("ha_standard", "neu", str(int(k))))
    wer = ", ".join(f"{b['name']} ({b['anzahl']})" for b in liste[:NEU_BEISPIELE]) + (" …" if len(liste) > NEU_BEISPIELE else "")
    return {"art": "vorlauf", "quelle": "ha_standard", "wert": "neu", "stufe": "rot" if frist - heute <= VORLAUF_ROT_TAGE else "gelb",
            "tage": frist - heute, "grenze": int(k),
            "aeltester_tag": liste[0]["erster_tag"], "anzahl": n_ent, "anzahl_fenster": None,
            "schluessel": schl_neu, "quittiert": False, "buendel": liste,
            "anzahl_geraete": n_g, "anzahl_integrationen": len(liste) - n_g, "stichtag": stichtag,
            "titel": "Neue Entitäten fallen auf HA:standard:",
            "text": (f"Seit der Bestätigung am {_datum_tag(stichtag)} sind {n_ent} Entitäten aus {len(liste)} Geräten bzw. Integrationen "
                     f"neu hinzugekommen, für die die Kurzzeit von HA:standard ({_tage_text(int(k))}) gilt – erste Löschung am "
                     f"{_datum_tag(frist)}: {wer}. Je Gerät eine Geräteregel anlegen oder „Standard passt“ wählen (Knopf „Neue Entitäten“)."),
            "ids": ids, "tabelle": _tabelle(schl_neu, ids, "kz_first_ts")}
