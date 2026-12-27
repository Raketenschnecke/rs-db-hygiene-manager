"""Liest die Langzeitstatistik aus einer beschädigten Recorder-Datenbank, ohne SQLite: Seite für Seite direkt aus der Datei.

SQLite bricht an der ersten kaputten Stelle ab und erreicht Zeilen nicht mehr, deren Verzweigungsseite zerstört ist. Hier zählt jede
Datenseite für sich. Die Quelle wird nur gelesen; heraus kommt eine kleine, heile Datenbank mit statistics und statistics_meta.

Stunden- und 5-Minuten-Statistik haben denselben Aufbau. Zu welcher Tabelle eine Seite gehört, sagt der Seitenbaum. Ist er dort zerstört,
entscheiden die Werte; was dann nicht eindeutig ist, bleibt weg und wird gezählt.
"""
from __future__ import annotations

import contextlib
import logging
import math
import os
import re
import sqlite3
import struct
import time
from typing import IO, Any, Callable, Iterable, Iterator

_LOG = logging.getLogger("rettung")

KOPF = b"SQLite format 3\0"
SEITEN = tuple(1 << n for n in range(9, 17))        # erlaubte Seitengrößen, 512 bis 65536
BLATT, ZWEIG = 13, 5                                # Seitenarten von Tabellen
BLOCK = 8 << 20
PROBE = 1 << 16
PROBEN = 48
STUNDE = 3600
FRUEHESTENS = 1_000_000_000
VERZUG_MAX = 900        # so lange nach dem Ende der Stunde schreibt HA im Normalbetrieb höchstens
GRUPPE_MIN = 100        # ab so vielen Seiten enthielte ein Teilbaum der 5-Minuten-Werte sicher auch andere Minuten
STUNDEN_MIN = 3         # ab so vielen verschiedenen Stunden auf einer Seite lägen bei 5-Minuten-Werten andere Minuten dazwischen
FEHLVERSUCHE = 3        # so viele unpassende Zeilen am Anfang, dann gehört die Seite zu einer anderen Tabelle
PAKET = 50_000
WERTE = ("mean", "mean_weight", "min", "max", "last_reset_ts", "state", "sum")
SPALTEN = ("created_ts", "metadata_id", "start_ts", *WERTE)
META = ("statistic_id", "source", "unit_of_measurement", "unit_class", "has_mean", "has_sum", "name", "mean_type")
NAME = re.compile(r"[a-z0-9_]+[.:][a-z0-9_]+")
_LAENGE = {0: 0, 1: 1, 2: 2, 3: 3, 4: 4, 5: 6, 6: 8, 7: 8, 8: 0, 9: 0}
_DOUBLE = struct.Struct(">d").unpack_from


class NichtRettbar(Exception):
    """Aus der Datei ist nichts zu holen; der Text erscheint in der Oberfläche."""


class Abgebrochen(Exception):
    """Vom User abgebrochen."""


def _varint(b: bytes, p: int) -> tuple[int, int]:
    wert = 0
    for _ in range(8):
        wert = wert << 7 | b[p] & 127
        p += 1
        if b[p - 1] < 128:
            return wert, p
    return wert << 8 | b[p], p + 1


def _zellen(b: bytes, art: int, ab: int = 0) -> tuple[int, ...]:
    """Beginn jeder Zelle einer Seite, leer, wenn die Seite nicht von dieser Art oder ihr Kopf unplausibel ist."""
    if b[ab] != art:
        return ()
    anzahl, kopf = b[ab + 3] << 8 | b[ab + 4], ab + (12 if art == ZWEIG else 8)
    if not anzahl or kopf + 2 * anzahl > len(b):
        return ()
    return struct.unpack_from(f">{anzahl}H", b, kopf)


