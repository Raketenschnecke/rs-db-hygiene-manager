"""Zeiträume von Helfern sowie von Abfragen in Automationen und Skripten."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import abfragebedarf as ab
import kartenbedarf as kb
import pytest
import regelcheck

SENSOR = "sensor.feuchte"
AUTOMATION = """- id: '1'
  alias: Andere
  actions: []
- id: '2'
  alias: Wochenmail
  triggers:
  - trigger: time
    at: 04:50:20
  actions:
  - alias: Werte
    variables:
      tage: 35
  - alias: Laden
    action: recorder.get_statistics
    data:
      statistic_ids: {ids}
      start_time: {start}
      period: day
      types:
      - mean
    response_variable: x
  - action: notify.send_message
    data:
      message: '{{{{ x }}}}'
"""
START = "'{{ (today_at() - timedelta(days=tage)).isoformat()\n        }}'"
AUSWAHL = "'{{ states.sensor | selectattr(''entity_id'', ''search'', ''battery'')\n        | map(attribute=''entity_id'') | list }}'"


@pytest.mark.parametrize(
    ("ids", "start", "erwartet"),
    [
        pytest.param(f"\n      - {SENSOR}", START, (SENSOR, 35, True), id="liste-und-variable"),
        pytest.param(SENSOR, "'{{ now() - timedelta(days=1, hours=12) }}'", (SENSOR, 1.5, True), id="feste-zahl"),
        pytest.param(AUSWAHL, START, ("", 35, False), id="auswahl"),
    ],
)
def test_abfrage(ids: str, start: str, erwartet: tuple[str, float, bool]) -> None:
    (b,) = ab.aus_yaml(AUTOMATION.format(ids=ids, start=start), "automations.yaml")
    assert (b.entity_id, b.tage, b.sicher) == erwartet
    assert (b.name, b.ort, b.quelle, b.art) == ("Wochenmail", "automations.yaml", "langzeit", "abfrage")


@pytest.mark.parametrize(
    ("ids", "start"),
    [
        pytest.param(SENSOR, "'{{ now() - timedelta(days=states(''input_number.x'') | int) }}'", id="tage-aus-zustand"),
        pytest.param(SENSOR, "'{{ now() - timedelta(days=unbekannt) }}'", id="variable-unbekannt"),
        pytest.param("'{{ meine_liste }}'", START, id="liste-unbekannt"),
        pytest.param("'{{ states.sensor | map(attribute=''entity_id'') | list }}'", START, id="alle-sensoren"),
    ],
)
def test_abfrage_nicht_erkennbar(ids: str, start: str) -> None:
    assert not list(ab.aus_yaml(AUTOMATION.format(ids=ids, start=start), "automations.yaml"))


def test_skript_mit_verlauf() -> None:
    text = f"""bericht:
  alias: Bericht
  sequence:
    - action: recorder.get_history
      data:
        entity_id: {SENSOR}
        start_time: "{{{{ now() - timedelta(days=20) }}}}"
"""
    (b,) = ab.aus_yaml(text, "scripts.yaml")
    assert (b.entity_id, b.tage, b.quelle, b.name) == (SENSOR, 20, "roh", "Bericht")


@pytest.mark.parametrize(
    ("domain", "optionen", "tage"),
    [
        pytest.param("statistics", {"max_age": {"hours": 36, "minutes": 0}}, 1.5, id="statistics"),
        pytest.param("filter", {"filter": "time_simple_moving_average", "window_size": {"days": 2}}, 2, id="filter-zeitfenster"),
        pytest.param("history_stats", {"start": "{{ today_at() }}", "end": "{{ now() }}"}, 1, id="heute"),
        pytest.param("history_stats", {"start": "{{ now().replace(day=1, hour=0) }}", "duration": {"days": 5}}, 31, id="monat"),
        pytest.param("history_stats", {"end": "{{ now() - timedelta(days=1) }}", "duration": {"days": 7}}, 8, id="dauer-und-ende"),
    ],
)
def test_helfer_oberflaeche(domain: str, optionen: dict[str, Any], tage: float) -> None:
    (b,) = ab.aus_eintraegen([{"domain": domain, "title": "Test", "options": {"entity_id": SENSOR, **optionen}}])
    assert (b.entity_id, b.tage, b.quelle, b.art) == (SENSOR, tage, "roh", "helfer")


@pytest.mark.parametrize(
    "eintrag",
    [
        pytest.param({"domain": "statistics", "options": {"entity_id": SENSOR, "sampling_size": 20}}, id="nur-anzahl"),
        pytest.param({"domain": "filter", "options": {"entity_id": SENSOR, "filter": "outlier", "window_size": 4}}, id="filter-anzahl"),
        pytest.param({"domain": "statistics", "disabled_by": "user", "options": {"entity_id": SENSOR, "max_age": {"days": 9}}}, id="deaktiviert"),
        pytest.param({"domain": "trend", "options": {"entity_id": SENSOR, "sample_duration": 86400}}, id="trend"),
    ],
)
def test_helfer_ohne_bedarf(eintrag: dict[str, Any]) -> None:
    assert not list(ab.aus_eintraegen([eintrag]))


def test_helfer_yaml_ohne_kommentare() -> None:
    text = f"""- platform: statistics
  name: Mittel
  entity_id: {SENSOR}
  max_age:
    days: 3
# - platform: statistics
#   entity_id: sensor.alt
#   max_age:
#     days: 90
- platform: filter
  name: Glatt
  entity_id: {SENSOR}
  filters:
    - filter: time_simple_moving_average
      window_size: "12:00"
