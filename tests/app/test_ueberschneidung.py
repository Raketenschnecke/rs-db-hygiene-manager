"""Lösungsvorschläge des Regelwerk-Checks, wenn zwei Regeln desselben Typs dieselben Entitäten treffen."""
from __future__ import annotations

from typing import Any

import pytest
import regelcheck as rc
import regeln as rg

START = "sensor.blk_uv_letzter_start"
UV = "sensor.blk_uv_index"
ANDERER = "sensor.keller_letzter_start"


def _regel(rid: str, muster: list[str], kurz: str, lang: str, typ: str = "glob") -> dict[str, Any]:
    return {"id": rid, "name": rid, "typ": typ, "muster": muster, "aktiv": True, "notiz": "",
            "kurzzeit": kurz, "attribute": None, "langzeit": lang}


def _pruefe(*regeln: dict[str, Any], ids: tuple[str, ...] = (START, UV, ANDERER)) -> tuple[dict[str, Any], dict[str, Any]]:
    """Regelwerk und sein Überschneidungs-Befund; die Entitäten sind aufgelöst wie im Probelauf."""
    bestand = rg.normalisiere({"regeln": list(regeln)})
    aufl, ents = rg.Aufloeser(bestand), []
    for eid in ids:
        e: dict[str, Any] = {"entity_id": eid, "status": "aktiv", "rows_24h": 3}
        erg = aufl.loese_e(e)
        tage, _hinweise = rg.wirksame_tage(erg, 3650)
        e["werte"] = {a: {"regel": erg[a]["regel"], "anzeige": rg.anzeige(erg[a]["wert"]), "tage": tage[a],
                          "ueberstimmt": [{**u, "anzeige": rg.anzeige(u["wert"])} for u in erg[a]["ueberstimmt"]]} for a in rg.WERTE}
        ents.append(e)
    daten = rc.befunde({"entitaeten": ents, "stand": {"purge_keep_days": 3650}}, bestand)
    (befund,) = [b for b in daten["befunde"] if b["art"] == "ueberschneidung"]
    return bestand, befund


def _wert(bestand: dict[str, Any], variante: dict[str, Any], eid: str, art: str = "kurzzeit") -> tuple[str, str]:
    x = rg.Aufloeser(rg.normalisiere(rc.anwenden(bestand, variante))).loese(eid)[art]
    return x["regel"], x["wert"]


def test_reihenfolge_aendern() -> None:
    bestand, b = _pruefe(_regel("R82", ["sensor.blk_uv_*"], "14d", "2m"), _regel("R90", ["sensor.xyz"], "9d", "1j"),
                         _regel("R100", ["sensor.*_letzter_start"], "5j", "unbegrenzt"))
    assert (b["stufe"], b["regeln"], b["wahl_pflicht"]) == ("rot", ["R100", "R82"], True)
    v = b["varianten"][0]
    assert v["aenderung"] == {"vor": ["R100", "R82"]}
    assert v["knopf"] == "R100 vor R82 stellen"
    assert [x["entity_id"] for x in v["diff"]["beispiele"]] == [START]
    assert [r["id"] for r in rc.anwenden(bestand, v)["regeln"]][:3] == ["R100", "R82", "R90"]
    assert _wert(bestand, v, START) == ("R100", "5j")
    assert _wert(bestand, v, UV) == ("R82", "14d")
    # Umstellen trifft genau die eine Entität, eine Ausnahme-Regel wäre überflüssig
    assert not any(x["knopf"].endswith("anlegen") for x in b["varianten"])


def test_werte_angleichen_umfasst_alle_abweichenden_werte() -> None:
    bestand, b = _pruefe(_regel("R82", ["sensor.blk_uv_*"], "14d", "2m"), _regel("R100", ["sensor.*_letzter_start"], "5j", "unbegrenzt"))
    v = next(x for x in b["varianten"] if x["titel"].startswith("R82 übernimmt"))
    assert _wert(bestand, v, UV) == ("R82", "5j")
    assert _wert(bestand, v, UV, "langzeit") == ("R82", "unbegrenzt")
    assert b["beispiele"][0]["wert"] == "Kurzzeit"
    assert v["titel"] == "R82 übernimmt Kurzzeit und Langzeit von R100"


@pytest.mark.parametrize(("arten", "text"), [
    pytest.param(["kurzzeit"], "Kurzzeit", id="einer"),
    pytest.param(["kurzzeit", "langzeit"], "Kurzzeit und Langzeit", id="zwei"),
    pytest.param(["attribute", "kurzzeit", "langzeit"], "Kurzzeit, Attribute und Langzeit", id="drei"),
])
def test_aufzaehlung_der_werte(arten: list[str], text: str) -> None:
    assert rc._werte_text(arten) == text


def test_ausnahme_wenn_umstellen_mehr_aendert() -> None:
    """Zwischen den beiden steht R90: R100 ganz nach vorn änderte auch deren Entität."""
    bestand = [_regel("R82", ["sensor.blk_uv_*"], "14d", "2m"), _regel("R90", ["sensor.keller_*"], "30d", "1j"),
               _regel("R100", ["sensor.*_letzter_start", "sensor.frei"], "5j", "unbegrenzt")]
    daten = rg.normalisiere({"regeln": bestand})
    ents = [{"entity_id": i, "status": "aktiv", "rows_24h": 3} for i in (START, UV, ANDERER, "sensor.frei")]
    ctx = {"bestand": daten, "ents": ents, "events": [], "ignoriert": set(), "pkd": 3650}
    nach_id = {r["id"]: r for r in daten["regeln"]}
    umstellen, ausnahme, *_rest = rc._ueberschneidung_varianten(nach_id["R100"], nach_id["R82"], [START], ["kurzzeit"], ctx)
    assert umstellen["diff"]["anzahl"] == 2
    assert ausnahme["diff"]["anzahl"] == 1
    assert _wert(daten, ausnahme, START)[1] == "5j"
    assert _wert(daten, ausnahme, ANDERER) == ("R90", "30d")


@pytest.mark.parametrize("sieger", ["R1", "R2"])
def test_eintrag_entfernen(sieger: str) -> None:
    """Nennt eine Regel die Entität einzeln, genügt es, den Eintrag zu entfernen."""
    bestand, b = _pruefe(_regel("R1", [START, UV], "14d", "2m"), _regel("R2", ["sensor.blk_uv_letzter_*", ANDERER], "5j", "unbegrenzt"))
    v = next(x for x in b["varianten"] if x["titel"].startswith(f"{sieger} soll gelten"))
    assert v["knopf"] == f"Muster aus {'R2' if sieger == 'R1' else 'R1'} entfernen"
    assert _wert(bestand, v, START)[0] == sieger
    assert v["neutral"] is (sieger == "R1")
