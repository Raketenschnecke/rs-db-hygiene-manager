"""Vergleich, Vorschau und Übernahme fehlender Stunden – mit kleinen Datenbanken im Aufbau des Recorders, ohne Home Assistant."""
import json
import sqlite3

import pytest

import db_pruefung
import loeschen
import wiederherstellung as wh

H = wh.STUNDE
JETZT = 1_700_000_000 // H * H + 600
T0 = JETZT // H * H - 100 * H


def _db(pfad, reihen, alt=False):
    """reihen: {statistic_id: (Einheit, Mittelwertart, Zähler, {Stunde: Mittel})}, Stunde zählt ab T0. alt = Aufbau vor mean_type."""
    con = sqlite3.connect(pfad)
    art, gewicht = ("has_mean", "") if alt else ("mean_type", ", mean_weight FLOAT")
    con.executescript(f"""CREATE TABLE statistics_meta (id INTEGER PRIMARY KEY, statistic_id TEXT, source TEXT, unit_of_measurement TEXT, has_sum INT, {art} INT);
        CREATE TABLE statistics (id INTEGER PRIMARY KEY, metadata_id INT, start_ts FLOAT, mean FLOAT, min FLOAT, max FLOAT{gewicht});""")
    for i, (sid, (einheit, mittel, zaehler, werte)) in enumerate(reihen.items(), 1):
        con.execute("INSERT INTO statistics_meta VALUES (?, ?, 'recorder', ?, ?, ?)", (i, sid, einheit, zaehler, mittel))
        con.executemany("INSERT INTO statistics (metadata_id, start_ts, mean, min, max) VALUES (?, ?, ?, ?, ?)",
                        [(i, T0 + h * H, w, *((None, None) if w is None else (w - 1, w + 1))) for h, w in werte.items()])
    con.commit()
    return con


def _reihe(stunden, wert=20.0, einheit="°C", art=1, zaehler=0):
    return einheit, art, zaehler, {h: wert for h in stunden}


HA = {"deaktiviert": False, "zustand": "20.5", "state_class": "measurement", "einheit": "°C"}


def _vergleiche(q, z, paar=None, ha=HA, grenze=None, klassen=None):
    return wh.vergleiche(q, z, paar or {"ziel": "sensor.neu", "quelle": "sensor.alt"}, ha, grenze, klassen or {}, JETZT)


def test_nur_fehlende_stunden(tmp_path):
    con = _db(tmp_path / "a.db", {"sensor.alt": _reihe(range(50)), "sensor.neu": _reihe(range(40, 90))})
    erg = _vergleiche(con, con)
    assert (erg["sperre"], erg["fehlend"], erg["parallel"], erg["von"], erg["bis"]) == (None, 40, 10, T0, T0 + 39 * H)
    eng = _vergleiche(con, con, {"ziel": "sensor.neu", "quelle": "sensor.alt", "von": T0 + 5 * H, "bis": T0 + 9 * H})
    assert (eng["fehlend"], eng["von"], eng["bis"]) == (5, T0 + 5 * H, T0 + 9 * H)


def test_die_letzten_beiden_stunden_bleiben_ha(tmp_path):
    con = _db(tmp_path / "a.db", {"sensor.alt": _reihe(range(101)), "sensor.neu": _reihe(range(10))})
    assert _vergleiche(con, con)["bis"] == T0 + 98 * H


def test_stunden_vor_der_regelgrenze_bleiben_weg(tmp_path):
    con = _db(tmp_path / "a.db", {"sensor.alt": _reihe(range(50)), "sensor.neu": _reihe(range(50, 90))})
    erg = _vergleiche(con, con, grenze=T0 + 30 * H)
    assert (erg["sperre"], erg["fehlend"], erg["zu_alt"], erg["von"]) == (None, 20, 30, T0 + 30 * H)
    alles = _vergleiche(con, con, grenze=T0 + 60 * H)
    assert alles["zu_alt"] == 50 and "älter, als die Regel" in alles["sperre"]


