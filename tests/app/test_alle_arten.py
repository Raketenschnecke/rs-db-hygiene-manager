"""Übernahme von Winkeln, fremden Einheiten, externen Statistiken und Entitäten, die es in Home Assistant nicht mehr gibt."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
import sqlite3
from typing import Any

import pytest

import einheiten
import wiederherstellung as wh

H = wh.STUNDE
JETZT = 1_700_000_000 // H * H + 600
T0 = JETZT // H * H - 100 * H
SPALTEN = ("start_ts", "mean", "min", "max", "mean_weight", "state", "sum", "last_reset_ts")
HA = {"deaktiviert": False, "zustand": "20.5", "state_class": "measurement", "einheit": "°C"}

Zeile = dict[str, float | None]


def _db(pfad: Path, reihen: dict[str, tuple[dict[str, Any], list[Zeile]]]) -> str:
    """reihen: {statistic_id: (abweichende Metadaten, Stunden)}, start_ts zählt in Stunden ab T0."""
    con = sqlite3.connect(pfad)
    con.execute("CREATE TABLE statistics_meta (id INTEGER PRIMARY KEY, statistic_id TEXT, source TEXT, unit_of_measurement TEXT, unit_class TEXT, has_sum INT, name TEXT, mean_type INT)")
    for t in ("statistics", "statistics_short_term"):
        con.execute(f"CREATE TABLE {t} (id INTEGER PRIMARY KEY, metadata_id INT, {', '.join(s + ' FLOAT' for s in SPALTEN)})")
    for sid, (meta, zeilen) in reihen.items():
        m = {"statistic_id": sid, "source": "recorder", "unit_of_measurement": "°C", "has_sum": 0, "mean_type": 1, **meta}
        mid = con.execute(f"INSERT INTO statistics_meta ({', '.join(m)}) VALUES ({', '.join('?' * len(m))})", list(m.values())).lastrowid
        _schreibe(con, mid, [{**z, "start_ts": T0 + z["start_ts"] * H} for z in zeilen])
    con.commit()
    con.close()
    return str(pfad)


def _schreibe(con: sqlite3.Connection, mid: int, zeilen: list[Zeile]) -> None:
    for z in zeilen:
        con.execute("DELETE FROM statistics WHERE metadata_id = ? AND start_ts = ?", (mid, z["start_ts"]))
        con.execute(f"INSERT INTO statistics (metadata_id, {', '.join(z)}) VALUES ({', '.join('?' * (len(z) + 1))})", (mid, *z.values()))


class _Dienst:
    """Ersetzt HA: legt fehlende Statistiken mit den übergebenen Metadaten an und überschreibt vorhandene Stunden."""

    def __init__(self, pfad: str) -> None:
        self.pfad = pfad

    def __call__(self, _token: str, ziel: str, einheit: str | None, werte: list[list[Any]], art: str = wh.MITTEL, anheben: tuple[int, float] | None = None,
                 neu: dict[str, Any] | None = None) -> None:
        con = sqlite3.connect(self.pfad)
        da = con.execute("SELECT id, unit_of_measurement FROM statistics_meta WHERE statistic_id = ?", (ziel,)).fetchone()
        if not da:
            assert neu
            da = (con.execute("INSERT INTO statistics_meta (statistic_id, source, unit_of_measurement, unit_class, has_sum, name, mean_type) VALUES (?, ?, ?, ?, ?, ?, ?)",
                              (ziel, neu["source"], neu["statistics_unit_of_measurement"], neu["unit_class"], neu["has_sum"], neu["name"], neu["mean_type"])).lastrowid, einheit)
        assert wh.einheit_gleich(da[1], einheit)
        if anheben:
            con.execute("UPDATE statistics SET sum = sum + ? WHERE metadata_id = ? AND start_ts >= ?", (anheben[1], da[0], anheben[0]))
        _schreibe(con, da[0], [dict(zip(("start_ts", *wh.FELDER[art]), w, strict=True)) for w in werte])
        con.commit()
        con.close()


def _vergleiche(q: str, z: str, ziel: str, quelle: str, ha: dict[str, Any] | None, winkel: bool = True, **paar: Any) -> dict[str, Any]:
    qc, zc = sqlite3.connect(q), sqlite3.connect(z)
    try:
        erg = wh.vergleiche(qc, zc, {"ziel": ziel, "quelle": quelle, **paar}, ha, None, {}, JETZT, True, lambda: winkel)
        if erg["rahmen"]:
            wh.vorschau(qc, zc, erg)
        return erg
    finally:
        qc.close()
        zc.close()


def _uebernimm(tmp_path: Path, q: str, z: str, erg: dict[str, Any]) -> dict[str, Any]:
    assert erg["sperre"] is None
    json.dumps(erg)
    lauf = wh.Uebernahme([erg], lambda: sqlite3.connect(q), z, str(tmp_path / "p.json"), str(tmp_path / "alt"), "t",
                         {"art": "backup", "backup": None}, lambda _abbruch: None, _Dienst(z))
    lauf.fuehre_aus()
    return lauf.lauf["paare"][0]


def _inhalt(pfad: str, sid: str, *spalten: str) -> list[tuple[Any, ...]]:
    con = sqlite3.connect(pfad)
    try:
        return [(round((t - T0) / H), *w) for t, *w in con.execute(
            f"SELECT s.start_ts, {', '.join('s.' + x for x in spalten)} FROM statistics s JOIN statistics_meta m ON s.metadata_id = m.id WHERE m.statistic_id = ? ORDER BY 1", (sid,))]
    finally:
        con.close()


@pytest.mark.parametrize(("von", "nach", "klasse", "wert", "soll"), [
    pytest.param("°F", "°C", None, 212.0, 100.0, id="fahrenheit"),
    pytest.param("K", "°F", "temperature", 273.15, 32.0, id="kelvin"),
    pytest.param("K", "°F", "temperature_delta", 10.0, 18.0, id="differenz_ohne_versatz"),
    pytest.param("Wh", "kWh", "energy", 1500.0, 1.5, id="energie"),
    pytest.param("ppb", "ppm", None, 1000.0, 1.0, id="ppb"),
    pytest.param("\u00b5A", "A", None, 1e6, 1.0, id="altes_mikrozeichen"),
    pytest.param("μg/m³", "ppb", "ozone", 1.995417451768, 1.0, id="gas"),
])
def test_umrechnung(von: str, nach: str, klasse: str | None, wert: float, soll: float) -> None:
    faktor, versatz = einheiten.umrechnung(von, nach, klasse)
    assert wert * faktor + versatz == pytest.approx(soll)


@pytest.mark.parametrize(("von", "nach"), [("°C", "hPa"), ("μg/m³", "ppb"), (None, "%"), ("EUR", "USD")])
def test_nicht_umrechenbar(von: str | None, nach: str) -> None:
    assert einheiten.umrechnung(von, nach) is None


def test_messwerte_in_die_einheit_des_ziels(tmp_path: Path) -> None:
    q = _db(tmp_path / "q.db", {"sensor.a": ({"unit_of_measurement": "°F"}, [{"start_ts": h, "mean": 68.0, "min": 50.0, "max": 86.0} for h in range(5)])})
    z = _db(tmp_path / "z.db", {"sensor.a": ({}, [{"start_ts": 4, "mean": 1.0, "min": 1.0, "max": 1.0}])})
    erg = _vergleiche(q, z, "sensor.a", "sensor.a", HA)
    assert (erg["einheit"], erg["q"]["einheit"], erg["fehlend"]) == ("°C", "°F", 4)
    _uebernimm(tmp_path, q, z, erg)
    assert _inhalt(z, "sensor.a", "mean", "min", "max") == [*((h, pytest.approx(20.0), pytest.approx(10.0), pytest.approx(30.0)) for h in range(4)), (4, 1.0, 1.0, 1.0)]


def test_zaehler_in_die_einheit_des_ziels(tmp_path: Path) -> None:
    """1 kWh je Stunde, in der Quelle in Wh; das Ziel zählt nahtlos weiter."""
    q = _db(tmp_path / "q.db", {"sensor.a": ({"unit_of_measurement": "Wh", "has_sum": 1, "mean_type": 0}, [{"start_ts": h, "state": 5000.0 + 1000 * h, "sum": 1000.0 * h} for h in range(11)])})
    z = _db(tmp_path / "z.db", {"sensor.a": ({"unit_of_measurement": "kWh", "has_sum": 1, "mean_type": 0}, [{"start_ts": h, "state": 5.0 + h, "sum": 1.0 * h} for h in range(10, 20)])})
    _uebernimm(tmp_path, q, z, _vergleiche(q, z, "sensor.a", "sensor.a", {**HA, "state_class": "total"}))
    zeilen = _inhalt(z, "sensor.a", "state", "sum")
    assert [b[2] - a[2] for a, b in zip(zeilen, zeilen[1:])] == pytest.approx([1.0] * 19) and [w[1] for w in zeilen] == pytest.approx([5.0 + h for h in range(20)])


WIND = {"unit_of_measurement": "°", "mean_type": 2}


def _wind(stunden: range, mittel: float, gewicht: float) -> list[Zeile]:
    return [{"start_ts": h, "mean": mittel, "mean_weight": gewicht} for h in stunden]


def test_winkel_ersetzen_und_zurueck(tmp_path: Path) -> None:
    q = _db(tmp_path / "q.db", {"sensor.w": (WIND, _wind(range(10), 350.0, 3000.0))})
    z = _db(tmp_path / "z.db", {"sensor.w": (WIND, _wind(range(5, 15), 10.0, 1500.0))})
    vorher = _inhalt(z, "sensor.w", "mean", "mean_weight")
    eintrag = _uebernimm(tmp_path, q, z, _vergleiche(q, z, "sensor.w", "sensor.w", HA, ersetzen=True))
    assert _inhalt(z, "sensor.w", "mean", "mean_weight") == [(h, 350.0, 3000.0) if h < 10 else (h, 10.0, 1500.0) for h in range(15)]
    start = wh.lade(str(tmp_path / "p.json"))["laeufe"][0]["start"]
    wh.Rueckgaengig(start, eintrag, z, str(tmp_path / "p.json"), str(tmp_path / "alt"), "t", lambda _abbruch: None, _Dienst(z)).fuehre_aus()
    assert _inhalt(z, "sensor.w", "mean", "mean_weight")[5:] == vorher


@pytest.mark.parametrize(("ziel", "winkel", "text"), [
    pytest.param(WIND, False, "neuere Version der Integration", id="alte_integration"),
    pytest.param({}, True, "Winkel und normale Mittelwerte", id="gemischt"),
])
def test_winkel_abgelehnt(tmp_path: Path, ziel: dict[str, Any], winkel: bool, text: str) -> None:
    q = _db(tmp_path / "q.db", {"sensor.w": (WIND, _wind(range(5), 1.0, 1.0))})
    z = _db(tmp_path / "z.db", {"sensor.w": (ziel, [{"start_ts": 9, "mean": 1.0}])})
    assert text in _vergleiche(q, z, "sensor.w", "sensor.w", HA, winkel)["sperre"]


def test_winkel_ohne_vorhandene_statistik(tmp_path: Path) -> None:
    q, z = _db(tmp_path / "q.db", {"sensor.w": (WIND, _wind(range(5), 1.0, 1.0))}), _db(tmp_path / "z.db", {})
    ha = {**HA, "state_class": "measurement_angle", "einheit": "°"}
    erg = _vergleiche(q, z, "sensor.w", "sensor.w", ha)
    assert (erg["sperre"], erg["fehlend"], erg["art"], erg["neu"]) == (None, 5, wh.WINKEL, None)
    assert "neuere Version" in wh.ziel_sperre("sensor.w", None, ha, winkel=lambda: False)


@pytest.mark.parametrize(("werte", "soll"), [
    pytest.param([(350.0, 1.0), (10.0, 1.0)], 0.0, id="ueber_norden"),
    pytest.param([(0.0, 3.0), (90.0, 0.0)], 0.0, id="gewichtet"),
    pytest.param([(80.0, None), (100.0, None)], 90.0, id="ohne_gewichtung"),
])
def test_mittlere_richtung(werte: list[tuple[float, float | None]], soll: float) -> None:
    mittel = wh._richtung([[0.0, w, None, None, g] for w, g in werte])
    assert min(mittel, 360 - mittel) == pytest.approx(min(soll, 360 - soll), abs=1e-3)


def _zaehlzeilen(stunden: range, summe: float = 0.0) -> list[Zeile]:
    """Wie Tibber: state ist der Verbrauch der Stunde, nicht der Zählerstand."""
    return [{"start_ts": h, "state": 1.0 + h % 3, "sum": summe + 2.0 * (h - stunden.start + 1)} for h in stunden]


EXTERN = {"source": "tibber", "unit_of_measurement": "kWh", "unit_class": "energy", "has_sum": 1, "mean_type": 0, "name": "Verbrauch"}


def test_externe_statistik_neu_anlegen(tmp_path: Path) -> None:
    q, z = _db(tmp_path / "q.db", {"tibber:verbrauch": (EXTERN, _zaehlzeilen(range(20)))}), _db(tmp_path / "z.db", {})
    erg = _vergleiche(q, z, "tibber:verbrauch", "tibber:verbrauch", None)
    assert (erg["extern"], erg["ohne_entitaet"], erg["neu"]["source"], erg["neu"]["name"]) == (True, False, "tibber", "Verbrauch")
    _uebernimm(tmp_path, q, z, erg)
    assert _inhalt(z, "tibber:verbrauch", "state", "sum") == _inhalt(q, "tibber:verbrauch", "state", "sum")


@pytest.mark.parametrize("stunden", [pytest.param(range(30, 40), id="davor"), pytest.param(range(0, 5), id="danach")])
def test_externe_statistik_ergaenzen(tmp_path: Path, stunden: range) -> None:
    """Jede Stunde behält ihren Verbrauch, state kommt unverändert an, auch wenn HA nach den ergänzten Stunden nichts mehr hat."""
    q = _db(tmp_path / "q.db", {"tibber:v": (EXTERN, _zaehlzeilen(range(40)))})
    z = _db(tmp_path / "z.db", {"tibber:v": (EXTERN, _zaehlzeilen(stunden))})
    _uebernimm(tmp_path, q, z, _vergleiche(q, z, "tibber:v", "tibber:v", None))
    zeilen = _inhalt(z, "tibber:v", "state", "sum")
    assert [w[:2] for w in zeilen] == [(h, 1.0 + h % 3) for h in range(40)]
    assert [b[2] - a[2] for a, b in zip(zeilen, zeilen[1:])] == pytest.approx([2.0] * 39)


def test_externe_statistik_ersetzen_und_zurueck(tmp_path: Path) -> None:
    q = _db(tmp_path / "q.db", {"tibber:v": (EXTERN, _zaehlzeilen(range(20)))})
    z = _db(tmp_path / "z.db", {"tibber:v": (EXTERN, [{"start_ts": h, "state": None, "sum": 5.0 * h} for h in range(20)])})
    vorher = _inhalt(z, "tibber:v", "state", "sum")
    eintrag = _uebernimm(tmp_path, q, z, _vergleiche(q, z, "tibber:v", "tibber:v", None, ersetzen=True))
    assert _inhalt(z, "tibber:v", "state") == _inhalt(q, "tibber:v", "state")
    start = wh.lade(str(tmp_path / "p.json"))["laeufe"][0]["start"]
    wh.Rueckgaengig(start, eintrag, z, str(tmp_path / "p.json"), str(tmp_path / "alt"), "t", lambda _abbruch: None, _Dienst(z)).fuehre_aus()
    nachher = _inhalt(z, "tibber:v", "state", "sum")
    assert [w[1] for w in nachher] == [None] * 20
    assert [b[2] - a[2] for a, b in zip(nachher, nachher[1:])] == pytest.approx([b[2] - a[2] for a, b in zip(vorher, vorher[1:])])


def test_extern_und_entitaet_nicht_mischen(tmp_path: Path) -> None:
    zaehler = {"unit_of_measurement": "kWh", "has_sum": 1, "mean_type": 0}
    pfad = _db(tmp_path / "a.db", {"tibber:v": (EXTERN, _zaehlzeilen(range(5))), "sensor.z": (zaehler, _zaehlzeilen(range(9, 20)))})
    assert _vergleiche(pfad, pfad, "sensor.z", "tibber:v", HA)["sperre"] == wh.SPERRE_EXTERN
    con = sqlite3.connect(pfad)
    assert wh.quellen(con, con, "sensor.z", "", {}, False)["treffer"] == wh.quellen(con, con, "tibber:v", "", {}, False)["treffer"] == []
    con.close()


@pytest.mark.parametrize("meta", [pytest.param({}, id="messwert"), pytest.param(WIND, id="winkel"), pytest.param({"has_sum": 1, "mean_type": 0, "unit_of_measurement": "kWh"}, id="zaehler")])
def test_geloeschte_entitaet(tmp_path: Path, meta: dict[str, Any]) -> None:
    werte = [{"start_ts": h, "mean": 5.0, "min": None, "max": None, "mean_weight": 1.0, "state": 100.0 + h, "sum": 1.0 * h} for h in range(9)]
    q, z = _db(tmp_path / "q.db", {"sensor.weg": (meta, werte)}), _db(tmp_path / "z.db", {})
    erg = _vergleiche(q, z, "sensor.weg", "sensor.weg", None)
    assert (erg["ohne_entitaet"], erg["fehlend"], erg["neu"]["statistic_id"]) == (True, 9, "sensor.weg")
    _uebernimm(tmp_path, q, z, erg)
    felder = wh.FELDER[erg["art"]]
    assert _inhalt(z, "sensor.weg", *felder) == _inhalt(q, "sensor.weg", *felder)
    assert "fehlt nichts" in _vergleiche(q, z, "sensor.weg", "sensor.weg", None)["sperre"]


def test_nur_in_quelle(tmp_path: Path) -> None:
    pfad = _db(tmp_path / "q.db", {"sensor.da": ({}, _wind(range(3), 1.0, 1.0)), "sensor.weg": ({}, _wind(range(3), 1.0, 1.0)), "tibber:v": (EXTERN, _zaehlzeilen(range(3))),
                                   "sensor.leer": ({}, []), "sensor.ohne": ({"mean_type": 0}, _wind(range(3), 1.0, 1.0))})
    con = sqlite3.connect(pfad)
    assert [(w["entity_id"], w["extern"]) for w in wh.nur_in_quelle(con, {"sensor.da"})] == [("sensor.weg", False), ("tibber:v", True)]
    con.close()


class _Ws:
    """Antwortet auf die Frage nach den Metadaten mit `meta`, sonst nur mit Erfolg."""

    def __init__(self, meta: list[dict[str, Any]]) -> None:
        self.meta, self.gesendet, self.antworten = meta, [], [{"type": "auth_required"}, {"type": "auth_ok"}]

    async def send_json(self, daten: dict[str, Any]) -> None:
        self.gesendet.append(json.loads(json.dumps(daten)))
        if "id" in daten:
            self.antworten.append({"id": daten["id"], "success": True, "result": self.meta})

    async def receive_json(self) -> dict[str, Any]:
        return self.antworten.pop(0)


def test_winkel_gehen_an_die_integration() -> None:
    ws = _Ws([{"statistic_id": "sensor.w", "source": "recorder", "name": None, "has_sum": False, "mean_type": 2, "unit_class": None, "statistics_unit_of_measurement": "°"}])
    asyncio.run(wh.importiere(ws, "t", "sensor.w", "°", [[T0, 350.0, None, None, 1800.0]], wh.WINKEL))
    ruf = ws.gesendet[-1]
    assert (ruf["type"], ruf["domain"], ruf["service"]) == ("call_service", "rs_db_hygiene", "winkel_importieren")
    assert ruf["service_data"]["stats"] == [{"start": wh._zeitpunkt(T0), "mean": 350.0, "mean_weight": 1800.0}]


def test_neue_statistik_mit_metadaten_der_quelle() -> None:
    neu = {"statistic_id": "tibber:v", "source": "tibber", "name": "V", "has_sum": True, "mean_type": 0, "unit_class": "energy", "statistics_unit_of_measurement": "kWh"}
    ws = _Ws([])
    asyncio.run(wh.importiere(ws, "t", "tibber:v", "kWh", [[T0, 1.0, 5.0, None]], wh.ZAEHLER, neu=neu))
    assert ws.gesendet[-1]["metadata"] == {"statistic_id": "tibber:v", "source": "tibber", "name": "V", "has_sum": True, "mean_type": 0, "unit_class": "energy", "unit_of_measurement": "kWh"}
    with pytest.raises(wh.QuelleFehler, match="hat sich seit der Prüfung geändert"):
        asyncio.run(wh.importiere(_Ws([]), "t", "tibber:v", "kWh", [[T0, 1.0, 5.0, None]], wh.ZAEHLER))


@pytest.mark.parametrize(("meta", "frueher", "heute"), [
    pytest.param({"has_sum": 1, "mean_type": 0, "unit_of_measurement": "kWh"}, {"mean": 0.08}, {"state": 1.0, "sum": 1.0}, id="messwert wurde zaehler"),
    pytest.param({}, {"state": 1.0, "sum": 1.0}, {"mean": 20.0}, id="zaehler wurde messwert"),
])
def test_stunden_ohne_passenden_wert_werden_gezaehlt(tmp_path: Path, meta: dict[str, Any], frueher: Zeile, heute: Zeile) -> None:
    zeilen = [{"start_ts": n, **frueher} for n in range(5)] + [{"start_ts": n, **heute} for n in range(5, 12)]
    q, z = _db(tmp_path / "q.db", {"sensor.a": (meta, zeilen)}), _db(tmp_path / "z.db", {})
    paar = {"ziel": "sensor.a", "quelle": "sensor.a"}
    with sqlite3.connect(q) as q_con, sqlite3.connect(z) as z_con:
        alles = wh.vergleiche(q_con, z_con, paar, None, None, {}, JETZT)
        teil = wh.vergleiche(q_con, z_con, {**paar, "von": T0 + 3 * H, "bis": T0 + 8 * H}, None, None, {}, JETZT)
    assert (alles["sperre"], alles["fehlend"], alles["ohne_wert"]) == (None, 7, 5)
    assert (teil["fehlend"], teil["ohne_wert"]) == (4, 2)
