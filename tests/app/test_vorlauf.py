"""Löschwarnung zu HA:standard: Die gezählten Entitäten sind genau die des Knopfs „Betroffene Entitäten“."""
from __future__ import annotations

import pytest

import regeln as rg
import warnungen

TAG = 86400
HEUTE = 20_800
JETZT = HEUTE * TAG + TAG // 2
GRENZE = 30
ERSTER_TAG = HEUTE - GRENZE + 1

MORGEN = "sensor.neu_morgen"
SPAETER = "sensor.neu_spaeter"
ALT = "sensor.alt_nachgerueckt"
LAUFEND = "sensor.alt_an_der_grenze"


@pytest.fixture(autouse=True)
def utc(monkeypatch: pytest.MonkeyPatch) -> None:
    """Kalendertage unabhängig von der Zeitzone des Rechners."""
    monkeypatch.setattr(warnungen, "_lokaler_tag", lambda ts: int(ts // TAG))


def entitaet(entity_id: str, erster_tag: int) -> dict[str, object]:
    return {
        "entity_id": entity_id,
        "status": "aktiv",
        "schutz": None,
        "kz_first_ts": erster_tag * TAG + 60,
        "werte": {"kurzzeit": {"regel": rg.HA_STANDARD_ID}},
    }


def pruefe(
    events: list[dict[str, object]] | None = None,
    entitaeten: list[dict[str, object]] | None = None,
) -> list[dict[str, object]]:
    if entitaeten is None:
        entitaeten = [
            entitaet(LAUFEND, HEUTE - GRENZE),
            entitaet(ALT, ERSTER_TAG),
            entitaet(SPAETER, ERSTER_TAG + 4),
            entitaet(MORGEN, ERSTER_TAG),
        ]
    erstellt = {
        LAUFEND: 0.0,
        ALT: 0.0,
        MORGEN: ERSTER_TAG * TAG + 1.0,
        SPAETER: (ERSTER_TAG + 4) * TAG + 1.0,
    }
    return warnungen.vorlauf_pruefung(
        {"purge_keep_days": 365, "auto_purge": False},
        {"entitaeten": entitaeten, "events": events or [], "stand": {"purge_keep_days": 365}},
        {"regeln": [{"id": rg.HA_STANDARD_ID, "aktiv": True, "kurzzeit": "30d", "langzeit": "unbegrenzt"}]},
        jetzt=JETZT,
        erstellt=erstellt,
    )


def test_nur_erste_loeschungen_gehoeren_zur_warnung() -> None:
    """Der nachgerückte älteste Datensatz einer alten Entität liegt im selben Zeitraum, zählt aber nicht."""
    (w,) = pruefe()
    assert w["ids"] == [MORGEN, SPAETER]
    assert w["anzahl_fenster"] == 2
    assert w["anzahl_erster_tag"] == 1
    assert w["anzahl"] == 4


def test_knopf_filtert_auf_die_warnung() -> None:
    (w,) = pruefe()
    assert w["tabelle"] == {"filter": {"liste": "vorlauf:ha_standard:kurzzeit:30"}, "sort": "kz_first_ts"}


def test_text_nennt_morgen_fenster_und_umfang() -> None:
    (w,) = pruefe()
    assert str(w["text"]).startswith("Morgen erste Löschung für 1 Entität (Daten seit ")
    assert "in den nächsten 14 Tagen für insgesamt 2. HA:standard (Kurzzeit 30 Tage) gilt für 4 Entitäten." in str(w["text"])


def test_event_typen_ohne_entitaet_haben_keinen_knopf() -> None:
    (w,) = pruefe(
        events=[{"event_type": "test", "erster_tag": ERSTER_TAG, "regel": rg.HA_STANDARD_ID}],
        entitaeten=[],
    )
    assert w["ids"] == []
    assert w["tabelle"] is None
    assert "für 1 Event-Typ (Daten seit" in str(w["text"])


@pytest.mark.parametrize(
    ("entitaeten", "event_typen", "text"),
    [
        pytest.param(1, 0, "1 Entität", id="einzahl"),
        pytest.param(3609, 0, "3.609 Entitäten", id="tausender"),
        pytest.param(27, 2, "27 Entitäten und 2 Event-Typen", id="beides"),
        pytest.param(0, 1, "1 Event-Typ", id="nur-event"),
        pytest.param(0, 0, "0 Entitäten", id="leer"),
    ],
)
def test_menge_text(entitaeten: int, event_typen: int, text: str) -> None:
    assert warnungen._menge_text(entitaeten, event_typen) == text