@pytest.mark.parametrize(("quelle", "ziel", "ziel_da", "text"), [
    (_reihe(range(9)), _reihe(range(20, 30)), False, "gibt es in Home Assistant nicht"),
    (None, _reihe(range(20, 30)), True, "kommt in der Importquelle nicht vor"),
    (_reihe([]), _reihe(range(20, 30)), True, "hat aber keine Stundenwerte"),
    (_reihe(range(9), art=0), _reihe(range(20, 30)), True, "ohne Mittelwerte"),
    (_reihe(range(9)), _reihe(range(20, 30), art=0), True, "ohne Mittelwerte"),
    (_reihe(range(99, 101)), _reihe(range(20, 30)), True, "nur Werte der letzten beiden Stunden"),
    (("°C", 1, 0, {3: None}), _reihe(range(20, 30)), True, "keine Mittelwerte, die sich"),
    (_reihe(range(9), art=0, zaehler=1), _reihe(range(20, 30)), True, "Zähler"),
    (_reihe(range(9)), _reihe(range(20, 30), art=0, zaehler=1), True, "Zähler"),
    (_reihe(range(9), art=2), _reihe(range(20, 30)), True, "Winkel wie die Windrichtung"),
    (_reihe(range(9), art=2), _reihe(range(20, 30), art=2), True, "Winkel wie die Windrichtung"),
    (_reihe(range(9), einheit="°F"), _reihe(range(20, 30)), True, "Importquelle °F, Ziel °C"),
    (_reihe(range(9), einheit=None), _reihe(range(20, 30)), True, "Importquelle ohne, Ziel °C"),
    (_reihe(range(9)), _reihe(range(30)), True, "Es fehlt nichts"),
])
def test_sperren(tmp_path, quelle, ziel, ziel_da, text):
    con = _db(tmp_path / "a.db", {k: v for k, v in (("sensor.alt", quelle), ("sensor.neu", ziel)) if v})
    erg = _vergleiche(con, con, ha=HA if ziel_da else None)
    assert text in erg["sperre"] and erg["fehlend"] == 0
    assert bool(erg.get("vollstaendig")) == (text == "Es fehlt nichts")


def test_mikro_zeichen_gilt_als_gleich():
    assert wh.einheit_gleich("\u00b5g/m³", "\u03bcg/m³") and wh.einheit_gleich(None, "") and not wh.einheit_gleich("W", "kW")


def test_geraeteklasse_nur_warnung(tmp_path):
    con = _db(tmp_path / "a.db", {"sensor.alt": _reihe(range(9), einheit="%"), "sensor.neu": _reihe(range(20, 30), einheit="%")})
    erg = _vergleiche(con, con, klassen={"sensor.alt": "humidity", "sensor.neu": "battery"})
    assert erg["sperre"] is None and erg["klassen"] == ["humidity", "battery"]
    assert _vergleiche(con, con, klassen={"sensor.alt": "humidity"})["klassen"] is None


def test_aelterer_aufbau_im_backup(tmp_path):
    _db(tmp_path / "q.db", {"sensor.alt": _reihe(range(9))}, alt=True).close()
    z = _db(tmp_path / "z.db", {"sensor.neu": _reihe(range(20, 30))})
    q = wh.oeffne_auszug(tmp_path / "q.db")
    assert _vergleiche(q, z)["fehlend"] == 9
    assert [t["entity_id"] for t in wh.quellen(q, z, "sensor.neu", "ALT", {}, True)["treffer"]] == ["sensor.alt"]


def test_unlesbare_auszuege(tmp_path):
    (tmp_path / "kaputt.db").write_bytes(b"keine Datenbank" * 100)
    with pytest.raises(wh.QuelleFehler, match="beschädigt"):
        wh.oeffne_auszug(tmp_path / "kaputt.db")
    sqlite3.connect(tmp_path / "alt.db").execute("CREATE TABLE statistics (id INT, metadata_id INT, start DATETIME, mean FLOAT)").connection.commit()
    with pytest.raises(wh.QuelleFehler, match="zu alten Aufbau"):
        wh.oeffne_auszug(tmp_path / "alt.db")


def _namen(con, ziel, text="", klassen=None, selbst=False):
    return [t["entity_id"] for t in wh.quellen(con, con, ziel, text, klassen or {}, selbst)["treffer"]]


def test_vorschlaege_nur_was_passt(tmp_path):
    con = _db(tmp_path / "a.db", {
        "sensor.neu_temp": _reihe(range(3)), "sensor.a_temp": _reihe(range(3)), "sensor.leer_temp": _reihe([]), "sensor.zaehler_temp": _reihe(range(3), zaehler=1),
        "sensor.richtung_temp": _reihe(range(3), art=2), "sensor.f_temp": _reihe(range(3), einheit="°F")})
    assert wh.quellen(con, con, "sensor.neu_temp", "", {}, False) == {
        "treffer": [{"entity_id": "sensor.a_temp", "von": T0, "bis": T0 + 2 * H}], "mehr": False, "einheit": "°C"}
    assert _namen(con, "sensor.neu_temp", selbst=True) == ["sensor.neu_temp", "sensor.a_temp"]
    assert wh.quellen(con, con, "switch.ohne", "", {}, False)["treffer"] == []


