"""CSV-Dateien als Importquelle: Format, Fehlermeldungen und der Weg jeder Datenart bis zur fertigen Rechnung."""
from __future__ import annotations

import contextlib
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
import time
from typing import Any, Iterator

import pytest

import backupquelle
import csvquelle
import main
import wiederherstellung as wh
import zaehler

H = 3600
T0 = int(datetime(2024, 7, 1, tzinfo=timezone.utc).timestamp())
JETZT = T0 + 1000 * H


@pytest.fixture(autouse=True)
def ortszeit(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("TZ", "Europe/Berlin")
    time.tzset()
    yield
    monkeypatch.undo()
    time.tzset()


def z(stunde: int) -> str:
    return datetime.fromtimestamp(T0 + stunde * H, tz=timezone.utc).isoformat()


def lies(tmp_path: Path, text: str, arten: dict[str, int] | None = None) -> tuple[dict[str, Any], sqlite3.Connection]:
    (tmp_path / "a.csv").write_bytes(text.encode())
    info = csvquelle.lies(str(tmp_path / "a.csv"), str(tmp_path / "ziel" / "quelle.db"), arten or {})
    return info, wh.oeffne_auszug(str(tmp_path / "ziel" / "quelle.db"))


def fehler(tmp_path: Path, text: str) -> str:
    with pytest.raises(csvquelle.CsvFehler) as e:
        lies(tmp_path, text)
    assert not (tmp_path / "ziel" / "quelle.db").exists() and not list((tmp_path / "ziel").glob("*.teil"))
    return str(e.value)


def test_messwerte(tmp_path: Path) -> None:
    info, con = lies(tmp_path, f"statistic_id,unit,start,mean,min,max\nsensor.a,°C,{z(1)},21.5,20,23\nsensor.a,°C,{z(0)},-1.5e0,,\n\n")
    assert (info["stunden"], info["entitaeten"], info["von"], info["bis"], info["ohne_zeitzone"]) == (2, 1, T0, T0 + H, 0)
    assert wh._werte(con, 1, 0, JETZT) == [[T0, -1.5, None, None], [T0 + H, 21.5, 20, 23]]
    assert wh._art(wh._meta(con, "sensor.a")) == wh.MITTEL


def test_deutsches_excel(tmp_path: Path) -> None:
    info, con = lies(tmp_path, "\ufeffstatistic_id;unit;start;mean\r\nsensor.a;°C;01.07.2024 14:00;21,5\r\nsensor.a;°C;2024-07-01 15:00;22\r\n;;;\r\n")
    assert [w[:2] for w in wh._werte(con, 1, 0, JETZT)] == [[T0 + 12 * H, 21.5], [T0 + 13 * H, 22]]
    assert info["ohne_zeitzone"] == 2


def test_ende_der_sommerzeit_ohne_zeitzone(tmp_path: Path) -> None:
    _, con = lies(tmp_path, "statistic_id,unit,start,mean\n" + "".join(f"sensor.a,W,2023-10-29T{s},{i}\n" for i, s in enumerate(["01:00", "02:00", "02:00", "03:00"])))
    zeiten = [w[0] for w in wh._werte(con, 1, 0, JETZT)]
    assert [b - a for a, b in zip(zeiten, zeiten[1:])] == [H] * 3


def test_uebersprungene_stunde_der_sommerzeit(tmp_path: Path) -> None:
    assert "in dieser Nacht begann die Sommerzeit" in fehler(tmp_path, "statistic_id,unit,start,mean\nsensor.a,W,2024-03-31T02:00,1\n")


@pytest.mark.parametrize(("kopf", "zeile", "text"), [
    ("mean", f"sensor.a,W,{z(0)},1,2", "Fehler in Zeile 2: Die Zeile hat 5 statt 4 Spalten"),
    ("mean", f"sensor.a,W,{z(0)},1.234.5", "Der Wert „1.234.5“ in der Spalte „mean“ ist keine gültige Zahl"),
    ("mean", f"sensor.a,W,{z(0)},nan", "keine gültige Zahl"),
    ("mean", f"sensor.a,W,{z(0)},1e999", "keine gültige Zahl"),
    ("mean", "sensor.a,W,2024-07-01T14:15:00Z,1", "auf der vollen Stunde"),
    ("mean", "sensor.a,W,2024-07-01,1", "kein gültiger Zeitpunkt"),
    ("mean", "sensor.a,W,07/01/2024 14:00,1", "kein gültiger Zeitpunkt"),
    ("mean", "sensor.a,W,2999-07-01T14:00:00Z,1", "liegt in der Zukunft"),
    ("mean", f"sensor.a,W,{z(0)},", "enthält keinen Wert"),
    ("mean", f",W,{z(0)},1", "„statistic_id“ ist leer"),
    ("mean", f"Strom: Haus,W,{z(0)},1", "Doppelpunkt"),
    ("mean,min", f"sensor.a,W,{z(0)},,1", "„mean“ ist leer"),
    ("mean,state", f"sensor.a,W,{z(0)},1,1", "in derselben Zeile"),
    ("mean,state", f"sensor.a,W,{z(0)},1,\nsensor.a,W,{z(1)},,1", "Fehler in Zeile 3: Die Statistik „sensor.a“ hat hier einen Zählerwert"),
    ("mean,state", f"sensor.a,W,{z(0)},,1\nsensor.a,W,{z(1)},1,", "Fehler in Zeile 3: Die Statistik „sensor.a“ hat hier einen Messwert"),
    ("mean", f"sensor.a,W,{z(0)},1\nsensor.a,kW,{z(1)},1", "Zeile 3: Die Statistik „sensor.a“ hat hier eine andere Einheit"),
    ("mean", f"sensor.a,W,{z(0)},1\nsensor.a,W,{z(0)},1", "Zeile 3: Pro Statistik und Stunde darf nur ein Datensatz"),
    ("state,delta", f"sensor.a,kWh,{z(0)},1,\nsensor.a,kWh,{z(1)},,1", "muss in jeder Zeile"),
    ("mean", "", "enthält keine Werte"),
    ("mean,quatsch", "", "unbekannte Spalte in der Kopfzeile: quatsch"),
    ("mean,mean", "", "doppelt"),
    ("min", "", "fehlt eine Spalte mit Werten"),
])
def test_fehler(tmp_path: Path, kopf: str, zeile: str, text: str) -> None:
    assert text in fehler(tmp_path, f"statistic_id,unit,start,{kopf}\n{zeile}\n")


def test_hoechstens_zehn_meldungen_und_keine_halbe_datei(tmp_path: Path) -> None:
    text = fehler(tmp_path, "statistic_id,unit,start,mean\n" + "sensor.a,W,x,1\n" * 50)
    assert text.count("Zeile ") == 10 and "Weitere Zeilen sind nicht geprüft" in text


def test_falscher_zeichensatz(tmp_path: Path) -> None:
    (tmp_path / "a.csv").write_bytes(f"statistic_id;unit;start;mean\nsensor.a;°C;{z(0)};1\n".encode("cp1252"))
    with pytest.raises(csvquelle.CsvFehler, match="UTF-8"):
        csvquelle.lies(str(tmp_path / "a.csv"), str(tmp_path / "q.db"), {})


def test_fehler_laesst_vorige_datenbank_stehen(tmp_path: Path) -> None:
    lies(tmp_path, f"statistic_id,unit,start,mean\nsensor.a,W,{z(0)},1\n")[1].close()
    with pytest.raises(csvquelle.CsvFehler):
        lies(tmp_path, "statistic_id,unit,start,mean\nsensor.a,W,x,1\n")
    assert (tmp_path / "ziel" / "quelle.db").exists()


@pytest.mark.parametrize(("einheit", "gewicht", "arten", "winkel", "erwartet"), [
    ("°", "", {}, True, 3600), ("°", "1200", {}, True, 1200), ("°", "", {"sensor.a": 1}, False, None), ("°", "", {"sensor.a": 2}, True, 3600), ("°C", "", {}, False, None)])
def test_winkel(tmp_path: Path, einheit: str, gewicht: str, arten: dict[str, int], winkel: bool, erwartet: float | None) -> None:
    info, con = lies(tmp_path, f"statistic_id,unit,start,mean,mean_weight\nsensor.a,{einheit},{z(0)},271,{gewicht}\n", arten)
    assert (wh._art(wh._meta(con, "sensor.a")) == wh.WINKEL) == winkel
    assert wh._werte(con, 1, 0, JETZT, wh.WINKEL)[0][4] == erwartet
    assert info["ohne_gewicht"] == (winkel and not gewicht)


def summen(con: sqlite3.Connection) -> list[tuple[float, float]]:
    return [(w[1], w[2]) for w in wh._zaehlerzeilen(con, 1)]


@pytest.mark.parametrize(("staende", "erwartet", "neubeginn"), [
    ([100, 101, 103], [0, 1, 3], 0),
    ([100, 101, 2, 5], [0, 1, 3, 6], 1),            # Zählertausch
    ([100, 101, 100.5, 102], [0, 1, .5, 2], 0),     # Saldozähler läuft etwas zurück
    ([1, -1, -5, 2], [0, -2, -6, 1], 0),            # Stand unter null: läuft sicher rückwärts, nie ein Neubeginn
    ([.8, .9, .1, .4], [0, .1, .2, .5], 1),         # Tageszähler
])
def test_zaehlerstand(tmp_path: Path, staende: list[float], erwartet: list[float], neubeginn: int) -> None:
    info, con = lies(tmp_path, "statistic_id,unit,start,state\n" + "".join(f"sensor.a,kWh,{z(i)},{s}\n" for i, s in enumerate(staende)))
    assert [s for _, s in summen(con)] == pytest.approx(erwartet) and [s for s, _ in summen(con)] == staende
    assert info["neubeginn"] == neubeginn


def test_last_reset_entscheidet(tmp_path: Path) -> None:
    text = "statistic_id,unit,start,state,last_reset\n" + "".join(f"sensor.a,kWh,{z(i)},{s},{z(r)}\n" for i, (s, r) in enumerate([(50, -5), (10, -5), (4, 2), (6, 2)]))
    info, con = lies(tmp_path, text)
    assert [s for _, s in summen(con)] == [0, -40, -36, -34] and info["neubeginn"] == 1
    assert con.execute("SELECT last_reset_ts FROM statistics ORDER BY start_ts").fetchone()[0] == T0 - 5 * H


def test_sum_vor_delta_mit_hinweis(tmp_path: Path) -> None:
    info, con = lies(tmp_path, f"statistic_id,unit,start,state,sum,delta\nsensor.a,kWh,{z(0)},5,100,\nsensor.a,kWh,{z(1)},6,101,1\nsensor.a,kWh,{z(2)},7,102,9\n")
    assert summen(con) == [(5, 100), (6, 101), (7, 102)] and info["widerspruch"] == 1


def _ziel(pfad: Path, werte: dict[int, tuple[float, float]], sid: str = "sensor.a") -> sqlite3.Connection:
    """Laufende Datenbank mit einem Zähler: {Stunde: (Stand, Summe)}"""
    con = sqlite3.connect(pfad)
    felder = "id INTEGER PRIMARY KEY, metadata_id INT, start_ts FLOAT, mean FLOAT, mean_weight FLOAT, min FLOAT, max FLOAT, last_reset_ts FLOAT, state FLOAT, sum FLOAT"
    con.executescript(f"CREATE TABLE statistics_meta (id INTEGER PRIMARY KEY, statistic_id TEXT, source TEXT, unit_of_measurement TEXT, has_sum INT, mean_type INT);"
                      f"CREATE TABLE statistics ({felder}); CREATE TABLE statistics_short_term ({felder});")
    con.execute("INSERT INTO statistics_meta VALUES (1, ?, ?, 'kWh', 1, 0)", (sid, sid.partition(":")[0] if ":" in sid else "recorder"))
    con.executemany("INSERT INTO statistics (metadata_id, start_ts, state, sum) VALUES (1, ?, ?, ?)", [(T0 + h * H, *w) for h, w in werte.items()])
    con.commit()
    return con


def _verbrauch(q: sqlite3.Connection, z_con: sqlite3.Connection, quelle: str = "sensor.a", ziel: str = "sensor.a", **mehr: Any) -> dict[int, float]:
    """Verbrauch je Stunde, wie HA ihn nach der Übernahme zeigt"""
    ha = {"deaktiviert": False, "zustand": "1", "state_class": "total_increasing", "einheit": "kWh"}
    erg = wh.vergleiche(q, z_con, {"ziel": ziel, "quelle": quelle, **mehr}, None if ":" in ziel else ha, None, {}, JETZT)
    assert erg["sperre"] is None, erg["sperre"]
    q_meta, z_meta = wh._meta(q, quelle), wh._meta(z_con, ziel)
    alt, neu, _ = wh._verbrauch(q, z_con, erg, q_meta["id"], z_meta["id"], set(wh._stunden(z_con, z_meta["id"])))
    return {round((t - T0) / H): round(m, 6) for t, m in sorted(alt + neu)}


def _delta(stunden: range, wert: float = .5) -> str:
    return "statistic_id,unit,start,delta\n" + "".join(f"sensor.a,kWh,{z(h)},{wert}\n" for h in stunden)


def test_verbrauch_vor_dem_ersten_wert_des_ziels(tmp_path: Path) -> None:
    z_con = _ziel(tmp_path / "z.db", {h: (5000 + h, h - 9.0) for h in range(10, 14)})
    erg = _verbrauch(lies(tmp_path, _delta(range(5)))[1], z_con)
    assert erg == {1: .5, 2: .5, 3: .5, 4: .5, 10: 1.0, 11: 1, 12: 1, 13: 1}


def test_verbrauch_in_einer_luecke_verliert_keine_stunde(tmp_path: Path) -> None:
    """Der erste Wert nach vorhandenen Stunden muss seinen genannten Verbrauch behalten, obwohl die Quelle davor nichts hat."""
    z_con = _ziel(tmp_path / "z.db", {0: (100, 10), 1: (101, 11), 6: (110, 20)})
    erg = _verbrauch(lies(tmp_path, _delta(range(3, 5)))[1], z_con)
    assert erg == {1: 1, 3: .5, 4: .5, 6: 8}        # zusammen genau die 9, um die das Ziel gestiegen ist


def test_zaehlerstand_schliesst_an_denselben_zaehler_an(tmp_path: Path) -> None:
    z_con = _ziel(tmp_path / "z.db", {h: (100 + h, 7000 + h) for h in range(5, 9)})
    text = "statistic_id,unit,start,state\n" + "".join(f"Bezug,Wh,{z(h)},{(100 + h) * 1000}\n" for h in range(5))
    assert _verbrauch(lies(tmp_path, text)[1], z_con, "Bezug") == {h: 1 for h in range(1, 9)}


def test_ersetzen(tmp_path: Path) -> None:
    z_con = _ziel(tmp_path / "z.db", {h: (100 + h, h) for h in range(1, 8)})
    erg = _verbrauch(lies(tmp_path, _delta(range(3, 6), 2))[1], z_con, ersetzen=True)
    assert erg == {2: 1, 3: 2, 4: 2, 5: 2, 6: 1, 7: 1}


def test_externe_statistik(tmp_path: Path) -> None:
    z_con = _ziel(tmp_path / "z.db", {h: (0, h) for h in range(5, 9)}, "tibber:strom")
    q = lies(tmp_path, _delta(range(5)).replace("sensor.a", "tibber:strom"))[1]
    assert q.execute("SELECT COUNT(state) FROM statistics").fetchone()[0] == 0
    erg = _verbrauch(q, z_con, "tibber:strom", "tibber:strom")
    assert [erg[h] for h in (1, 2, 3, 4, 6, 7, 8)] == [.5] * 4 + [1] * 3


def test_freie_namen_nur_ueber_die_zuordnung(tmp_path: Path) -> None:
    q = lies(tmp_path, f"statistic_id,unit,start,delta\nBezug Haus,Wh,{z(0)},500\nsensor.weg,kWh,{z(0)},1\n")[1]
    assert [e["entity_id"] for e in wh.nur_in_quelle(q, {})] == ["sensor.weg"]
    treffer = wh.quellen(q, _ziel(tmp_path / "z.db", {1: (1, 1)}), "sensor.a", "BEZUG", {}, True)["treffer"]
    assert [t["entity_id"] for t in treffer] == ["Bezug Haus"]


def test_datenbank_als_quelle_bleibt_wie_bisher(tmp_path: Path) -> None:
    con = _ziel(tmp_path / "z.db", {1: (1, 1)})
    assert wh._fremd(con, {"id": 1}) is None and zaehler.plane([], [], None, set(), False).neu == []


def test_auswahl(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(backupquelle, "ORTE", (str(tmp_path),))
    (tmp_path / "tief").mkdir()
    for name, kopf in (("gut.CSV", "statistic_id,unit,start,mean"), ("verlauf.csv", "entity_id,state,last_changed"), ("fremd.csv", "a;b"), ("tief/fremd2.csv", "a;b"), ("tief/leer.csv", "")):
        (tmp_path / name).write_text(kopf + "\n")
    da = backupquelle.finde((str(tmp_path),))
    assert list(da) == [str(tmp_path)]
    liste = da[str(tmp_path)]
    assert liste[0]["name"] == "gut.CSV" and "grund" not in liste[0] and all(b["csv"] for b in liste)
    assert "Verlaufsexport" in next(b["grund"] for b in liste if b["name"] == "verlauf.csv") and len(liste) == 3


def test_lesen_in_der_app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(main, "AUSZUG", str(tmp_path / "ziel" / "quelle.db"))
    monkeypatch.setattr(main, "_wh_arten", lambda: {})
    monkeypatch.setattr(backupquelle, "RESERVE_BYTES", 0)

    def lauf(text: str, bisher: dict[str, Any] | None) -> dict[str, Any]:
        (tmp_path / "a.csv").write_text(text)
        auftrag = main.Z.auszug = {"status": "liest", "start": time.time(), "gelesen": 0, "abbruch": False, "backup": {"db": False, "csv": True, "datum": ""}}
        main._auszug_lesen(auftrag, str(tmp_path / "a.csv"), None, bisher)
        return main.Z.auszug
    gut = lauf(_delta(range(5)), None)
    assert (gut["status"], gut["csv"]["stunden"], gut["backup"]["datum"][:13]) == ("bereit", 5, "2024-07-01T05")
    with contextlib.closing(main._wh_oeffne("backup")) as con:
        assert wh._meta(con, "sensor.a")["zaehler"]
    schlecht = lauf("statistic_id,unit,start,mean\nsensor.a,W,x,1\n", gut)
    assert schlecht["status"] == "bereit" and "Zeile 2" in schlecht["meldung"] and (tmp_path / "ziel" / "quelle.db").exists()