"""
    assert [(b.name, b.tage) for b in ab.aus_yaml(text, "sensor.yaml")] == [("Mittel", 3), ("Glatt", 0.5)]


def test_nur_eingebundene_dateien(tmp_path: Path) -> None:
    (tmp_path / "pakete").mkdir()
    (tmp_path / "configuration.yaml").write_text(
        "automation: !include automations.yaml\n# script: !include alt.yaml\nhomeassistant:\n  packages: !include_dir_named pakete\n", encoding="utf-8")
    for name in ("automations.yaml", "alt.yaml", "automations_kopie.yaml", "pakete/heizung.yaml"):
        (tmp_path / name).write_text("", encoding="utf-8")
    dateien = [Path(p).relative_to(tmp_path).as_posix() for p in ab.geladene_dateien(str(tmp_path))]
    assert dateien == ["automations.yaml", "configuration.yaml", "pakete/heizung.yaml"]


def test_auswahl_trifft_nur_passende() -> None:
    def entitaet(eid: str) -> dict[str, Any]:
        wert = {"tage": 30, "regel": "R1"}
        return {"entity_id": eid, "domain": eid.split(".")[0], "status": "aktiv", "lts_rows": 5, "werte": {"kurzzeit": wert, "langzeit": wert}}

    b = kb.Bedarf("", 35, "langzeit", False, "Mail", "automations.yaml", "abfrage", (("domain", "eq", "sensor"), ("entity_id", "search", "battery")))
    out = kb.zu_kurz((b,), [entitaet("sensor.a_battery"), entitaet("binary_sensor.a_battery"), entitaet("sensor.temperatur")])
    assert [s[0].entity_id for s in out["R1"]] == ["sensor.a_battery"]


def test_abfragen_im_befund_zusammengefasst() -> None:
    stellen = [(kb.Bedarf(f"sensor.b{i:02}", 35, "langzeit", False, "Mail", "automations.yaml", "abfrage"), "langzeit", 7) for i in range(20)]
    b = regelcheck._bedarf_befund({"ignoriert": ()}, "R1", "abfrage", stellen)
    assert (b["kurz"], b["stellen"], len(b["gruende"])) == ("Automation liest evtl. mehr", 20, 2)
    assert b["gruende"][0].startswith("„Mail“ in automations.yaml liest möglicherweise 35 Tage, die Langzeit hält 7 Tage: sensor.b00")
    assert b["gruende"][0].endswith("(+8)")


LINK = "/?more-info-entity-id=sensor.mit&more-info-view=settings"


def test_link_zum_helfer() -> None:
    optionen = {"entity_id": SENSOR, "max_age": {"days": 9}}
    eintraege = [{"domain": "statistics", "title": t, "entry_id": i, "options": optionen} for t, i in (("Mit", "a"), ("Ohne", "b"))]
    mit, ohne = ab.aus_eintraegen(eintraege, {"a": "sensor.mit"})
    assert (mit.link, ohne.link) == (LINK, "")
    b = regelcheck._bedarf_befund({"ignoriert": ()}, "R1", "helfer", [(mit, "kurzzeit", 7), (ohne, "kurzzeit", 7)])
    assert (b["links"], len(b["gruende"])) == ([LINK, ""], 3)


@pytest.mark.parametrize(
    ("kopf", "datei", "link"),
    [
        pytest.param("- alias: Mail\n  id: '17'\n  actions:\n", "automations.yaml", "/config/automation/edit/17", id="automation"),
        pytest.param("- alias: Mail\n  actions:\n", "automations.yaml", "", id="ohne-id"),
        pytest.param("- id: '17'\n  alias: Mail\n  actions:\n", "pakete/mail.yaml", "", id="andere-datei"),
        pytest.param("mail:\n  alias: Mail\n  sequence:\n", "scripts.yaml", "/config/script/edit/mail", id="skript"),
    ],
)
def test_link_zum_editor(kopf: str, datei: str, link: str) -> None:
    abfrage = f"""  - action: recorder.get_statistics
    data:
      statistic_ids: {SENSOR}
      start_time: "{{{{ now() - timedelta(days=35) }}}}"
"""
    (b,) = ab.aus_yaml(kopf + abfrage, datei)
    assert (b.name, b.link) == ("Mail", link)


@pytest.mark.parametrize(
    ("art", "wert", "sicher", "text"),
    [
        pytest.param("karte", "kurzzeit", True, "sensor.a: Karte „N“ im Dashboard „O“ zeigt 30 Tage, die Kurzzeit hält 7 Tage", id="karte"),
        pytest.param("karte", "langzeit", False, "sensor.a: Karte „N“ im Dashboard „O“ zeigt möglicherweise 30 Tage, die Langzeit hält 7 Tage",
                     id="karte-unsicher"),
        pytest.param("helfer", "kurzzeit", True, "sensor.a: Helfer „N“ rechnet über 30 Tage, die Kurzzeit hält 7 Tage", id="helfer"),
        pytest.param("abfrage", "langzeit", True, "„N“ in O liest 30 Tage, die Langzeit hält 7 Tage: sensor.a", id="abfrage"),
    ],
)
def test_zeile_je_fundstelle(art: str, wert: str, sicher: bool, text: str) -> None:
    stelle = kb.Bedarf("sensor.a", 30, "roh", sicher, "N", "O", art)
    assert regelcheck._bedarf_zeilen([(stelle, wert, 7)]) == [(text, stelle.link)]