def test_vorschlaege_beste_zuerst(tmp_path):
    con = _db(tmp_path / "a.db", {i: _reihe(range(3)) for i in ("sensor.rs_x", "sensor.vers", "sensor.a_rs", "sensor.rs_y", "sensor.ziel")})
    assert _namen(con, "sensor.ziel", "rs") == ["sensor.rs_x", "sensor.rs_y", "sensor.a_rs", "sensor.vers"]
    klassen = {i: "humidity" for i in ("sensor.rs_x", "sensor.rs_y", "sensor.a_rs")} | {"sensor.ziel": "temperature", "sensor.vers": "temperature"}
    assert _namen(con, "sensor.ziel", klassen=klassen)[0] == "sensor.vers"


def test_vorschlaege_sagen_wenn_es_mehr_gibt(tmp_path):
    con = _db(tmp_path / "a.db", {f"sensor.t{i:03}": _reihe(range(2)) for i in range(wh.SUCHE_MAX + 2)})
    erg = wh.quellen(con, con, "sensor.t000", "", {}, False)
    assert (len(erg["treffer"]), erg["mehr"]) == (wh.SUCHE_MAX, True)
    assert wh.quellen(con, con, "sensor.t000", "t01", {}, False)["mehr"] is False


def test_anderer_name_im_backup(tmp_path):
    q = _db(tmp_path / "q.db", {"sensor.rs_db_hygiene_db_grosse": _reihe(range(9), einheit="GB"), "sensor.rs_db_hygiene_db_grosze": _reihe(range(9), einheit="MB"),
                                "sensor.ganz_was_anderes": _reihe(range(9), einheit="GB")})
    z = _db(tmp_path / "z.db", {"sensor.rs_db_hygiene_db_groesse": _reihe(range(20, 30), einheit="GB")})
    assert wh.aehnliche(q, z, "sensor.rs_db_hygiene_db_groesse") == ["sensor.rs_db_hygiene_db_grosse"]


@pytest.mark.parametrize(("ziel", "ha", "text"), [
    ("sensor.neu", {"zustand": None, "state_class": None}, "gerade keinen Zustand"),
    ("sensor.neu", {"deaktiviert": True, "zustand": None, "state_class": None}, "deaktiviert"),
    ("sensor.neu", {"state_class": None}, "nur bei Sensoren mit Messwerten"),
    ("switch.neu", {"zustand": "on", "state_class": None}, "nur bei Sensoren mit Messwerten"),
    ("switch.neu", {"zustand": None, "state_class": None}, "nur bei Sensoren mit Messwerten"),
    ("sensor.neu", {"zustand": "unknown", "state_class": "total_increasing"}, "Zähler"),
    ("sensor.neu", {"state_class": "measurement_angle"}, "Winkel"),
])
def test_grund_ohne_langzeitdaten(tmp_path, ziel, ha, text):
    con = _db(tmp_path / "a.db", {"sensor.alt": _reihe(range(9))})
    assert text in wh.ziele(con, [ziel], {ziel: {**HA, **ha}})[ziel]


@pytest.mark.parametrize("zustand", ["20.5", "unknown", "unavailable"])
def test_messwert_sensor_ohne_statistik(tmp_path, zustand):
    """HA legt die Statistik beim Import an; Einheit und Suche richten sich bis dahin nach dem Zustand in HA."""
    con, stand = _db(tmp_path / "a.db", {"sensor.alt": _reihe(range(50))}), {**HA, "zustand": zustand}
    assert wh.ziele(con, ["sensor.neu"], {"sensor.neu": stand})["sensor.neu"] is None and not wh.hat_statistik(con, "sensor.neu")
    erg = _vergleiche(con, con, ha=stand)
    assert (erg["sperre"], erg["z"], erg["fehlend"]) == (None, None, 50)
    v = wh.vorschau(con, con, erg)
    assert (v["einheit"], v["alt"], len(v["neu"])) == ("°C", [], 50)
    assert "Importquelle °C, Ziel mA" in _vergleiche(con, con, ha={**stand, "einheit": "mA"})["sperre"]
    assert [t["entity_id"] for t in wh.quellen(con, con, "sensor.neu", "", {}, False, stand)["treffer"]] == ["sensor.alt"]
    assert wh.quellen(con, con, "sensor.neu", "", {}, False, {**stand, "einheit": "mA"})["treffer"] == []


