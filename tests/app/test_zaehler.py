"""Zähler wiederherstellen: jede Stunde behält ihren Verbrauch, spätere Summen steigen nur, wenn die Statistik neu begonnen hat."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
import sqlite3
from typing import Any

import pytest

import wiederherstellung as wh
import zaehler

H = wh.STUNDE
JETZT = 1_700_000_000 // H * H + 600
T0 = JETZT // H * H - 100 * H
HA = {"deaktiviert": False, "zustand": "5", "state_class": "total_increasing", "einheit": "kWh"}


def _zeilen(von: int, bis: int, summe: float = 0.0, stand: float = 1000.0, je: float = 1.0) -> list[zaehler.Zeile]:
    """Ein Zähler mit `je` pro Stunde; summe und stand gelten für die erste Zeile."""
    return [(T0 + h * H, stand + (h - von) * je, summe + (h - von) * je, None) for h in range(von, bis)]


def _tageszaehler(von: int, bis: int) -> list[zaehler.Zeile]:
    return [(T0 + h * H, float(h % 24 + 1), float(h + 1), None) for h in range(von, bis)]


def _nach(ziel: list[zaehler.Zeile], plan: zaehler.Plan) -> list[float]:
    return [round(v, 6) for v in zaehler.verbrauch(ziel, plan).values()]


def _wahl(quelle: list[zaehler.Zeile], ziel: list[zaehler.Zeile]) -> set[int]:
    return {w[0] for w in quelle} - {w[0] for w in ziel}


@pytest.mark.parametrize(("quelle", "ziel", "gehoben"), [
    pytest.param(_zeilen(0, 90), _zeilen(0, 20) + _zeilen(50, 90, 50, 1050), [], id="Lücke, Summe lief weiter"),
    pytest.param(_zeilen(0, 50), _zeilen(50, 90, 50, 1050), [], id="Anfang fehlt, Summe lief weiter"),
    pytest.param(_zeilen(0, 90), _zeilen(50, 90, 0, 1050), [50.0], id="Neubeginn, Quelle überlappt"),
    pytest.param(_zeilen(0, 50), _zeilen(50, 90, 0, 1050), [50.0], id="Neubeginn, derselbe Zähler"),
    pytest.param(_zeilen(0, 50), _zeilen(50, 90, 1, 1), [49.0], id="Neubeginn, neues Gerät"),
    pytest.param(_zeilen(0, 90), _zeilen(0, 20) + _zeilen(50, 90, 0, 1050), [50.0], id="Lücke mit Neubeginn"),
    pytest.param(_tageszaehler(0, 50), [(t, s, x - 50, r) for t, s, x, r in _tageszaehler(50, 90)], [50.0], id="Tageszähler"),
])
def test_jede_stunde_behaelt_ihren_verbrauch(quelle: list[zaehler.Zeile], ziel: list[zaehler.Zeile], gehoben: list[float]) -> None:
    plan = zaehler.plane(quelle, ziel, None, _wahl(quelle, ziel), True)
    assert [round(b, 6) for _, b in plan.anheben] == gehoben
    assert _nach(ziel, plan) == [1.0] * 89
    oben = [(t, s, x + sum(b for ab, b in plan.anheben if ab <= t), r) for t, s, x, r in ziel]
    zweiter = zaehler.plane(quelle, oben, None, _wahl(quelle, ziel), True)
    assert not zweiter.anheben and _nach(oben, zweiter) == [1.0] * 89


def test_verbrauch_der_fehlenden_zeit_steht_an_der_nahtstelle() -> None:
    quelle, ziel = _zeilen(0, 30), _zeilen(50, 90, 0, 1050)
    assert _nach(ziel, zaehler.plane(quelle, ziel, None, _wahl(quelle, ziel), True)) == [1.0] * 29 + [21.0] + [1.0] * 39


def test_saldozaehler_laeuft_rueckwaerts() -> None:
    reihe = [(T0 + h * H, float(-h % 7), float(-h % 7), None) for h in range(90)]
    ziel = reihe[:20] + reihe[50:]
    plan = zaehler.plane(reihe, ziel, None, _wahl(reihe, ziel), True)
    assert not plan.anheben and [w[2] for w in plan.neu] == [w[2] for w in reihe[20:50]]


def test_anschluss_an_den_ersten_fuenf_minuten_wert() -> None:
    danach = (T0 + 50 * H + 300, 1050.0, 0.0, None)
    quelle = _zeilen(0, 50)
    plan = zaehler.plane(quelle, [], danach, _wahl(quelle, []), True)
    assert plan.anheben == [(danach[0], 50.0)] and len(plan.neu) == 50
    ohne = zaehler.plane(quelle, [], None, _wahl(quelle, []), True)
    assert (ohne.neu, ohne.anheben, ohne.ohne_anschluss) == ([], [], 50)


def test_gewaehlter_zeitraum_beginnt_ohne_grossen_balken() -> None:
    """Die erste Zeile zeigt HA mit ihrer ganzen Summe als Verbrauch."""
    quelle, ziel = _zeilen(0, 50), _zeilen(50, 90, 0, 1050)
    plan = zaehler.plane(quelle, ziel, None, {T0 + h * H for h in range(30, 50)}, True)
    assert plan.neu[0][2] == 1.0 and _nach(ziel, plan) == [1.0] * 59


def _db(pfad: Path, reihen: dict[str, list[zaehler.Zeile]], kurz: dict[str, list[zaehler.Zeile]] | None = None, messwert: str | None = None) -> str:
    con = sqlite3.connect(pfad)
    con.execute("CREATE TABLE statistics_meta (id INTEGER PRIMARY KEY, statistic_id TEXT, source TEXT, unit_of_measurement TEXT, has_sum INT, mean_type INT)")
    for t in ("statistics", "statistics_short_term"):
        con.execute(f"CREATE TABLE {t} (metadata_id INT, start_ts FLOAT, mean FLOAT, min FLOAT, max FLOAT, last_reset_ts FLOAT, state FLOAT, sum FLOAT)")
    for i, (sid, zeilen) in enumerate(reihen.items(), 1):
        con.execute("INSERT INTO statistics_meta VALUES (?, ?, 'recorder', 'kWh', ?, ?)", (i, sid, sid != messwert, sid == messwert))
        for t, inhalt in (("statistics", zeilen), ("statistics_short_term", (kurz or {}).get(sid, []))):
            con.executemany(f"INSERT INTO {t} (metadata_id, start_ts, state, sum, last_reset_ts) VALUES ({i}, ?, ?, ?, ?)", inhalt)
    con.commit()
    con.close()
    return str(pfad)


def _vergleiche(pfad: str, **paar: Any) -> dict[str, Any]:
    con = sqlite3.connect(pfad)
    try:
        return wh.vergleiche(con, con, {"ziel": "sensor.neu", "quelle": "sensor.alt", **paar}, HA, None, {}, JETZT)
    finally:
        con.close()


class _Dienst:
    """Ersetzt HA: schreibt Stunden und hebt Summen in beiden Tabellen an."""

    def __init__(self, pfad: str) -> None:
        self.pfad, self.rufe = pfad, []

    def __call__(self, _token: str, ziel: str, _einheit: str, werte: list[list[Any]], art: str, anheben: tuple[int, float] | None = None) -> None:
        assert art == wh.ZAEHLER
        self.rufe.append(anheben or len(werte))
        con = sqlite3.connect(self.pfad)
        mid = con.execute("SELECT id FROM statistics_meta WHERE statistic_id = ?", (ziel,)).fetchone()[0]
        if anheben:
            con.execute("UPDATE statistics SET sum = sum + ? WHERE metadata_id = ? AND start_ts >= ?", (anheben[1], mid, anheben[0] // H * H))
            con.execute("UPDATE statistics_short_term SET sum = sum + ? WHERE metadata_id = ? AND start_ts >= ?", (anheben[1], mid, anheben[0]))
        con.executemany("DELETE FROM statistics WHERE metadata_id = ? AND start_ts = ?", [(mid, w[0]) for w in werte])
        con.executemany(f"INSERT INTO statistics (metadata_id, start_ts, state, sum, last_reset_ts) VALUES ({mid}, ?, ?, ?, ?)", werte)
        con.commit()
        con.close()


def _uebernahme(pfad: str, tmp_path: Path, dienst: Any, **paar: Any) -> wh.Uebernahme:
    return wh.Uebernahme([_vergleiche(pfad, **paar)], lambda: sqlite3.connect(pfad), pfad, str(tmp_path / "p.json"), str(tmp_path / "alt"), "t",
                         {"art": "live", "backup": None}, lambda _abbruch: None, dienst)


def _summen(pfad: str, tabelle: str = "statistics") -> list[float]:
    con = sqlite3.connect(pfad)
    try:
        return [round(s, 6) for (s,) in con.execute(f"SELECT sum FROM {tabelle} WHERE metadata_id = 2 ORDER BY start_ts")]
    finally:
        con.close()


@pytest.fixture
def neues_geraet(tmp_path: Path) -> str:
    return _db(tmp_path / "a.db", {"sensor.alt": _zeilen(0, 50, 1), "sensor.neu": _zeilen(50, 90, 1, 1)}, {"sensor.neu": [(T0 + 90 * H, 41.0, 41.0, None)]})


def test_uebernahme_hebt_erst_an(neues_geraet: str, tmp_path: Path) -> None:
    erg = _vergleiche(neues_geraet)
    assert (erg["sperre"], erg["fehlend"], erg["ersetzt"], erg["zaehler"], erg["angehoben"]) == (None, 50, 0, True, 50.0)
    dienst = _Dienst(neues_geraet)
    assert _uebernahme(neues_geraet, tmp_path, dienst).fuehre_aus() == {"stunden": 50, "entitaeten": 1}
    assert dienst.rufe == [(T0 + 50 * H, 50.0), 50]
    assert _summen(neues_geraet) == [float(i) for i in range(1, 91)] and _summen(neues_geraet, "statistics_short_term") == [91.0]
    assert wh.lade(str(tmp_path / "p.json"))["laeufe"][0]["paare"][0]["angehoben"] == [[T0 + 50 * H, 50.0]]
    assert "Es fehlt nichts" in _vergleiche(neues_geraet)["sperre"]


def test_abbruch_nach_dem_anheben_hebt_nicht_doppelt(neues_geraet: str, tmp_path: Path) -> None:
    dienst = _Dienst(neues_geraet)

    def faellt_aus(*daten: Any) -> None:
        if len(daten) < 6:
            raise wh.QuelleFehler("weg")
        dienst(*daten)
    with pytest.raises(wh.QuelleFehler):
        _uebernahme(neues_geraet, tmp_path, faellt_aus).fuehre_aus()
    _uebernahme(neues_geraet, tmp_path, dienst).fuehre_aus()
    assert dienst.rufe == [(T0 + 50 * H, 50.0), 50] and _summen(neues_geraet)[-1] == 90.0


def _verbrauch(pfad: str) -> list[float]:
    s = _summen(pfad)
    return [round(b - a, 6) for a, b in zip(s, s[1:])]


@pytest.fixture
def falsch_importiert(tmp_path: Path) -> str:
    """Die Stunden 0 bis 49 stammen von einer falschen Entität mit 3 je Stunde, richtig ist 1; danach zählt das Gerät selbst 2 je Stunde."""
    ziel = _zeilen(0, 50, 3, 500, 3) + _zeilen(50, 90, 152, 2, 2)
    return _db(tmp_path / "a.db", {"sensor.alt": _zeilen(0, 50, 1), "sensor.neu": ziel}, {"sensor.neu": [(T0 + 90 * H, 82.0, 232.0, None)]})


def _zurueck(pfad: str, tmp_path: Path, dienst: Any) -> wh.Rueckgaengig:
    lauf = next(x for x in wh.lade(str(tmp_path / "p.json"))["laeufe"] if x["paare"][0].get("sicherung"))
    return wh.Rueckgaengig(lauf["start"], lauf["paare"][0], pfad, str(tmp_path / "p.json"), str(tmp_path / "alt"), "t", lambda _abbruch: None, dienst)


def test_ersetzen_und_rueckgaengig(falsch_importiert: str, tmp_path: Path) -> None:
    vorher = _verbrauch(falsch_importiert)
    erg = _vergleiche(falsch_importiert, ersetzen=True)
    assert (erg["fehlend"], erg["ersetzt"], erg["angehoben"]) == (0, 50, -100.0)
    dienst = _Dienst(falsch_importiert)
    _uebernahme(falsch_importiert, tmp_path, dienst, ersetzen=True).fuehre_aus()
    assert _verbrauch(falsch_importiert) == [1.0] * 49 + [2.0] * 40 and _summen(falsch_importiert, "statistics_short_term") == [132.0]
    assert _zurueck(falsch_importiert, tmp_path, dienst).fuehre_aus()["stunden"] == 50
    assert _verbrauch(falsch_importiert) == vorher and _summen(falsch_importiert, "statistics_short_term") == [232.0]
    assert not list((tmp_path / "alt").iterdir())


def test_falscher_verbrauch_an_der_naht_verschwindet_und_kommt_zurueck(tmp_path: Path) -> None:
    """Die falsche Entität hinterließ an der Nahtstelle 4000; die richtige Quelle kennt den Verbrauch dieser Stunde."""
    richtig = _zeilen(0, 60, 1)
    ziel = _zeilen(0, 50, 3, 500, 3) + [(t, stand, summe + 4100, reset) for t, stand, summe, reset in richtig[50:]]
    pfad = _db(tmp_path / "a.db", {"sensor.alt": richtig, "sensor.neu": ziel})
    vorher, dienst = _verbrauch(pfad), _Dienst(pfad)
    assert max(vorher) > 3900
    _uebernahme(pfad, tmp_path, dienst, ersetzen=True, bis=T0 + 49 * H).fuehre_aus()
    assert _verbrauch(pfad) == [1.0] * 59
    _zurueck(pfad, tmp_path, dienst).fuehre_aus()
    assert _verbrauch(pfad) == vorher


def test_teilzeitraum_ersetzen(falsch_importiert: str, tmp_path: Path) -> None:
    _uebernahme(falsch_importiert, tmp_path, _Dienst(falsch_importiert), ersetzen=True, von=T0 + 10 * H, bis=T0 + 19 * H).fuehre_aus()
    assert _verbrauch(falsch_importiert) == [3.0] * 9 + [1.0] * 10 + [3.0] * 30 + [2.0] * 40


@pytest.mark.parametrize("zurueck", [pytest.param(False, id="Übernahme"), pytest.param(True, id="Rückgängig")])
def test_absturz_beim_ersetzen_verschiebt_nicht_doppelt(falsch_importiert: str, tmp_path: Path, zurueck: bool) -> None:
    vorher, dienst = _verbrauch(falsch_importiert), _Dienst(falsch_importiert)

    def stuerzt_ab(*daten: Any) -> None:
        if len(daten) < 6:
            raise wh.QuelleFehler("weg")
        dienst(*daten)
    laeufe = [lambda d: _uebernahme(falsch_importiert, tmp_path, d, ersetzen=True), lambda d: _zurueck(falsch_importiert, tmp_path, d)]
    [f(dienst).fuehre_aus() for f in laeufe[:zurueck]]
    with pytest.raises(wh.QuelleFehler, match="weg"):
        laeufe[zurueck](stuerzt_ab).fuehre_aus()
    laeufe[1](dienst).fuehre_aus()
    assert _verbrauch(falsch_importiert) == vorher and _summen(falsch_importiert, "statistics_short_term") == [232.0]


def test_vorschau_beim_ersetzen(falsch_importiert: str) -> None:
    con = sqlite3.connect(falsch_importiert)
    v = wh.vorschau(con, con, _vergleiche(falsch_importiert, ersetzen=True))
    con.close()
    assert [{w for _, w in v[k]} for k in ("neu", "weg", "alt")] == [{1.0}, {3.0}, {2.0}]


def test_ha_hebt_nicht_an(neues_geraet: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(wh, "WARTEN_S", 0)
    with pytest.raises(wh.QuelleFehler, match="noch nicht angepasst"):
        _uebernahme(neues_geraet, tmp_path, lambda *_daten: None).fuehre_aus()
    assert len(_summen(neues_geraet)) == 40


def test_vorschau_zeigt_verbrauch(neues_geraet: str) -> None:
    con = sqlite3.connect(neues_geraet)
    v = wh.vorschau(con, con, _vergleiche(neues_geraet))
    con.close()
    assert v["zaehler"] and {w for _, w in v["neu"] + v["alt"]} == {1.0} and (len(v["neu"]), len(v["alt"])) == (49, 40)
    assert (v["naht"]["vorher"], v["naht"]["nachher"]) == (24.0, 24.0)


def test_sperren(tmp_path: Path) -> None:
    ohne = _db(tmp_path / "a.db", {"sensor.alt": _zeilen(0, 50), "sensor.neu": []})
    assert _vergleiche(ohne)["sperre"] == wh.SPERRE_ANSCHLUSS
    gemischt = _db(tmp_path / "b.db", {"sensor.alt": _zeilen(0, 50), "sensor.neu": []}, messwert="sensor.neu")
    assert _vergleiche(gemischt)["sperre"] == wh.SPERRE_GEMISCHT


def test_vorschlaege_nur_zaehler(tmp_path: Path) -> None:
    pfad = _db(tmp_path / "a.db", {"sensor.alt": _zeilen(0, 5), "sensor.neu": _zeilen(5, 9), "sensor.leistung": _zeilen(0, 5)}, messwert="sensor.leistung")
    con = sqlite3.connect(pfad)
    assert [t["entity_id"] for t in wh.quellen(con, con, "sensor.neu", "", {}, False)["treffer"]] == ["sensor.alt"]
    con.close()


class _Ws:
    def __init__(self) -> None:
        self.gesendet, self.antworten = [], [{"type": "auth_required"}, {"type": "auth_ok"}]

    async def send_json(self, daten: dict[str, Any]) -> None:
        self.gesendet.append(json.loads(json.dumps(daten)))
        meta = {"statistic_id": "sensor.neu", "source": "recorder", "name": None, "has_sum": True, "mean_type": 0, "unit_class": "energy", "statistics_unit_of_measurement": "kWh"}
        if "id" in daten:
            self.antworten.append({"id": daten["id"], "success": True, "result": [meta]})

    async def receive_json(self) -> dict[str, Any]:
        return self.antworten.pop(0)


def test_befehle_an_ha() -> None:
    ws = _Ws()
    asyncio.run(wh.importiere(ws, "t", "sensor.neu", "kWh", [[T0, 5.0, 7.5, T0 - 0.5], [T0 + H, 6.0, 8.5, None]], wh.ZAEHLER))
    assert [sorted(s) for s in ws.gesendet[-1]["stats"]] == [["last_reset", "start", "state", "sum"], ["start", "state", "sum"]]
    assert wh.datetime.fromisoformat(ws.gesendet[-1]["stats"][0]["last_reset"]).timestamp() == T0 - 0.5
    ws = _Ws()
    asyncio.run(wh.importiere(ws, "t", "sensor.neu", "kWh", [], wh.ZAEHLER, (T0, 50.0)))
    assert {k: v for k, v in ws.gesendet[-1].items() if k != "start_time"} == {
        "id": 2, "type": "recorder/adjust_sum_statistics", "statistic_id": "sensor.neu", "adjustment": 50.0, "adjustment_unit_of_measurement": "kWh"}