def _satz(b: bytes, p: int) -> tuple[int, list[Any]]:
    """(rowid, Werte) einer Zelle. Wirft IndexError, ValueError oder struct.error, wenn sie nicht ganz auf der Seite liegt."""
    laenge, p = _varint(b, p)
    rowid, p = _varint(b, p)
    anfang = p
    if anfang + laenge > len(b):
        raise ValueError
    kopf, p = _varint(b, p)
    arten = []
    while p < anfang + kopf:
        art, p = _varint(b, p)
        arten.append(art)
    werte: list[Any] = []
    for art in arten:
        n = _LAENGE[art] if art < 10 else (art - 12) // 2
        if art in (10, 11) or p + n > anfang + laenge:
            raise ValueError
        if art >= 12:
            werte.append(b[p:p + n].decode() if art % 2 else b[p:p + n])
        else:
            werte.append(None if art == 0 else _DOUBLE(b, p)[0] if art == 7 else art - 8 if art > 7 else int.from_bytes(b[p:p + n], "big", signed=True))
        p += n
    return rowid, werte


def _kinder(b: bytes, ab: int = 0) -> list[int]:
    zellen = _zellen(b, ZWEIG, ab)
    if not zellen:
        return [struct.unpack_from(">I", b, ab + 8)[0]] if b[ab] == ZWEIG else []
    return [struct.unpack_from(">I", b, z)[0] for z in zellen if z + 4 <= len(b)] + [struct.unpack_from(">I", b, ab + 8)[0]]


def _plausibel(b: bytes) -> bool:
    zellen = _zellen(b, BLATT)
    return bool(zellen) and all(8 + 2 * len(zellen) <= z < len(b) for z in zellen)