def test_ausgeschlossene_entitaet(tmp_path):
    con = _db(tmp_path / "a.db", {"sensor.neu": _reihe([]), "sensor.alt": _reihe(range(9))})
    assert "von der Aufzeichnung ausgeschlossen" in wh.ziele(con, ["sensor.x"], {"sensor.x": {**HA, "zustand": "unknown"}}, {"sensor.x"})["sensor.x"]
    assert wh.ziele(con, ["sensor.neu"], {"sensor.neu": HA}, {"sensor.neu"})["sensor.neu"] is None      # Langzeitdaten sind da, der Filter ist egal


def test_ausgeschlossen_und_ohne_messwerte_nennt_beide_gruende(tmp_path):
    con = _db(tmp_path / "a.db", {"sensor.alt": _reihe(range(9))})
    ha = {"switch.x": {**HA, "zustand": "on", "state_class": None}}
    beide, einer = (wh.ziele(con, ["switch.x"], ha, aus)["switch.x"] for aus in ({"switch.x"}, set()))
    assert "nur bei Sensoren mit Messwerten" in beide and "Außerdem ist sie von der Aufzeichnung ausgeschlossen" in beide
    assert "Aufzeichnung" not in einer


def test_quelle_nur_mit_einzelnen_zustaenden(tmp_path):
    con = _db(tmp_path / "a.db", {"sensor.neu": _reihe(range(20, 30))})
    con.executescript("CREATE TABLE states_meta (metadata_id INTEGER PRIMARY KEY, entity_id TEXT); INSERT INTO states_meta VALUES (1, 'sensor.alt');")
    assert "hat aber keine Stundenwerte" in _vergleiche(con, con)["sperre"]


def test_zeitraum_ohne_werte_der_quelle(tmp_path):
    con = _db(tmp_path / "a.db", {"sensor.alt": _reihe(range(9)), "sensor.neu": _reihe(range(20, 30))})
    erg = _vergleiche(con, con, {"ziel": "sensor.neu", "quelle": "sensor.alt", "von": T0 + 12 * H, "bis": T0 + 15 * H})
    assert "in diesem Zeitraum keine Werte" in erg["sperre"] and not erg.get("vollstaendig")


def test_stand_in_ha(tmp_path, monkeypatch):
    reg = tmp_path / "reg"
    reg.write_text(json.dumps({"data": {"entities": [{"entity_id": "sensor.aus", "disabled_by": "user"}, {"entity_id": "sensor.a", "disabled_by": None}]}}))
    monkeypatch.setattr(loeschen, "zustaende", lambda *_: {"sensor.a": {"state": "unknown", "attributes": {"state_class": "measurement", "unit_of_measurement": "mA"}}, "sun.sun": {"state": "x"}})
    da = loeschen.stand_in_ha("t", str(reg))
    assert da["sensor.a"] == {"deaktiviert": False, "zustand": "unknown", "state_class": "measurement", "einheit": "mA"}
    assert da["sensor.aus"]["deaktiviert"] and da["sensor.aus"]["zustand"] is None
    assert loeschen.entitaeten_in_ha("t", str(reg)) == {"sensor.a", "sensor.aus", "sun.sun"}
    assert loeschen.entitaeten_in_ha("t", str(tmp_path / "fehlt")) is None


def test_ungeeignete_ziele(tmp_path):
    con = _db(tmp_path / "a.db", {"sensor.gut": _reihe(range(3)), "sensor.zaehler": _reihe(range(3), art=0, zaehler=1), "sensor.wind": _reihe(range(3), art=2),
                                  "sensor.weg": _reihe(range(3))})
    sperren = wh.ziele(con, ["sensor.gut", "sensor.zaehler", "sensor.wind", "sensor.weg", "sensor.ampel"], dict.fromkeys(("sensor.gut", "sensor.zaehler", "sensor.wind", "sensor.ampel"), {**HA, "state_class": None}))
    assert sperren["sensor.gut"] is None
    assert [t in sperren[f"sensor.{i}"] for i, t in (("zaehler", "Zähler"), ("wind", "Winkel"), ("weg", "gibt es in Home Assistant nicht"), ("ampel", "nur bei Sensoren mit Messwerten"))] == [True] * 4


def test_vorschau_mit_uebergang(tmp_path):
    con = _db(tmp_path / "a.db", {"sensor.alt": _reihe(range(50), 18.0), "sensor.neu": _reihe(range(50, 90), 21.0)})
    v = wh.vorschau(con, con, _vergleiche(con, con))
    assert v["naht"] == {"zeit": T0 + 50 * H, "vorher": 18.0, "nachher": 21.0}
    assert (len(v["neu"]), len(v["alt"]), v["fenster"]) == (50, 40, H)


