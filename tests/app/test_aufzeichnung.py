"""Abfrage der Recorder-Filter, Kennzeichen und Filter der App (reiner App-Code, ohne Home Assistant).

Lokal: python -m pytest tests/app --confcutdir=tests/app -c tests/pytest.ini
"""
from __future__ import annotations

from pathlib import Path
import sqlite3
import sys
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).parents[2] / "rs_db_hygiene" / "app"))

import aufzeichnung  # noqa: E402
import spaltenfilter  # noqa: E402

AUS = "sensor.ausgeschlossen"
AN = "sensor.normal"


class FalscherWs:
    """Beantwortet Befehle wie HA, die Antworten eines Pakets in umgekehrter Reihenfolge."""

    def __init__(self, aus: set[str], auth: str = "auth_ok", fehler: dict[str, str] | None = None) -> None:
        self.aus, self.auth, self.fehler = aus, auth, fehler or {}
        self.antworten: list[dict[str, Any]] = [{"type": "auth_required"}]
        self.meiste_offen = 0

    async def send_json(self, m: dict[str, Any]) -> None:
        if m["type"] == "auth":
            self.antworten.append({"type": self.auth})
            return
        assert m["type"] == "recorder/entity_options/get"
        eid = m["entity_id"]
        kopf = {"id": m["id"], "type": "result", "success": eid not in self.fehler}
        inhalt = ({"error": {"code": self.fehler[eid]}} if eid in self.fehler
                  else {"result": {"recording_disabled_by": "user" if eid in self.aus else None}})
        self.antworten.append(kopf | inhalt)
        self.meiste_offen = max(self.meiste_offen, len(self.antworten))

    async def receive_json(self) -> dict[str, Any]:
        return self.antworten.pop()


async def test_nur_ausgeschlossene() -> None:
    assert await aufzeichnung.frage(FalscherWs({AUS}), "t", [AN, AUS]) == [AUS]


async def test_mehrere_pakete(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(aufzeichnung, "PAKET", 3)
    ids = [f"sensor.s{i}" for i in range(8)]
    ws = FalscherWs({"sensor.s0", "sensor.s7"})
    assert await aufzeichnung.frage(ws, "t", ids) == ["sensor.s0", "sensor.s7"]
    assert ws.meiste_offen == 3


async def test_ungueltige_id_wird_uebergangen() -> None:
    ws = FalscherWs({AUS}, fehler={"sensor.Alt": "invalid_format"})
    assert await aufzeichnung.frage(ws, "t", ["sensor.Alt", AUS]) == [AUS]


@pytest.mark.parametrize("ws", [
    pytest.param(FalscherWs(set(), auth="auth_invalid"), id="anmeldung_abgelehnt"),
    pytest.param(FalscherWs(set(), fehler={AN: "unknown_command"}), id="befehl_fehlt"),
])
async def test_fehler(ws: FalscherWs) -> None:
    with pytest.raises(aufzeichnung.AufzeichnungFehler):
        await aufzeichnung.frage(ws, "t", [AN])


def test_ids_ohne_verwaiste(tmp_path: Path) -> None:
    con = sqlite3.connect(tmp_path / "cache.db")
    con.execute("CREATE TABLE entitaet (entity_id TEXT, status TEXT)")
    con.executemany("INSERT INTO entitaet VALUES (?,?)", [
        ("s.a", "aktiv"), ("s.b", "deaktiviert"), ("s.c", "verwaist"), ("s.d", "verwaist_geloescht")])
    con.commit()
    con.close()
    assert aufzeichnung.ids_in_ha(str(tmp_path / "cache.db")) == ["s.a", "s.b"]


def test_lade_ohne_datei(tmp_path: Path) -> None:
    assert aufzeichnung.lade(str(tmp_path / "fehlt.json")) == set()


@pytest.mark.parametrize(("ausdruck", "erwartet"), [
    pytest.param("recex", [AUS], id="nur"),
    pytest.param("!recex", [AN], id="ohne"),
    pytest.param("aktiv", [AN, AUS], id="aktiv"),
])
def test_spaltenfilter(ausdruck: str, erwartet: list[str]) -> None:
    ents = [{"entity_id": AN, "status": "aktiv", "nicht_aufgezeichnet": False}, {"entity_id": AUS, "status": "aktiv", "nicht_aufgezeichnet": True}]
    passt, fehler, _ = spaltenfilter.baue({"f_status": ausdruck})
    assert not fehler
    assert [e["entity_id"] for e in ents if passt(e)] == erwartet


@pytest.mark.parametrize(("status", "erwartet"), [
    pytest.param("aktiv", {"aktiv"}, id="aktiv"),
    pytest.param("deaktiviert", {"deaktiviert"}, id="deaktiviert"),
    pytest.param("verwaist", {"verwaist"}, id="verwaist"),
    pytest.param("verwaist_geloescht", {"verwaist", "verwaist_geloescht"}, id="geloescht"),
])
def test_statusfilter_unveraendert(status: str, erwartet: set[str]) -> None:
    werte = ("aktiv", "deaktiviert", "verwaist", "verwaist_geloescht", "recex")
    assert {w for w in werte if spaltenfilter.baue({"f_status": w})[0]({"status": status})} == erwartet
