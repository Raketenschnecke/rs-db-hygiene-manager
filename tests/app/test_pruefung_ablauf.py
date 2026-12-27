"""Wann die App die Datenbank prüft und was ein Schaden sperrt."""
from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

import automatik
import bericht
import db_pruefung
import main

PRUEFE = db_pruefung.pruefe
SCHADEN = {"text": "Tree 5 page 7: btreeInitPage() returns error code 11", "zeit": 1.0}


@pytest.fixture
def merker(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    pfad = tmp_path / "db_pruefung.json"
    monkeypatch.setattr(main, "DB_PRUEFUNG", str(pfad))
    monkeypatch.setattr(main.Z, "job", None)
    monkeypatch.setattr(main.Z, "letzter_fehler", None)
    monkeypatch.setattr(main.Z, "letzter_job", None)
    return pfad


async def _bis_fertig() -> None:
    while main.Z.job:
        await asyncio.sleep(0.01)


@pytest.mark.parametrize(("ausgeloest", "optionen", "voll"), [
    pytest.param("automatik", {}, True, id="aus_ha_ohne_option"),
    pytest.param("automatik", {"vollpruefung": True}, True, id="aus_ha"),
    pytest.param("automatik", {"vollpruefung": False}, False, id="aus_ha_abgeschaltet"),
    pytest.param("manuell", {"vollpruefung": True}, False, id="in_der_app"),
    pytest.param("manuell (Statistik ohne Entität)", {}, False, id="statistik_in_der_app"),
])
def test_art_der_pruefung_je_ausloeser(merker: Path, monkeypatch: pytest.MonkeyPatch, ausgeloest: str, optionen: dict[str, bool], voll: bool) -> None:
    gerufen: list[tuple[bool, bool]] = []
    monkeypatch.setattr(main, "optionen", lambda: optionen)
    monkeypatch.setattr(main.db_pruefung, "pruefe", lambda _db, _m, v, _a, lauf=False: gerufen.append((v, lauf)))
    monkeypatch.setattr(main, "_db_pfad", lambda: "x.db")

    async def job(_art: str, fn: Any, *_a: Any) -> bool:
        fn()
        return False

    def lauf(*_a: Any, db_pruefung: Any, **_k: Any) -> SimpleNamespace:
        return SimpleNamespace(fortschritt={}, fuehre_aus=lambda: db_pruefung(lambda: False))
    monkeypatch.setattr(main, "starte_job", job)
    monkeypatch.setattr(main.loeschen, "Lauf", lauf)
    asyncio.run(main._starte_lauf({"nur_regel": None}, ausgeloest))
    assert gerufen == [(voll, voll)]


def test_schaden_ist_ergebnis_und_kein_fehler(merker: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def kaputt(*_a: Any, **_k: Any) -> None:
        raise db_pruefung.DbSchaden("kaputt")
    monkeypatch.setattr(main.db_pruefung, "pruefe", kaputt)
    monkeypatch.setattr(main.Z, "letzter_fehler", "Analyse: malformed")

    async def ablauf() -> None:
        await main.starte_job("pruefung", main._pruefung_sync)
        await _bis_fertig()
    asyncio.run(ablauf())
    assert main.Z.letzter_job["ergebnis"] == {"schaden": True}
    assert main.Z.letzter_fehler == "Analyse: malformed"


@pytest.mark.parametrize(("fehler", "bleibt"), [
    pytest.param(db_pruefung.DbSchaden("kaputt"), None, id="schaden_im_loeschlauf"),
    pytest.param(OSError("voll"), "Löschlauf: voll", id="anderer_fehler"),
])
def test_gute_pruefung_nimmt_nur_schadensfehler_weg(merker: Path, monkeypatch: pytest.MonkeyPatch, fehler: Exception, bleibt: str | None) -> None:
    def scheitert() -> None:
        raise fehler
    monkeypatch.setattr(main.db_pruefung, "pruefe", lambda *_a, **_k: None)

    async def ablauf() -> None:
        await main.starte_job("loeschen", scheitert)
        await _bis_fertig()
        await main.starte_job("pruefung", main._pruefung_sync)
        await _bis_fertig()
    asyncio.run(ablauf())
    assert main.Z.letzter_fehler == bleibt


def _lang(_db: str, _m: str, _voll: bool, abbruch: Any) -> None:
    while not abbruch():
        db_pruefung.time.sleep(0.01)
    raise db_pruefung.Abgebrochen


def _plan_nach_jobs() -> dict[str, Any]:
    p = {"gruppen": [1], "summe": {}, "purge_keep_days": 10, "analyse_veraltet": None}
    return p | {"sperren_auto": [f"Es läuft bereits: {main._job_fuer_ha()['art']}"] if main._job_fuer_ha() else []}


@pytest.fixture
def ha_lauf(merker: Path, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Löschlauf aus HA mit nachgebildeter Analyse; die Liste nennt, was gestartet ist."""
    gestartet: list[str] = []

    async def plan(*_a: Any) -> dict[str, Any]:
        await asyncio.sleep(0.05)
        await main._nachtpruefung()
        return _plan_nach_jobs()

    async def lauf(_p: dict[str, Any], ausgeloest: str) -> bool:
        gestartet.append(ausgeloest)
        return not main.Z.job
    monkeypatch.setattr(main.Z, "ha_laeufe", 0)
    monkeypatch.setattr(main.Z, "nachtpruefung_offen", True)
    monkeypatch.setattr(main, "optionen", lambda: {"automatik_freigegeben": True})
    monkeypatch.setattr(main, "_integration_kopf", lambda _r: None)
    monkeypatch.setattr(main, "_loesch_plan", plan)
    monkeypatch.setattr(main, "_starte_lauf", lauf)
    monkeypatch.setattr(main, "_analyse_sync", dict)
    monkeypatch.setattr(main, "_bericht_vorberechnen", lambda: None)
    monkeypatch.setattr(main, "_db_pfad", lambda: "x.db")
    monkeypatch.setattr(main.db_pruefung, "pruefe", _lang)
    return gestartet


async def _aus_ha() -> int:
    async def rumpf() -> dict[str, Any]:
        return {}
    return (await main.auto_loeschlauf(SimpleNamespace(json=rumpf))).status


def test_lauf_aus_ha_verdraengt_die_pruefung(ha_lauf: list[str]) -> None:
    async def ablauf() -> None:
        await main._nachtpruefung()
        assert main.Z.job["art"] == "pruefung"
        assert await _aus_ha() == 202
        while main.Z.ha_laeufe:
            await asyncio.sleep(0.01)
    asyncio.run(ablauf())
    assert ha_lauf == ["automatik"] and main.Z.job is None and main.Z.letzter_fehler is None
    assert main.Z.nachtpruefung_offen


def test_pruefung_bei_gemerktem_schaden_weicht_nicht(ha_lauf: list[str], merker: Path) -> None:
    merker.write_text('{"schaden": {"text": "x", "zeit": 1}}', encoding="utf-8")

    async def ablauf() -> None:
        await main._nachtpruefung()
        await main._pruefung_weicht()
        assert main.Z.job["art"] == "pruefung"
        main._PRUEFUNG_STOPP.set()
        await _bis_fertig()
    asyncio.run(ablauf())


@pytest.mark.parametrize(("inhalt", "offen"), [
    pytest.param("{}", False, id="durchgelaufen"),
    pytest.param(f'{{"lauf_voll": {db_pruefung.time.time()}}}', False, id="nicht_mehr_noetig"),
])
def test_nachtpruefung_ist_danach_erledigt(ha_lauf: list[str], merker: Path, monkeypatch: pytest.MonkeyPatch, inhalt: str, offen: bool) -> None:
    merker.write_text(inhalt, encoding="utf-8")
    monkeypatch.setattr(main.db_pruefung, "pruefe", lambda *_a, **_k: None)

    async def ablauf() -> None:
        await main._nachtpruefung()
        await _bis_fertig()
    asyncio.run(ablauf())
    assert main.Z.nachtpruefung_offen is offen


@pytest.mark.parametrize("inhalt", [
    pytest.param("{}", id="ohne_schaden"),
    pytest.param('{"schaden": {"text": "x", "zeit": 1}}', id="mit_schaden"),
])
def test_abgeschaltet_keine_nachtpruefung(ha_lauf: list[str], merker: Path, monkeypatch: pytest.MonkeyPatch, inhalt: str) -> None:
    merker.write_text(inhalt, encoding="utf-8")
    monkeypatch.setattr(main, "optionen", lambda: {"vollpruefung": False})
    asyncio.run(main._nachtpruefung())
    assert main.Z.job is None and not main.Z.nachtpruefung_offen


@pytest.mark.parametrize("voll", [pytest.param(True, id="an"), pytest.param(False, id="abgeschaltet")])
def test_pruefung_nach_gescheiterter_analyse_folgt_der_option(ha_lauf: list[str], monkeypatch: pytest.MonkeyPatch, voll: bool) -> None:
    gerufen: list[bool] = []
    monkeypatch.setattr(main, "optionen", lambda: {"automatik_freigegeben": True, "vollpruefung": voll})
    monkeypatch.setattr(main.db_pruefung, "pruefe", lambda _db, _m, v, _a: gerufen.append(v))
    monkeypatch.setattr(main.loeschen, "protokoll_nicht_gestartet", lambda *_a: None)
    monkeypatch.setattr(main.Z, "letzter_job", {"ok": False})

    async def ablauf() -> None:
        await main._auto_lauf_starten(None, "Test")
        await _bis_fertig()
    asyncio.run(ablauf())
    assert gerufen == [voll] and ha_lauf == []


def test_knopf_prueft_auch_abgeschaltet_voll(ha_lauf: list[str], monkeypatch: pytest.MonkeyPatch) -> None:
    gerufen: list[bool] = []
    monkeypatch.setattr(main, "optionen", lambda: {"vollpruefung": False})
    monkeypatch.setattr(main.db_pruefung, "pruefe", lambda _db, _m, v, _a: gerufen.append(v))

    async def ablauf() -> None:
        await main.job_starten(SimpleNamespace(match_info={"art": "pruefung"}))
        await _bis_fertig()
    asyncio.run(ablauf())
    assert gerufen == [True]


@pytest.mark.parametrize(("inhalt", "noch_kaputt", "gelaufen"), [
    pytest.param('{"schaden": {"text": "x", "zeit": 1}}', False, ["beide"], id="schaden_behoben"),
    pytest.param('{"schaden": {"text": "x", "zeit": 1}}', True, [], id="schaden_besteht_weiter"),
    pytest.param("{}", False, [], id="war_nie_beschaedigt"),
])
def test_analyse_folgt_nur_auf_die_freigabe(ha_lauf: list[str], merker: Path, monkeypatch: pytest.MonkeyPatch, inhalt: str, noch_kaputt: bool, gelaufen: list[str]) -> None:
    merker.write_text(inhalt, encoding="utf-8")
    analysen: list[str] = []
    monkeypatch.setattr(main.db_pruefung, "befund", lambda *_a, **_k: "kaputt" * noch_kaputt or None)
    monkeypatch.setattr(main.db_pruefung, "pruefe", PRUEFE)
    monkeypatch.setattr(main.db_pruefung.analyse, "oeffne_ha_db", lambda _db: SimpleNamespace(close=lambda: None))
    monkeypatch.setattr(main, "_beide_sync", lambda: analysen.append("beide"))

    async def ablauf() -> None:
        await main.job_starten(SimpleNamespace(match_info={"art": "pruefung"}))
        await _bis_fertig()
    asyncio.run(ablauf())
    assert analysen == gelaufen and bool(db_pruefung.schaden(str(merker))) is noch_kaputt


def _status(plan: dict[str, Any] | None, schaden: dict[str, Any] | None) -> dict[str, Any]:
    return automatik.status(plan, None, "Analyse: malformed", {}, 0, 0, {"automatik_freigegeben": True}, [], db_schaden=schaden)


@pytest.mark.parametrize("plan", [
    pytest.param(None, id="ohne_plan"),
    pytest.param({"sperren_auto": [db_pruefung.sperrtext(SCHADEN)], "gruppen": []}, id="mit_plan"),
])
def test_status_fuer_ha_meldet_gesperrt(plan: dict[str, Any] | None) -> None:
    s = _status(plan, SCHADEN)
    assert s["zustand"] == "gesperrt" and s["db_schaden"] == SCHADEN
    assert s["sperren"].count(db_pruefung.sperrtext(SCHADEN)) == 1


def test_statusbericht_wird_rot() -> None:
    b = bericht.baue({"db_schaden": SCHADEN}, 7)
    assert b["ampel"] == "rot" and "beschädigt" in b["ampel_gruende"][0]


@pytest.mark.parametrize(("nach_dem_fund", "kaputt", "schaden_bleibt", "pruefungen"), [
    pytest.param(60, False, False, 1, id="neue_datenbank_ist_heil"),
    pytest.param(60, True, True, 1, id="neue_datenbank_auch_beschaedigt"),
    pytest.param(-60, False, True, 0, id="alter_vorfall"),
])
def test_neu_begonnene_datenbank_wird_gleich_geprueft(merker: Path, monkeypatch: pytest.MonkeyPatch, nach_dem_fund: int, kaputt: bool,
                                                      schaden_bleibt: bool, pruefungen: int) -> None:
    fund = 1_700_000_000.0
    bericht.schreibe_json(str(merker), {"schaden": {**SCHADEN, "zeit": fund, "seit": fund}})
    monkeypatch.setattr(main.backupquelle, "beiseitegelegt", lambda _db: [{"datei": "x", "bytes": 1, "zeit": fund + nach_dem_fund}])
    monkeypatch.setattr(db_pruefung.analyse, "oeffne_ha_db", lambda _db: SimpleNamespace(close=lambda: None))
    gerufen: list[bool] = []

    def befund(_con: Any, abbruch: Any, voll: bool) -> str | None:
        gerufen.append(voll)
        return "kaputt" if kaputt else None
    monkeypatch.setattr(db_pruefung, "befund", befund)

    async def keine_analyse() -> None:
        return None
    monkeypatch.setattr(main, "_analyse_nach_freigabe", keine_analyse)

    async def ablauf() -> None:
        for _ in range(2):          # ein zweiter Durchgang darf nicht noch einmal prüfen
            await main._pruefe_neu_begonnene()
            await _bis_fertig()
    asyncio.run(ablauf())
    assert gerufen == [True] * pruefungen
    assert bool(db_pruefung.schaden(str(merker))) is schaden_bleibt