def test_vorschau_langer_zeitraum_in_ganzen_tagen(tmp_path):
    con = _db(tmp_path / "a.db", {"sensor.alt": _reihe(range(-24 * 300, 50)), "sensor.neu": _reihe(range(50, 90))})
    v = wh.vorschau(con, con, _vergleiche(con, con))
    assert v["fenster"] % (24 * H) == 0 and len(v["neu"]) + len(v["alt"]) <= wh.PUNKTE + 2


def test_vorschau_ausschnitt(tmp_path):
    con = _db(tmp_path / "a.db", {"sensor.alt": _reihe(range(-24 * 300, 50)), "sensor.neu": _reihe(range(50, 90))})
    erg = _vergleiche(con, con)
    ganz = wh.vorschau(con, con, erg)
    ab = T0 - 24 * 100 * H
    v = wh.vorschau(con, con, erg, (ab, ab + 24 * 10 * H))
    assert (v["von"], v["bis"], v["fenster"], v["gesamt"]) == (ab, ab + 24 * 10 * H, H, ganz["gesamt"])
    assert v["neu"][0][0] < ab and v["neu"][-1][0] > v["bis"] and len(v["neu"]) <= 24 * 10 + 5      # Rand, damit die Linie bis zur Kante reicht
    assert v["grob"] == {k: ganz[k] for k in ("fenster", "alt", "neu", "weg")} and ganz["grob"] is None
    assert len(v["uebersicht"]) > 100 and ganz["uebersicht"] is None
    # über den Rand hinaus oder zu klein: bleibt im Verlauf und zeigt mindestens zwei Tage
    for a, b in ((0, 5), (ganz["bis"], ganz["bis"] + 5), (ab, ab)):
        v = wh.vorschau(con, con, erg, (a, b))
        assert ganz["von"] <= v["von"] and v["bis"] <= ganz["bis"] and v["bis"] - v["von"] == wh.AUSSCHNITT_MIN


class _Dienst:
    """Ersetzt HA: schreibt wie dessen Import und überschreibt dabei auch vorhandene Stunden."""

    def __init__(self, pfad, verliert=0):
        self.pfad, self.verliert, self.pakete = pfad, verliert, []

    def __call__(self, _token, ziel, einheit, werte):
        self.pakete.append(len(werte))
        con = sqlite3.connect(self.pfad)
        if not con.execute("SELECT 1 FROM statistics_meta WHERE statistic_id = ?", (ziel,)).fetchone():
            con.execute("INSERT INTO statistics_meta (statistic_id, source, unit_of_measurement, has_sum, mean_type) VALUES (?, 'recorder', ?, 0, 1)", (ziel, einheit))
        mid = con.execute("SELECT id FROM statistics_meta WHERE statistic_id = ?", (ziel,)).fetchone()[0]
        for w in werte[self.verliert:]:
            con.execute("DELETE FROM statistics WHERE metadata_id = ? AND start_ts = ?", (mid, w[0]))
            con.execute("INSERT INTO statistics (metadata_id, start_ts, mean, min, max) VALUES (?, ?, ?, ?, ?)", (mid, *w))
        con.commit()
        con.close()


def _uebernahme(tmp_path, dienst_args=None, ersetzen=False, pruefe=lambda _abbruch: None):
    pfad = str(tmp_path / "a.db")
    con = _db(pfad, {"sensor.alt": _reihe(range(50), 18.0), "sensor.neu": _reihe(range(40, 90), 21.0)})
    erg = _vergleiche(con, con, {"ziel": "sensor.neu", "quelle": "sensor.alt", "ersetzen": ersetzen})
    con.close()
    dienst = _Dienst(pfad, **(dienst_args or {}))
    return pfad, dienst, wh.Uebernahme([erg], lambda: sqlite3.connect(pfad), pfad, str(tmp_path / "p.json"), str(tmp_path / "alt"), "t",
                                       {"art": "live", "backup": None}, pruefe, dienst)


