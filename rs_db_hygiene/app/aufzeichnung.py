"""Entitäten, die der Recorder laut include/exclude nicht aufzeichnet – nur zur Anzeige.

HA beantwortet das je Entität über den WebSocket-Befehl recorder/entity_options/get. So gelten immer die Filter, mit denen
der Recorder wirklich läuft; die YAML-Regeln (include, exclude, Globs) müssen hier nicht nachgebaut werden.
"""
from __future__ import annotations

import asyncio
import json
import os
import sqlite3
import time
from typing import Any

import aiohttp

import bericht

URL = "http://supervisor/core/websocket"
BEFEHL = "recorder/entity_options/get"
# HA trennt Verbindungen mit zu vielen offenen Antworten, deshalb in Paketen fragen
PAKET = 500
TIMEOUT_S = 60


class AufzeichnungFehler(Exception):
    """HA hat die Abfrage nicht beantwortet."""


async def melde_an(ws: Any, token: str) -> None:
    """Meldet sich an der offenen WebSocket-Verbindung an."""
    await ws.receive_json()
    await ws.send_json({"type": "auth", "access_token": token})
    if (await ws.receive_json())["type"] != "auth_ok":
        raise AufzeichnungFehler("Anmeldung an der WebSocket-API abgelehnt")


async def frage(ws: Any, token: str, ids: list[str]) -> list[str]:
    """Meldet sich an und liefert die nicht aufgezeichneten entity_ids, sortiert."""
    await melde_an(ws, token)
    nicht = []
    for start in range(0, len(ids), PAKET):
        offen = dict(enumerate(ids[start:start + PAKET], start + 1))
        for nr, eid in offen.items():
            await ws.send_json({"id": nr, "type": BEFEHL, "entity_id": eid})
        while offen:
            antwort = await ws.receive_json()
            eid = offen.pop(antwort["id"])
            if antwort["success"]:
                if antwort["result"]["recording_disabled_by"] is not None:
                    nicht.append(eid)
            elif antwort["error"]["code"] != "invalid_format":      # alte, heute ungültige entity_id: ohne Kennzeichen
                raise AufzeichnungFehler(f"{BEFEHL}: {antwort['error']['code']}")
    return sorted(nicht)


async def _hole(token: str, ids: list[str]) -> list[str]:
    async with asyncio.timeout(TIMEOUT_S), aiohttp.ClientSession() as sitzung, sitzung.ws_connect(URL) as ws:
        return await frage(ws, token, ids)


def ids_in_ha(cache_pfad: str) -> list[str]:
    """Entitäten der letzten Analyse, die es in HA gibt; bei verwaisten erklärt der Filter nichts."""
    con = sqlite3.connect(f"file:{cache_pfad}?mode=ro", uri=True)
    try:
        return [z[0] for z in con.execute("SELECT entity_id FROM entitaet WHERE status IN ('aktiv', 'deaktiviert') ORDER BY 1")]
    finally:
        con.close()


def aktualisiere(pfad: str, cache_pfad: str, token: str) -> int:
    """Fragt HA und speichert das Ergebnis; liefert die Anzahl. Läuft in einem Arbeitsthread ohne Event-Loop."""
    nicht = asyncio.run(_hole(token, ids_in_ha(cache_pfad)))
    bericht.schreibe_json(pfad, {"zeit": time.time(), "nicht": nicht})
    return len(nicht)


def lade(pfad: str) -> set[str]:
    """Gespeicherter Stand; leer, solange es noch keinen gibt."""
    if not os.path.exists(pfad):
        return set()
    with open(pfad, encoding="utf-8") as f:
        return set(json.load(f)["nicht"])
