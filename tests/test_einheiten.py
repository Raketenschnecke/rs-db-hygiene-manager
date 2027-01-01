"""Die Umrechnungen der App stimmen mit denen von Home Assistant überein."""
from __future__ import annotations

from pathlib import Path
import sys

import pytest
from homeassistant.components.recorder.statistics import UNIT_CLASS_TO_UNIT_CONVERTER

sys.path.insert(0, str(Path(__file__).parents[1] / "rs_db_hygiene" / "app"))

import einheiten  # noqa: E402


@pytest.mark.parametrize(("klasse", "tabelle"), [pytest.param(k, t, id=k) for k, t in {**einheiten.KLASSEN, **einheiten.NUR_MIT_KLASSE}.items()])
def test_wie_home_assistant(klasse: str, tabelle: dict[str, float]) -> None:
    """Jede Einheit in jede andere, mit einem Wert, bei dem auch ein Versatz auffällt."""
    umrechner = UNIT_CLASS_TO_UNIT_CONVERTER[klasse]
    for von in tabelle:
        for nach in tabelle:
            faktor, versatz = einheiten.umrechnung(von, nach, klasse)
            assert 12.5 * faktor + versatz == pytest.approx(umrechner.convert(12.5, von, nach), rel=1e-9, abs=1e-12)