def test_uebernahme_in_paketen_mit_protokoll(tmp_path, monkeypatch):
    monkeypatch.setattr(wh, "PAKET", 15)
    (tmp_path / "p.json").write_text(json.dumps({"ordner": "/share/nas", "laeufe": []}))
    pfad, dienst, lauf = _uebernahme(tmp_path)
    assert lauf.fuehre_aus() == {"stunden": 40, "entitaeten": 1}
    assert dienst.pakete == [15, 15, 10]
    werte = sqlite3.connect(pfad).execute("SELECT start_ts, mean FROM statistics WHERE metadata_id = 2 ORDER BY start_ts").fetchall()
    assert werte == [(T0 + h * H, 18.0 if h < 40 else 21.0) for h in range(90)]
    stand = wh.lade(str(tmp_path / "p.json"))
    assert stand["ordner"] == "/share/nas" and stand["laeufe"][0]["status"] == "fertig"
    assert stand["laeufe"][0]["paare"][0] == {"ziel": "sensor.neu", "quelle": "sensor.alt", "von": T0, "bis": T0 + 39 * H,
                                                   "geplant": 40, "ergaenzt": 40, "ersetzt": 0, "geprueft": True}


def test_uebernahme_ohne_vorhandene_statistik(tmp_path):
    pfad = str(tmp_path / "a.db")
    con = _db(pfad, {"sensor.alt": _reihe(range(50), 18.0)})
    lauf = wh.Uebernahme([_vergleiche(con, con)], lambda: sqlite3.connect(pfad), pfad, str(tmp_path / "p.json"), str(tmp_path / "alt"), "t",
                         {"art": "live", "backup": None}, lambda _abbruch: None, _Dienst(pfad))
    assert lauf.fuehre_aus() == {"stunden": 50, "entitaeten": 1}
    assert lauf.lauf["paare"][0]["geprueft"] and wh.hat_statistik(con, "sensor.neu")


def test_nachzaehlen_meldet_verluste(tmp_path, monkeypatch):
    monkeypatch.setattr(wh, "WARTEN_S", 0)
    _, _, lauf = _uebernahme(tmp_path, {"verliert": 3})
    with pytest.raises(wh.QuelleFehler, match="noch 3 Stunden"):
        lauf.fuehre_aus()
    gespeichert = wh.lade(str(tmp_path / "p.json"))["laeufe"][0]
    assert gespeichert["status"] == "Fehler" and gespeichert["paare"][0]["geprueft"] is False


def test_abbruch_zwischen_paketen(tmp_path, monkeypatch):
    monkeypatch.setattr(wh, "PAKET", 15)
    _, dienst, lauf = _uebernahme(tmp_path)

    def einmal(*daten):
        lauf.abbruch = True
        dienst(*daten)
    lauf.dienst = einmal
    lauf.fuehre_aus()
    gespeichert = wh.lade(str(tmp_path / "p.json"))["laeufe"][0]
    assert (gespeichert["status"], gespeichert["paare"][0]["ergaenzt"], gespeichert["paare"][0]["geprueft"]) == ("abgebrochen", 15, False)


def test_neue_entitaet_ohne_eigene_stunden(tmp_path):
    con = _db(tmp_path / "a.db", {"sensor.alt": _reihe(range(50)), "sensor.neu": _reihe([])})
    erg = _vergleiche(con, con)
    assert (erg["sperre"], erg["fehlend"], erg["z"]) == (None, 50, None)
    v = wh.vorschau(con, con, erg)
    assert (len(v["neu"]), v["alt"], v["naht"]) == (50, [], None)


def test_inzwischen_vorhandene_stunden_bleiben(tmp_path, monkeypatch):
    """Kommt während des Laufs eine Stunde von anderer Seite dazu, geht sie nicht mehr an HA."""
    monkeypatch.setattr(wh, "PAKET", 15)
    pfad, dienst, lauf = _uebernahme(tmp_path)

    def mit_fremder_stunde(*daten):
        if not dienst.pakete:
            con = sqlite3.connect(pfad)
            con.execute("INSERT INTO statistics (metadata_id, start_ts, mean) VALUES (2, ?, 99.0)", (T0 + 20 * H,))
            con.commit()
        dienst(*daten)
    lauf.dienst = mit_fremder_stunde
    assert lauf.fuehre_aus()["stunden"] == 39 and dienst.pakete == [15, 14, 10]
    assert sqlite3.connect(pfad).execute("SELECT mean FROM statistics WHERE metadata_id = 2 AND start_ts = ?", (T0 + 20 * H,)).fetchall() == [(99.0,)]


def test_wartet_auf_den_recorder(tmp_path, monkeypatch):
    """HA bestätigt nur die Annahme; fertig ist ein Paket erst, wenn die Stunden in der Datenbank stehen."""
    _, dienst, lauf = _uebernahme(tmp_path)
    auftrag = []
    lauf.dienst = lambda *daten: auftrag.append(daten)
    monkeypatch.setattr(wh.time, "sleep", lambda _s: dienst(*auftrag.pop()))
    assert lauf.fuehre_aus()["stunden"] == 40 and not auftrag


