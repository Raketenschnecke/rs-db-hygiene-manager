"""Vorschläge und Bewertung für „Regel erweitern“."""
from __future__ import annotations

from typing import Any

import pytest
import regelcheck
import regeln as rg

SENSOR = "sensor.feuchte"
NACHBAR = "sensor.nachbar"
PKD = 3650


def _regel(rid: str, muster: list[str], typ: str = "entity", *, aktiv: bool = True, **werte: str) -> dict[str, Any]:
    return {"id": rid, "name": rid, "typ": typ, "muster": muster, "aktiv": aktiv, **werte}


STANDARD = _regel(rg.HA_STANDARD_ID, ["*"], "ha_standard", kurzzeit="21d", langzeit="unbegrenzt")


def _entitaet(bestand: dict[str, Any], eid: str = SENSOR, **mehr: Any) -> dict[str, Any]:
    e = {"entity_id": eid, "domain": "sensor", "status": "aktiv", "rows_24h": 10, "lts_rows": 100, "state_class": "measurement",
         "device_id": "d1", "plattform": "mqtt", **mehr}
    erg = rg.Aufloeser(bestand).loese_e(e)
    tage, _hinweise = rg.wirksame_tage(erg, PKD)
    return e | {"werte": {a: {**erg[a], "tage": tage[a]} for a in rg.WERTE}}


def _bewerte(regeln: list[dict[str, Any]], bedarf: dict[str, dict[str, int]] | None = None, **mehr: Any) -> dict[str, dict[str, Any]]:
    bestand = rg.normalisiere({"regeln": [*regeln, STANDARD]})
    ents = [_entitaet(bestand, **mehr), _entitaet(bestand, NACHBAR), _entitaet(bestand, "sensor.integration", device_id="d2"),
            _entitaet(bestand, "sensor.fremd", device_id="d3", plattform="zha")]
    return {r["id"]: r for r in regelcheck.passende_regeln(bestand, ents, [SENSOR], PKD, bedarf)}


def test_vorschlaege_mit_passiven() -> None:
    """Auch passive Regeln zählen; Regeln ohne Entitätenliste kommen nicht vor."""
    r = _bewerte([_regel("R1", [NACHBAR], aktiv=False, kurzzeit="90d"), _regel("R2", ["sensor.*"], "glob", aktiv=False, kurzzeit="90d"),
                  _regel("R3", ["mqtt"], "herkunft", kurzzeit="90d"), _regel("R4", ["sensor.fremd"], kurzzeit="90d")])
    assert {k: (x["geraet"], x["integration"], x["enthalten"]) for k, x in r.items()} == {"R1": (1, 1, 0), "R2": (1, 2, 1), "R4": (0, 0, 0)}


@pytest.mark.parametrize(
    ("werte", "mehr", "verkuerzt", "reicht"),
    [
        pytest.param({"kurzzeit": "90d"}, {}, [], True, id="reicht"),
        pytest.param({"kurzzeit": "1d"}, {}, [("kurzzeit", 21, 1), ("attribute", 21, 1)], False, id="kuerzer-als-heute"),
        pytest.param({"kurzzeit": "3m", "langzeit": "1m"}, {}, [("langzeit", None, 30)], True, id="verkuerzt-langzeit"),
        pytest.param({"kurzzeit": "3m", "langzeit": "1m"}, {"lts_rows": 0}, [], True, id="ohne-langzeitdaten"),
        pytest.param({"langzeit": "unbegrenzt"}, {}, [], False, id="ohne-eigene-kurzzeit"),
        pytest.param({"kurzzeit": "global"}, {}, [], True, id="global"),
        pytest.param({"kurzzeit": "90d", "attribute": "7d"}, {}, [("attribute", 21, 7)], True, id="verkuerzt-attribute"),
    ],
)
def test_wirkung(werte: dict[str, str], mehr: dict[str, Any], verkuerzt: list[tuple[str, int | None, int]], reicht: bool) -> None:
    r = _bewerte([_regel("R1", [NACHBAR], aktiv=False, **werte)], {SENSOR: {"kurzzeit": 30}}, **mehr)["R1"]
    assert ([(x["wert"], x["alt"], x["neu"]) for x in r["verkuerzt"]], r["reicht"]) == (verkuerzt, reicht)


def test_vorrang_und_ohne_bedarf() -> None:
    """Eine Regel weiter vorn bleibt maßgeblich, dahinter ändert sich nichts. Ohne Bedarf gibt es kein Urteil „reicht“."""
    r = _bewerte([_regel("R1", [SENSOR], kurzzeit="60d"), _regel("R2", [NACHBAR], kurzzeit="1d")])
    assert (r["R2"]["verkuerzt"], r["R2"]["reicht"]) == ([], None)


@pytest.mark.parametrize("mehr", [pytest.param({"state_class": "total_increasing"}, id="zaehler"), pytest.param({"status": "verwaist"}, id="verwaist")])
def test_glob_greift_nicht(mehr: dict[str, str]) -> None:
    r = _bewerte([_regel("R1", ["sensor.nach*"], "glob", kurzzeit="1d")], {SENSOR: {"kurzzeit": 30}}, **mehr)["R1"]
    assert (r["verkuerzt"], r["reicht"]) == ([], False)
