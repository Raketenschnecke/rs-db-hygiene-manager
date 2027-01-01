"""Zeiträume der Dashboard-Karten gegen die Vorhaltezeiten."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import kartenbedarf as kb
import pytest
import regelcheck
import regeln as rg

SENSOR = "sensor.feuchte"


def _entitaet(kurz: int, lang: int | None, lts_rows: int = 100, **mehr: Any) -> dict[str, Any]:
    def wert(tage: int | None) -> dict[str, Any]:
        return {"wert": "x", "anzeige": "x", "tage": tage, "regel": "R1", "muster": SENSOR, "ueberstimmt": []}

    return {"entity_id": SENSOR, "domain": "sensor", "status": "aktiv", "rows_24h": 10, "lts_rows": lts_rows, "nicht_aufgezeichnet": False,
            "werte": {"kurzzeit": wert(kurz), "attribute": wert(kurz), "langzeit": wert(lang)}, **mehr}


@pytest.mark.parametrize(
    ("karte", "erwartet"),
    [
        pytest.param({"type": "history-graph", "entities": [SENSOR]}, (1, "verlauf", True), id="verlauf-vorgabe"),
        pytest.param({"type": "history-graph", "entities": [{"entity": SENSOR}], "hours_to_show": 48}, (2, "verlauf", True), id="verlauf"),
        pytest.param({"type": "statistics-graph", "entities": [SENSOR]}, (30, "langzeit", True), id="statistik-vorgabe"),
        pytest.param({"type": "statistics-graph", "entities": SENSOR, "entity": SENSOR, "period": "5minute", "days_to_show": 3},
                     (3, "kurz", True), id="statistik-5min"),
        pytest.param({"type": "logbook", "target": {"entity_id": SENSOR}, "hours_to_show": 12}, (0.5, "roh", True), id="logbuch"),
        pytest.param({"type": "statistic", "entity": SENSOR, "period": {"calendar": {"period": "week", "offset": -1}}},
                     (14, "langzeit", True), id="kalenderwoche-zurueck"),
        pytest.param({"type": "statistic", "entity": SENSOR, "period": {"rolling_window": {"duration": {"days": 2, "hours": 12}}}},
                     (2.5, "langzeit", True), id="gleitend"),
        pytest.param({"type": "tile", "entity": SENSOR, "features": [{"type": "trend-graph", "hours_to_show": 72}]}, (3, "roh", True), id="kachel"),
        pytest.param({"type": "custom:heatmap", "entity": SENSOR, "days": 62}, (62, "verlauf", False), id="fremdkarte"),
        pytest.param({"type": "vertical-stack", "cards": [{"type": "history-graph", "entities": [SENSOR]}]}, (1, "verlauf", True), id="verschachtelt"),
    ],
)
def test_zeitraum(karte: dict[str, Any], erwartet: tuple[float, str, bool]) -> None:
    (b,) = kb.aus_konfiguration({"views": [{"cards": [karte]}]}, "Test")
    assert (b.entity_id, b.tage, b.quelle, b.sicher) == (SENSOR, *erwartet)


@pytest.mark.parametrize(
    "karte",
    [
        pytest.param({"type": "statistics-graph", "entities": [SENSOR], "energy_date_selection": True}, id="energie-datum"),
        pytest.param({"type": "map", "entities": [SENSOR]}, id="karte-ohne-verlauf"),
        pytest.param({"type": "custom:unbekannt", "entity": SENSOR}, id="fremdkarte-ohne-zeitraum"),
        pytest.param({"type": "custom:neustart", "days": 14}, id="fremdkarte-ohne-entitaet"),
        pytest.param({"type": "custom:wochenplan", "entities": ["calendar.urlaub"], "days": 7}, id="kalender"),
        pytest.param({"type": "history-graph", "entities": [None, 3, {}], "hours_to_show": "x"}, id="unsinn"),
    ],
)
def test_ohne_bedarf(karte: dict[str, Any]) -> None:
    assert not list(kb.aus_konfiguration([karte], "Test"))


@pytest.mark.parametrize(
    ("entitaet", "quelle", "tage", "gemeldet"),
    [
        pytest.param(_entitaet(7, 365), "verlauf", 90, False, id="langzeit-fuellt-auf"),
        pytest.param(_entitaet(7, 7), "verlauf", 90, True, id="langzeit-zu-kurz"),
        pytest.param(_entitaet(30, None, lts_rows=0), "verlauf", 91, True, id="ohne-langzeitdaten"),
        pytest.param(_entitaet(7, None), "kurz", 30, True, id="fuenf-minuten"),
        pytest.param(_entitaet(7, None), "langzeit", 5000, False, id="unbegrenzt"),
        pytest.param(_entitaet(7, 7, lts_rows=0), "langzeit", 90, False, id="karte-ohnehin-leer"),
        pytest.param(_entitaet(7, 7), "roh", 7, False, id="genau-gleich"),
        pytest.param(_entitaet(7, 7, status="geloescht"), "roh", 30, False, id="nicht-aktiv"),
        pytest.param(_entitaet(7, 7, nicht_aufgezeichnet=True), "roh", 30, False, id="nicht-aufgezeichnet"),
    ],
)
def test_zu_kurz(entitaet: dict[str, Any], quelle: str, tage: float, gemeldet: bool) -> None:
    b = kb.Bedarf(SENSOR, tage, quelle, True, "Karte", "Test")
    assert bool(kb.zu_kurz((b,), [entitaet])) is gemeldet


def test_lies_nur_angelegte_dashboards(tmp_path: Path) -> None:
    st = tmp_path / ".storage"
    st.mkdir()
    karte = {"type": "history-graph", "entities": [SENSOR]}
    inhalt = json.dumps({"data": {"config": {"views": [{"cards": [karte]}]}}})
    (st / "lovelace_dashboards").write_text(json.dumps({"data": {"items": [{"id": "wz", "title": "Wohnzimmer"}]}}), encoding="utf-8")
    for name in ("lovelace.wz", "lovelace.wz_20261122.bak", "lovelace.geloescht"):
        (st / name).write_text(inhalt, encoding="utf-8")
    assert [b.ort for b in kb.lies(str(tmp_path))] == ["Wohnzimmer"]


def test_befund_grau_und_ausblendbar() -> None:
    regel = {"id": "R1", "name": "Test", "typ": "entity", "muster": [SENSOR], "aktiv": True, "notiz": "",
             "kurzzeit": "7d", "attribute": None, "langzeit": "1w"}
    bestand = rg.normalisiere({"regeln": [regel]})
    pl = {"entitaeten": [_entitaet(7, 7)], "events": [], "stand": {"purge_keep_days": 3650}}
    kurz = (kb.Bedarf(SENSOR, 12, "langzeit", True, "Pflanzen", "Wohnzimmer"),)
    lang = (*kurz, kb.Bedarf(SENSOR, 90, "langzeit", True, "3 Monate", "Wohnzimmer"))

    def befunde(karten: tuple[kb.Bedarf, ...], ignoriert: tuple[str, ...] = ()) -> list[dict[str, Any]]:
        return [b for b in regelcheck.befunde(pl, bestand, ignoriert, karten=karten)["befunde"] if b["art"] == "karte"]

    (b,) = befunde(kurz)
    assert (b["stufe"], b["regeln"], b["ignoriert"]) == ("grau", ["R1"], False)
    assert befunde(kurz, (b["id"],))[0]["ignoriert"] is True
    assert befunde(lang, (b["id"],))[0]["ignoriert"] is False
    assert not befunde(())
    assert (befunde(lang)[0]["stellen"], befunde(lang)[0]["orte"]) == (2, 1)


def test_verlauf_unter_ha_standard() -> None:
    """Ohne eigene Regel steht ein gemeinsamer Befund bei HA:standard: je Entität und Datenart eine Zeile, einzeln ausblendbar."""
    bestand = rg.normalisiere({"regeln": []})
    e = _entitaet(7, 30, device_id="d1", herkunft="Gerät", plattform="mqtt")
    e["werte"]["kurzzeit"]["regel"] = e["werte"]["langzeit"]["regel"] = rg.HA_STANDARD_ID
    pl = {"entitaeten": [e], "events": [], "stand": {"purge_keep_days": 3650}}
    karten = (kb.Bedarf(SENSOR, 9.5, "roh", True, "Kurz", "Wohnzimmer"), kb.Bedarf(SENSOR, 21, "kurz", True, "Filter", "", "helfer"),
              kb.Bedarf(SENSOR, 90, "langzeit", True, "3 Monate", "Wohnzimmer"))

    def befund(ignoriert: tuple[str, ...] = ()) -> dict[str, Any]:
        (b,) = [b for b in regelcheck.befunde(pl, bestand, ignoriert, karten=karten)["befunde"] if b["art"] in ("verlauf", "karte", "helfer")]
        return b

    b = befund()
    assert (b["art"], b["regeln"], b["kurz"], b["ignoriert"]) == ("verlauf", [rg.HA_STANDARD_ID], "Verlauf zu kurz (2)", False)
    assert [(z["wert"], z["haelt"], z["braucht"], len(z["quellen"])) for z in b["zeilen"]] == [("kurzzeit", 7, 21, 2), ("langzeit", 30, 90, 1)]
    ids = tuple(z["id"] for z in b["zeilen"])
    assert [z["ignoriert"] for z in befund(ids[:1])["zeilen"]] == [True, False]
    assert befund(ids[:1])["ignoriert"] is False
    assert befund(ids)["ignoriert"] is True


def test_link_zur_ansicht() -> None:
    karte = {"type": "history-graph", "entities": [SENSOR], "hours_to_show": 48}
    ansichten = [{"cards": [karte]}, {"path": "keller", "sections": [{"cards": [karte]}]}]
    assert [b.link for b in kb.aus_dashboard({"views": ansichten}, "Haus", "mein-haus")] == ["/mein-haus/0", "/mein-haus/keller"]