def test_ersetzen_nur_auf_wunsch_und_im_zeitraum(tmp_path):
    con = _db(tmp_path / "a.db", {"sensor.alt": _reihe(range(50), 18.0), "sensor.neu": _reihe(range(40, 90), 21.0)})
    ohne = _vergleiche(con, con)
    assert (ohne["fehlend"], ohne["ersetzt"], ohne["rahmen"]) == (40, 0, [T0, T0 + 49 * H])
    paar = {"ziel": "sensor.neu", "quelle": "sensor.alt", "von": T0 + 38 * H, "bis": T0 + 44 * H, "ersetzen": True}
    mit = _vergleiche(con, con, paar)
    assert (mit["fehlend"], mit["ersetzt"], mit["von"], mit["bis"], mit["rahmen"]) == (2, 5, T0 + 38 * H, T0 + 44 * H, [T0, T0 + 49 * H])
    v = wh.vorschau(con, con, mit)
    assert (len(v["neu"]), len(v["weg"]), len(v["alt"]), v["von"], v["bis"]) == (7, 5, 45, T0, T0 + 90 * H)


def test_ersetzen_auch_wenn_nichts_fehlt(tmp_path):
    con = _db(tmp_path / "a.db", {"sensor.alt": _reihe(range(50), 18.0), "sensor.neu": _reihe(range(90), 21.0)})
    ohne = _vergleiche(con, con)
    assert ohne["vollstaendig"] and ohne["rahmen"] == [T0, T0 + 49 * H] and wh.vorschau(con, con, ohne)["neu"] == []
    mit = _vergleiche(con, con, {"ziel": "sensor.neu", "quelle": "sensor.alt", "ersetzen": True})
    assert (mit["sperre"], mit["fehlend"], mit["ersetzt"]) == (None, 0, 50)
    alt = _vergleiche(con, con, {"ziel": "sensor.neu", "quelle": "sensor.alt", "ersetzen": True}, grenze=T0 + 30 * H)
    assert (alt["ersetzt"], alt["zu_alt"], alt["von"]) == (20, 0, T0 + 30 * H)


def _werte_neu(pfad):
    con = sqlite3.connect(pfad)
    try:
        return dict(con.execute("SELECT start_ts, mean FROM statistics WHERE metadata_id = 2"))
    finally:
        con.close()


def test_ersetzen_und_rueckgaengig(tmp_path, monkeypatch):
    monkeypatch.setattr(wh, "PAKET", 15)
    pfad, dienst, lauf = _uebernahme(tmp_path, ersetzen=True)
    vorher = _werte_neu(pfad)
    assert lauf.fuehre_aus()["stunden"] == 50
    eintrag = wh.lade(lauf.protokoll)["laeufe"][0]["paare"][0]
    assert (eintrag["ergaenzt"], eintrag["ersetzt"], eintrag["geprueft"]) == (40, 10, True)
    assert _werte_neu(pfad)[T0 + 45 * H] == 18.0
    con = sqlite3.connect(pfad)         # ein Löschlauf entfernt danach eine Stunde: sie kommt nicht wieder
    con.execute("DELETE FROM statistics WHERE metadata_id = 2 AND start_ts = ?", (T0 + 41 * H,))
    con.commit()
    con.close()
    start = wh.lade(lauf.protokoll)["laeufe"][0]["start"]
    zurueck = wh.Rueckgaengig(start, wh.finde_eintrag(wh.lade(lauf.protokoll), start, "sensor.neu"), pfad, lauf.protokoll, lauf.sicherungen, "t",
                              lambda _abbruch: None, dienst)
    assert zurueck.fuehre_aus()["stunden"] == 9
    jetzt = _werte_neu(pfad)
    assert {t: w for t, w in jetzt.items() if t in vorher} == {t: w for t, w in vorher.items() if t != T0 + 41 * H}
    assert jetzt[T0] == 18.0            # Ergänztes bleibt
    assert wh.finde_eintrag(wh.lade(lauf.protokoll), start, "sensor.neu") is None and not list((tmp_path / "alt").iterdir())