def seitengroesse(f: IO[bytes], groesse: int) -> int | None:
    """Aus dem Dateikopf; ist er zerstört, die Größe, mit der die meisten Stichproben Datenseiten ergeben. None: keine SQLite-Datenbank."""
    f.seek(0)
    kopf = f.read(100)
    if kopf.startswith(KOPF) and len(kopf) == 100:
        wert = struct.unpack_from(">H", kopf, 16)[0]
        if (wert := 65536 if wert == 1 else wert) in SEITEN:
            return wert
    treffer = dict.fromkeys(SEITEN, 0)
    for nr in range(PROBEN):
        f.seek(groesse * nr // PROBEN // PROBE * PROBE)
        b = f.read(PROBE)
        for s in SEITEN:
            treffer[s] += sum(_plausibel(b[a:a + s]) for a in range(0, len(b) - s + 1, s))
    beste = max(SEITEN, key=lambda s: treffer[s])
    return beste if treffer[beste] else None


class _Datei:
    """Einzelne Seiten der Quelle, gezählt ab 1."""

    def __init__(self, f: IO[bytes], groesse: int) -> None:
        self.f, self.bytes = f, groesse
        seite = seitengroesse(f, groesse)
        if seite is None:
            raise NichtRettbar("In dieser Datei ist keine SQLite-Datenbank zu erkennen.")
        self.seite, self.anzahl = seite, groesse // seite

    def lies(self, nr: int) -> bytes:
        self.f.seek((nr - 1) * self.seite)
        return self.f.read(self.seite)

    def baum(self, wurzel: int) -> Iterator[tuple[int, bytes]]:
        """Alle erreichbaren Seiten eines kleinen Baums."""
        offen, gesehen = [wurzel], set()
        while offen:
            nr = offen.pop()
            if nr in gesehen or not 1 <= nr <= self.anzahl:
                continue
            gesehen.add(nr)
            b = self.lies(nr)
            offen += _kinder(b, 100 if nr == 1 else 0)
            yield nr, b

    def freie(self) -> set[int] | None:
        """Unbenutzte Seiten, in denen noch Gelöschtes stehen kann. None, wenn ihre Liste nicht lesbar ist."""
        kopf = self.lies(1)
        if not kopf.startswith(KOPF):
            return None
        stamm, frei = struct.unpack_from(">I", kopf, 32)[0], set()
        while stamm:
            if stamm in frei or stamm > self.anzahl:
                return None
            frei.add(stamm)
            b = self.lies(stamm)
            stamm, n = struct.unpack_from(">II", b)
            if n > self.seite // 4 - 2:
                return None
            blaetter = struct.unpack_from(f">{n}I", b, 8)
            if any(not 1 < s <= self.anzahl for s in blaetter):
                return None
            frei.update(blaetter)
        return frei


def _tabellen(seiten: Iterable[tuple[int, bytes]]) -> dict[str, set[tuple[int, str]]]:
    """{Tabelle: {(Wurzelseite, CREATE-Anweisung)}} aus Seiten von sqlite_master."""
    out: dict[str, set[tuple[int, str]]] = {}
    for nr, b in seiten:
        for z in _zellen(b, BLATT, 100 if nr == 1 else 0):
            with contextlib.suppress(IndexError, ValueError, struct.error):
                _, w = _satz(b, z)
                if len(w) == 5 and w[0] == "table" and w[1] in ("statistics", "statistics_meta", "statistics_short_term") and isinstance(w[3], int) and isinstance(w[4], str):
                    out.setdefault(w[1], set()).add((w[3], w[4]))
    return out


def _spalten(anweisung: str) -> list[str]:
    with contextlib.closing(sqlite3.connect(":memory:")) as con:
        try:
            con.execute(anweisung)
            name = con.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchone()[0]
        except (sqlite3.Error, TypeError) as e:
            raise NichtRettbar("Der Aufbau der Langzeittabellen ist in dieser Datei nicht mehr lesbar.") from e
        return [z[1] for z in con.execute(f'PRAGMA table_info("{name}")')]


def _aufbau(d: _Datei, abbruch: Callable[[], bool]) -> dict[str, tuple[int, list[str]]]:
    """{Tabelle: (Wurzelseite, Spalten)}. Fehlt etwas im Baum von sqlite_master, wird die ganze Datei danach abgesucht; geraten wird nie."""
    noetig = {"statistics", "statistics_meta"}
    gefunden = _tabellen(d.baum(1))
    if not noetig <= gefunden.keys():
        def seiten() -> Iterator[tuple[int, bytes]]:
            for nr in range(1, d.anzahl + 1):
                if not nr % 1000 and abbruch():
                    raise Abgebrochen
                b = d.lies(nr)
                if b[0] == BLATT and b"CREATE TABLE" in b and b"statistics" in b:
                    yield nr, b
        for tabelle, eintraege in _tabellen(seiten()).items():
            gefunden.setdefault(tabelle, eintraege)
    if not noetig <= gefunden.keys():
        raise NichtRettbar("In dieser Datei ist keine Langzeitstatistik von Home Assistant zu finden.")
    if any(len(e) > 1 for e in gefunden.values()):
        raise NichtRettbar("Der Aufbau der Langzeittabellen ist in dieser Datei nicht eindeutig.")
    out = {t: (wurzel, _spalten(sql)) for t, ((wurzel, sql),) in gefunden.items()}
    if not {"metadata_id", "start_ts", "created_ts", "mean"} <= set(out["statistics"][1]) or not {"statistic_id", "source"} <= set(out["statistics_meta"][1]):
        raise NichtRettbar("Die Datenbank hat einen zu alten Aufbau. Lesbar sind Datenbanken ab Home Assistant 2023.3.")
    return out


class _Zeilenleser:
    """Zeilen im Aufbau der Statistiktabellen aus einer Datenseite. Der Plan je Zeilenkopf ist gemerkt, die Datei hat Millionen Zeilen."""

    def __init__(self, spalten: list[str], jetzt: float) -> None:
        self.stellen = [spalten.index(s) if s in spalten else None for s in SPALTEN]
        self.pflicht = max(spalten.index(s) for s in ("created_ts", "metadata_id", "start_ts")) + 1
        self.breite, self.jetzt = len(spalten), jetzt
        self.plaene: dict[bytes, Any] = {}

    def _plan(self, kopf: bytes) -> tuple[list[tuple[int, int]], int] | None:
        """[(Art, Abstand)] je Spalte und Länge der Daten; None, wenn eine Spalte Text enthält oder die id fehlt wie bei keiner Statistikzeile."""
        if kopf[0] or any(a not in _LAENGE for a in kopf):
            return None
        abstand, lage = 0, []
        for art in kopf:
            lage.append((art, abstand))
            abstand += _LAENGE[art]
        # Zeilen von vor einer Erweiterung der Tabelle sind kürzer, die neuen Spalten sind dort leer
        return [lage[i] if i is not None and i < len(lage) else (0, 0) for i in self.stellen], abstand

    def _zeile(self, b: bytes, p: int) -> tuple[Any, ...] | None:
        laenge = b[p]
        p += 1
        if laenge > 127:            # Statistikzeilen haben höchstens rund 100 Byte
            return None
        rowid = 0
        while (byte := b[p]) > 127:
            rowid = rowid << 7 | byte & 127
            p += 1
        rowid = rowid << 7 | byte
        p += 1
        anfang, n = p, b[p] - 1
        if not self.pflicht <= n <= self.breite or anfang + laenge > len(b):
            return None
        kopf = b[p + 1:p + 1 + n]
        plan = self.plaene.get(kopf, False)
        if plan is False:
            plan = self.plaene[kopf] = self._plan(kopf)
        if plan is None or 1 + n + plan[1] != laenge:
            return None
        p += 1 + n
        w = [None if a == 0 else _DOUBLE(b, p + o)[0] if a == 7 else a - 8 if a > 7 else int.from_bytes(b[p + o:p + o + _LAENGE[a]], "big", signed=True)
             for a, o in plan[0]]
        erstellt, meta, start = w[0], w[1], w[2]
        if (erstellt is None or start is None or not isinstance(meta, int) or meta < 1 or not FRUEHESTENS <= start <= self.jetzt or start % 300
                or not all(v is None or math.isfinite(v) for v in w)):
            return None
        return rowid, *w

    def seite(self, b: bytes) -> tuple[list[tuple[Any, ...]], bool]:
        """(Zeilen zur vollen Stunde, ob auch andere Minuten vorkommen). Letzteres gibt es nur in der 5-Minuten-Statistik."""
        zeilen, fehler, kurz = [], 0, False
        for z in _zellen(b, BLATT):
            try:
                zeile = self._zeile(b, z)
            except (IndexError, struct.error):
                zeile = None
            if zeile is None:
                fehler += 1
                if fehler >= FEHLVERSUCHE and not zeilen and not kurz:
                    break
            elif zeile[3] % STUNDE:
                kurz = True
            else:
                zeilen.append(zeile)
        return zeilen, kurz


def _namen(b: bytes, spalten: list[str], ab: int = 0) -> Iterator[tuple[Any, ...]]:
    """(id, *META) der brauchbaren Zeilen von statistics_meta auf einer Seite"""
    for z in _zellen(b, BLATT, ab):
        try:
            nr, w = _satz(b, z)
        except (IndexError, ValueError, struct.error):
            continue
        if len(w) > len(spalten) or not w or w[0] is not None:
            continue
        m = dict(zip(spalten, w))
        sid, quelle = m.get("statistic_id"), m.get("source")
        if not isinstance(sid, str) or not isinstance(quelle, str) or not NAME.fullmatch(sid) or (quelle != "recorder" and not sid.startswith(quelle + ":")):
            continue
        if any(not isinstance(m.get(k), (str, type(None))) for k in ("unit_of_measurement", "unit_class", "name")) or m.get("has_sum") not in (None, 0, 1) \
                or m.get("has_mean") not in (None, 0, 1) or m.get("mean_type") not in (None, 0, 1, 2):
            continue
        if m.get("mean_type") is None:      # Zeile von vor der Einführung der Spalte
            m["mean_type"] = m.get("has_mean") or 0
        yield nr, *(m.get(k) for k in META)


def _erreichbar(zweige: dict[int, list[int]], wurzel: int | None) -> set[int]:
    offen, da = [wurzel] if wurzel else [], set()
    while offen:
        nr = offen.pop()
        if nr not in da:
            da.add(nr)
            offen += zweige.get(nr, ())
    return da


class _Zuordnung:
    """Welche Seiten mit Zeilen zur vollen Stunde zur Langzeitstatistik gehören."""

    def __init__(self, zweige: dict[int, list[int]], lang: int, kurz: int | None, andere_minuten: set[int], frei: set[int] | None) -> None:
        self.lang, self.kurz, self.andere, self.frei = _erreichbar(zweige, lang), _erreichbar(zweige, kurz), andere_minuten, frei or set()
        self.kurz -= self.lang      # nach einem Schaden kann ein Baum in den anderen zeigen; die Werte werden ohnehin geprüft
        self.gruppe: set[int] = set()
        kinder = {k for liste in zweige.values() for k in liste}
        for spitze in zweige.keys() - kinder - self.lang - self.kurz:
            teil = _erreichbar(zweige, spitze)
            blaetter = teil - zweige.keys()
            if len(blaetter) < GRUPPE_MIN:
                continue
            if teil & self.andere:
                self.kurz |= teil - self.lang
            else:
                self.gruppe |= teil

    def art(self, nr: int) -> str | None:
        """„baum“, „gruppe“, „einzeln“ oder None, wenn die Seite nicht dazugehört."""
        if nr in self.andere or nr in self.kurz:
            return None
        if nr in self.lang:
            return "baum"
        if nr in self.frei:
            return None
        return "gruppe" if nr in self.gruppe else "einzeln"


def _lies_alles(d: _Datei, con: sqlite3.Connection, aufbau: dict[str, tuple[int, list[str]]], jetzt: float, melde: Callable[[int], None],
                abbruch: Callable[[], bool], pruefe_platz: Callable[[], None]) -> tuple[dict[int, list[int]], set[int]]:
    """Schreibt alle Kandidaten nach roh und lose Namen nach lose. Gibt die Verzweigungen und die Seiten mit anderen Minuten zurück."""
    leser, spalten_meta = _Zeilenleser(aufbau["statistics"][1], jetzt), aufbau["statistics_meta"][1]
    zweige: dict[int, list[int]] = {}
    andere: set[int] = set()
    puffer: list[tuple[Any, ...]] = []
    s = d.seite

    def leere() -> None:
        con.executemany(f"INSERT INTO roh VALUES ({','.join('?' * (len(SPALTEN) + 2))})", puffer)
        puffer.clear()
        pruefe_platz()

    d.f.seek(0)
    nr = 0
    while block := d.f.read(BLOCK):
        if abbruch():
            raise Abgebrochen
        for a in range(0, len(block) - s + 1, s):
            nr += 1
            if (art := block[a]) == BLATT:
                b = block[a:a + s]
                zeilen, kurz = leser.seite(b)
                if kurz:
                    andere.add(nr)
                elif zeilen:
                    puffer += [(nr, *z) for z in zeilen]
                elif b"recorder" in b:
                    con.executemany(f"INSERT INTO lose VALUES ({','.join('?' * (len(META) + 1))})", _namen(b, spalten_meta))
            elif art == ZWEIG:
                zweige[nr] = [k for k in _kinder(block[a:a + s]) if 1 < k <= d.anzahl]
        if len(puffer) >= PAKET:
            leere()
        melde(min(nr * s, d.bytes))
    leere()
    return zweige, andere


def _schreibe_namen(con: sqlite3.Connection, d: _Datei, wurzel: int, spalten: list[str]) -> None:
    """Namen aus dem Baum gelten; lose Funde füllen nur Lücken. Widersprechen sie sich, bleibt der Name weg."""
    platz = ",".join("?" * (len(META) + 1))
    for nr, b in d.baum(wurzel):
        con.executemany(f"INSERT INTO namen VALUES ({platz})", _namen(b, spalten, 100 if nr == 1 else 0))
    con.execute("INSERT INTO namen SELECT DISTINCT * FROM lose WHERE id NOT IN (SELECT id FROM namen) AND statistic_id NOT IN (SELECT statistic_id FROM namen)")
    con.execute(f"""INSERT INTO statistics_meta (id, {', '.join(META)}) SELECT DISTINCT * FROM namen n
        WHERE NOT EXISTS (SELECT 1 FROM namen x WHERE (x.id = n.id) != (x.statistic_id = n.statistic_id))
        GROUP BY id HAVING COUNT(DISTINCT quote(unit_of_measurement) || quote(has_sum) || quote(mean_type) || quote(has_mean)) = 1""")


def _schreibe_werte(con: sqlite3.Connection, zuordnung: _Zuordnung) -> dict[str, int]:
    """Übernimmt die Zeilen aus roh; zurück kommt, was dabei wegblieb."""
    con.create_function("art", 1, zuordnung.art, deterministic=True)
    con.execute("INSERT INTO seiten SELECT nr, art(nr) FROM (SELECT DISTINCT seite AS nr FROM roh)")
    con.execute("DELETE FROM seiten WHERE art IS NULL")
    con.execute(f"""UPDATE seiten SET art = 'gruppe' WHERE art = 'einzeln'
        AND nr IN (SELECT seite FROM roh GROUP BY seite HAVING COUNT(DISTINCT start_ts) >= {STUNDEN_MIN})""")
    felder = ", ".join(SPALTEN)
    con.execute(f"""INSERT INTO kandidaten SELECT s.art <> 'baum', r.id, {', '.join('r.' + s for s in SPALTEN)} FROM roh r JOIN seiten s ON s.nr = r.seite
        WHERE s.art = 'baum' OR (s.art = 'gruppe' AND r.created_ts - r.start_ts >= {STUNDE}) OR (s.art = 'einzeln' AND r.created_ts - r.start_ts >= {STUNDE} AND r.created_ts - r.start_ts < {STUNDE + VERZUG_MAX})""")
    unklar = con.execute(f"SELECT COUNT(*) FROM roh r JOIN seiten s ON s.nr = r.seite WHERE s.art = 'einzeln' AND r.created_ts - r.start_ts >= {STUNDE + VERZUG_MAX}").fetchone()[0]
    con.execute("CREATE INDEX zwischen.ix_kandidaten ON kandidaten (metadata_id, start_ts, lose)")
    con.execute("""DELETE FROM kandidaten NOT INDEXED WHERE lose AND EXISTS (SELECT 1 FROM kandidaten b
        WHERE b.metadata_id = kandidaten.metadata_id AND b.start_ts = kandidaten.start_ts AND NOT b.lose)""")
    # Erst die Schlüssel allein aus dem Index: Alle Werte in Indexreihenfolge zu lesen, dauert bei Millionen Zeilen Minuten
    con.execute("CREATE TEMP TABLE mehrfach AS SELECT metadata_id, start_ts FROM kandidaten GROUP BY 1, 2 HAVING COUNT(*) > 1")
    con.execute("CREATE INDEX temp.ix_mehrfach ON mehrfach (metadata_id, start_ts)")
    gleich = " AND ".join(f"MIN({w}) IS MAX({w}) AND COUNT({w}) IN (0, COUNT(*))" for w in WERTE)
    con.execute(f"""CREATE TEMP TABLE doppelt AS SELECT k.metadata_id, k.start_ts, {gleich} AS gleich FROM mehrfach m
        CROSS JOIN kandidaten k ON k.metadata_id = m.metadata_id AND k.start_ts = m.start_ts GROUP BY 1, 2""")
    benannt = "SELECT id FROM statistics_meta"
    con.execute(f"""INSERT INTO statistics ({felder}) SELECT {felder} FROM kandidaten k NOT INDEXED WHERE metadata_id IN ({benannt}) AND NOT EXISTS (SELECT 1 FROM mehrfach m
        WHERE m.metadata_id = k.metadata_id AND m.start_ts = k.start_ts)""")
    con.execute(f"""INSERT INTO statistics ({felder}) SELECT {', '.join('k.' + s for s in SPALTEN)} FROM doppelt d
        CROSS JOIN kandidaten k ON k.metadata_id = d.metadata_id AND k.start_ts = d.start_ts WHERE d.gleich AND d.metadata_id IN ({benannt}) GROUP BY k.metadata_id, k.start_ts""")
    return {"unklar": unklar, "widerspruch": con.execute(f"SELECT COUNT(*) FROM doppelt WHERE NOT gleich AND metadata_id IN ({benannt})").fetchone()[0],
            "ohne_namen": con.execute(f"SELECT COUNT(*) FROM (SELECT DISTINCT metadata_id, start_ts FROM kandidaten WHERE metadata_id NOT IN ({benannt}))").fetchone()[0]}


def rette(quelle: str, ziel: str, melde: Callable[[int], None] = lambda _n: None, abbruch: Callable[[], bool] = lambda: False,
          pruefe_platz: Callable[[], None] = lambda: None) -> dict[str, Any]:
    """Liest `quelle` und legt das Lesbare als Datenbank unter `ziel` ab (darf dieselbe Datei sein). Bei einem Fehler bleibt nichts zurück.

    Zurück kommen Zahl der Entitäten und Stunden, Zeitraum und was wegblieb: ohne_namen, widerspruch, unklar."""
    beginn = time.time()
    teil, zwischen = ziel + ".rettung", ziel + ".zwischen"
    os.makedirs(os.path.dirname(ziel), exist_ok=True)
    try:
        for rest in (teil, zwischen):
            if os.path.exists(rest):
                os.remove(rest)
        with open(quelle, "rb") as f, contextlib.closing(sqlite3.connect(teil, isolation_level=None)) as con:
            d = _Datei(f, os.path.getsize(quelle))
            aufbau = _aufbau(d, abbruch)
            con.execute("ATTACH ? AS zwischen", (zwischen,))
            for db in ("main", "zwischen"):
                con.execute(f"PRAGMA {db}.journal_mode = OFF")
                con.execute(f"PRAGMA {db}.synchronous = OFF")
            con.set_progress_handler(lambda: int(abbruch()), 100_000)
            zahlen = ", ".join(f"{s} FLOAT" for s in SPALTEN if s != "metadata_id")
            con.executescript(f"""CREATE TABLE statistics_meta (id INTEGER PRIMARY KEY, {', '.join(META)});
                CREATE TABLE statistics (id INTEGER PRIMARY KEY, metadata_id INTEGER, {zahlen});
                CREATE TABLE zwischen.roh (seite INTEGER, id INTEGER, {', '.join(s + (' INTEGER' if s == 'metadata_id' else ' FLOAT') for s in SPALTEN)});
                CREATE TABLE zwischen.kandidaten (lose INTEGER, id INTEGER, {', '.join(s + (' INTEGER' if s == 'metadata_id' else ' FLOAT') for s in SPALTEN)});
                CREATE TABLE zwischen.seiten (nr INTEGER PRIMARY KEY, art TEXT);
                CREATE TABLE zwischen.lose (id INTEGER, {', '.join(META)});
                CREATE TABLE zwischen.namen (id INTEGER, {', '.join(META)});""")
            con.execute("BEGIN")
            zweige, andere = _lies_alles(d, con, aufbau, beginn, melde, abbruch, pruefe_platz)
            _schreibe_namen(con, d, *aufbau["statistics_meta"])
            frei = d.freie()
            weg = _schreibe_werte(con, _Zuordnung(zweige, aufbau["statistics"][0], aufbau.get("statistics_short_term", (None,))[0], andere, frei))
            con.execute("CREATE UNIQUE INDEX ix_statistics_statistic_id_start_ts ON statistics (metadata_id, start_ts)")
            con.execute("DELETE FROM statistics_meta WHERE id NOT IN (SELECT DISTINCT metadata_id FROM statistics)")
            con.execute("COMMIT")
            pruefe_platz()
            stunden, entitaeten, von, bis = con.execute("SELECT COUNT(*), COUNT(DISTINCT metadata_id), MIN(start_ts), MAX(start_ts) FROM statistics").fetchone()
        if not stunden:
            raise NichtRettbar("In dieser Datei ist keine lesbare Langzeitstatistik mehr.")
        os.chmod(teil, 0o600)
        os.replace(teil, ziel)
    except sqlite3.OperationalError as e:
        if abbruch():
            raise Abgebrochen from e
        raise
    finally:
        for rest in (teil, zwischen):
            if os.path.exists(rest):
                os.remove(rest)
    erg = {"entitaeten": entitaeten, "stunden": stunden, "von": von, "bis": bis, **weg, "geloeschte_moeglich": frei is None}
    _LOG.info("Beschädigte Datenbank gelesen in %.0f s: %s", time.time() - beginn, erg)
    return erg