def test_protokoll_nach_absturz(tmp_path):
    """Schon vor dem ersten Schreiben stehen alle Entitäten da; ohne laufenden Job gilt der Lauf als unterbrochen."""
    pfad = str(tmp_path / "a.db")
    con = _db(pfad, {"sensor.alt": _reihe(range(50)), "sensor.neu": _reihe(range(40, 60)), "sensor.neu2": _reihe(range(30, 60))})
    paare = [_vergleiche(con, con, {"ziel": z, "quelle": "sensor.alt"}) for z in ("sensor.neu", "sensor.neu2")]
    gesehen = []

    def dienst(*_daten):
        gesehen.append(wh.lade(lauf.protokoll))
        raise RuntimeError

    lauf = wh.Uebernahme(paare, lambda: sqlite3.connect(pfad), pfad, str(tmp_path / "p.json"), str(tmp_path / "alt"), "t",
                         {"art": "live", "backup": None}, lambda _abbruch: None, dienst)
    with pytest.raises(RuntimeError):
        lauf.fuehre_aus()
    stand = gesehen[0]
    assert [(p["ziel"], p["geplant"], p["ergaenzt"], p["geprueft"]) for p in stand["laeufe"][0]["paare"]] == [("sensor.neu", 40, 0, False), ("sensor.neu2", 30, 0, False)]
    assert wh.laeufe(stand)[0]["status"] == "unterbrochen" and wh.laeufe(stand, lauf.lauf["start"])[0]["status"] == "läuft"
    assert wh.laeufe(wh.lade(lauf.protokoll))[0]["status"] == "Fehler"


def test_vorschau_nennt_luecken_der_quelle(tmp_path):
    con = _db(tmp_path / "a.db", {"sensor.alt": _reihe([*range(20), 21, *range(70, 90)]), "sensor.neu": _reihe(range(90, 95))})
    assert wh.vorschau(con, con, _vergleiche(con, con))["luecken"] == [[T0 + 22 * H, T0 + 70 * H]]        # die eine fehlende Stunde zählt nicht


def test_sicherung_steht_vor_dem_ersten_schreiben(tmp_path):
    _, _, lauf = _uebernahme(tmp_path, ersetzen=True)

    def faellt_aus(*_daten):
        raise wh.QuelleFehler("weg")
    lauf.dienst = faellt_aus
    with pytest.raises(wh.QuelleFehler):
        lauf.fuehre_aus()
    eintrag = wh.lade(lauf.protokoll)["laeufe"][0]["paare"][0]
    assert (tmp_path / "alt" / eintrag["sicherung"]).exists()


def test_beschaedigte_datenbank_stoppt_die_uebernahme(tmp_path):
    def schaden(_abbruch):
        raise db_pruefung.DbSchaden("kaputt")
    _, dienst, lauf = _uebernahme(tmp_path, pruefe=schaden)
    with pytest.raises(db_pruefung.DbSchaden):
        lauf.fuehre_aus()
    assert not dienst.pakete and wh.lade(lauf.protokoll)["laeufe"][0]["fehler"] == "kaputt"


def test_abbruch_waehrend_der_pruefung(tmp_path):
    def abbruch(_abbruch):
        raise db_pruefung.Abgebrochen
    _, dienst, lauf = _uebernahme(tmp_path, pruefe=abbruch)
    assert lauf.fuehre_aus()["stunden"] == 0 and not dienst.pakete
    assert wh.lade(lauf.protokoll)["laeufe"][0]["status"] == "abgebrochen"


def test_vorschau_ohne_ausreisser_am_rand_des_zeitraums(tmp_path, monkeypatch):
    """Mit Tagesgang und Zeitumstellung: Ein Zeitraum aus ganzen Tagen teilt kein Zeitfenster in wenige Stunden."""
    monkeypatch.setenv("TZ", "Europe/Berlin")
    wh.time.tzset()
    try:
        con = _db(tmp_path / "a.db", {"sensor.alt": _reihe([]), "sensor.neu": _reihe([])})
        jetzt = wh.datetime(2026, 12, 20).timestamp()
        for mid in (1, 2):
            con.executemany("INSERT INTO statistics (metadata_id, start_ts, mean) VALUES (?, ?, ?)",
                            [(mid, t, 20 + 10 * wh.math.sin(t % 86400 / 86400 * 6.283)) for t in range(int(wh.datetime(2026, 1, 1).timestamp()), int(jetzt), H)])
        paar = {"ziel": "sensor.neu", "quelle": "sensor.alt", "von": wh.datetime(2026, 7, 7).timestamp(), "bis": wh.datetime(2026, 11, 8).timestamp() - H, "ersetzen": True}
        v = wh.vorschau(con, con, wh.vergleiche(con, con, paar, HA, None, {}, jetzt))
        assert v["weg"] and all(abs(w - 20) < .5 for k in ("alt", "neu", "weg") for _, w in v[k][:-1])
    finally:
        monkeypatch.undo()
        wh.time.tzset()
