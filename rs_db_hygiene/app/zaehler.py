"""Zähler in der Langzeitstatistik: fehlende Stunden so einreihen, dass jede Stunde ihren Verbrauch behält.

Home Assistant zeigt als Verbrauch die Differenz der laufenden Summe zur Zeile davor. Fehlende Stunden schließen deshalb mit ihrer Summe an die
vorhandene Zeile davor an. Hat die Statistik danach neu bei null begonnen (neues Gerät, Statistik gelöscht), müssen alle späteren Summen um einen
festen Betrag steigen, sonst entsteht an der Nahtstelle ein großer negativer Verbrauch. Beim Ergänzen wird nie gesenkt.
Beim Ersetzen vorhandener Stunden verschieben sich die späteren Summen nach oben oder unten, damit die Stunden danach ihren Verbrauch behalten.
Reine Rechnung ohne Datenbank und ohne Home Assistant.
"""
from __future__ import annotations

from bisect import bisect_left
from dataclasses import dataclass, field
import math
from typing import Collection, Sequence

STUNDE = 3600
RUECKSPRUNG_TAGE = 62       # springt der Zählerstand im Schnitt öfter zurück, ist es ein Tages-, Wochen- oder Monatszähler
GENAU = 1e-6

# Eine Stunde: (Beginn, Zählerstand, Summe, letzte Rückstellung)
Zeile = tuple[int, float, float, float | None]


@dataclass
class Plan:
    """neu: Stunden mit angepasster Summe. anheben: (ab, Betrag), alle Summen ab dieser Zeile ändern sich, beim Ersetzen auch nach unten. ohne_anschluss: Stunden, nach denen das Ziel keinen Wert hat."""

    neu: list[Zeile] = field(default_factory=list)
    anheben: list[tuple[int, float]] = field(default_factory=list)
    ohne_anschluss: int = 0


@dataclass
class Fremd:
    """Zusätzliche Angaben zu einer Quelle, die nicht aus Home Assistant stammt (CSV). Ihre Summen haben mit denen des Ziels nichts zu tun.

    ohne_stand: Der Zählerstand ist nur errechnet und mit dem des Ziels nicht vergleichbar. verbrauch: {Stunde: Menge}, wo die Quelle sie nennt."""

    ohne_stand: bool = False
    verbrauch: dict[int, float] = field(default_factory=dict)


def _toleranz(*summen: float) -> float:
    return GENAU * max(1.0, *(abs(s) for s in summen))


class _Verhalten:
    """Was dieser Zähler je Stunde üblicherweise zählt und ob er regelmäßig zurückspringt."""

    def __init__(self, zeilen: Sequence[Zeile]) -> None:
        auf, ab, spruenge = [0.0], [0.0], 0
        for a, b in zip(zeilen, zeilen[1:]):
            summe, stand = b[2] - a[2], b[1] - a[1]
            spruenge += stand < summe - _toleranz(a[2], b[2])
            if b[0] - a[0] != STUNDE:
                continue
            if summe >= 0:
                auf.append(summe)
            elif abs(summe - stand) <= _toleranz(a[2], b[2]):       # Saldozähler laufen auch rückwärts, ein Neubeginn der Summe zählt nicht
                ab.append(-summe)
        self.auf, self.ab = self._grenze(auf), self._grenze(ab)
        dauer = zeilen[-1][0] - zeilen[0][0] if zeilen else 0
        self.springt = spruenge > 1 and spruenge * RUECKSPRUNG_TAGE * 86400 >= dauer

    @staticmethod
    def _grenze(werte: list[float]) -> tuple[float, float]:
        """(Spitze ohne einzelne Ausreißer, Mittel), beide mit Spielraum"""
        werte.sort()
        return 3 * werte[int(.999 * (len(werte) - 1))], 5 * sum(werte) / len(werte)

    def rueckwaerts(self, stunden: float) -> float:
        return self.ab[0] + self.ab[1] * stunden

    def moeglich(self, menge: float, stunden: float) -> bool:
        return -self.rueckwaerts(stunden) - GENAU <= menge <= self.auf[0] + self.auf[1] * stunden + GENAU


def _zuwachs(a: Zeile, b: Zeile, bekannt: float, ersatz: float, verhalten: _Verhalten, gleich: bool) -> float:
    """Verbrauch zwischen zwei Zeilen, von denen eine aus der Quelle und eine aus dem Ziel stammt.
    Der Zählerstand gilt nur, wenn er dazwischen nicht zurückgesprungen ist, die Summe nur bei derselben Statistik."""
    stunden = (b[0] - a[0]) / STUNDE
    if not verhalten.springt and verhalten.moeglich(b[1] - a[1], stunden):
        return b[1] - a[1]
    if gleich and verhalten.moeglich(b[2] - a[2], stunden):
        return b[2] - a[2]
    return bekannt + ersatz


def plane(quelle: Sequence[Zeile], ziel: Sequence[Zeile], danach: Zeile | None, wahl: set[int], gleich: bool, ersetzt: Collection[int] = (),
          offen: bool = False, fremd: Fremd | None = None) -> Plan:
    """Reiht die Stunden `wahl` der Quelle zwischen die vorhandenen des Ziels ein.

    danach: erster 5-Minuten-Wert des Ziels nach seiner letzten Stunde; von ihm zählt HA weiter. gleich: Quelle und Ziel sind dieselbe Entität.
    ersetzt: vorhandene Stunden des Ziels, deren Werte die Quelle überschreibt.
    offen: HA zählt das Ziel nicht selbst weiter (keine Entität dazu), Stunden dürfen deshalb auch am Ende stehen.
    fremd: Die Quelle ist keine Datenbank von Home Assistant.
    Ein zweiter Lauf nach dem Anheben kommt beim Ergänzen ohne weiteres Anheben aus, weil die späteren Summen dann schon hoch genug sind."""
    plan = Plan()
    alle = [*ziel, danach] if danach else list(ziel)
    anker = [w for w in alle if w[0] not in ersetzt]
    davor = {b[0]: a for a, b in zip(alle, alle[1:]) if a[0] in ersetzt}
    zeit_q, zeit_z = [w[0] for w in quelle], [w[0] for w in anker]
    verhalten = _Verhalten(quelle)
    if fremd:
        gleich = False
        verhalten.springt |= fremd.ohne_stand
    genannt = fremd.verbrauch if fremd else {}
    bloecke: dict[int, list[int]] = {}
    for i, w in enumerate(quelle):
        if w[0] in wahl:
            bloecke.setdefault(bisect_left(zeit_z, w[0]), []).append(i)
    hub = 0.0
    for k, block in bloecke.items():
        am_ende = k == len(anker)
        if am_ende and not offen:
            plan.ohne_anschluss = len(block)
            break
        erste, letzte = quelle[block[0]], quelle[block[-1]]
        vor = anker[k - 1] if k else None

        if vor:
            i = bisect_left(zeit_q, vor[0])
            bekannt = erste[2] - quelle[i][2]
            beginn = vor[2] + hub + (bekannt if zeit_q[i] == vor[0] else _zuwachs(vor, erste, genannt.get(erste[0], bekannt), 0.0, verhalten, gleich))
        elif erste[0] in genannt:
            beginn = genannt[erste[0]]
        elif block[0] and erste[0] - quelle[block[0] - 1][0] == STUNDE:
            beginn = erste[2] - quelle[block[0] - 1][2]
        else:       # die allererste Zeile zeigt HA mit ihrer ganzen Summe als Verbrauch
            beginn = erste[2] if verhalten.moeglich(erste[2], 1) else 0.0
        ende = beginn + letzte[2] - erste[2]
        if am_ende:
            plan.neu += [(w[0], w[1], beginn + w[2] - erste[2], w[3]) for w in (quelle[i] for i in block)]
            break

        nach = anker[k]
        i = bisect_left(zeit_q, nach[0] + 1) - 1
        bekannt = quelle[i][2] - letzte[2]
        eigener = nach[2] if not vor and verhalten.moeglich(nach[2], 1) else 0.0
        alt = davor.get(nach[0])
        if alt:     # die Stunde nach dem Ersetzten behält ihren Verbrauch; liegt dazwischen eine Lücke, zählt der Zählerstand der neuen Quelle mehr
            eigener = nach[2] - alt[2]
            rest = eigener - (letzte[2] - quelle[max(0, bisect_left(zeit_q, alt[0] + 1) - 1)][2])
            ersatz = rest - bekannt if rest >= -verhalten.rueckwaerts((nach[0] - letzte[0]) / STUNDE) - GENAU else 0.0
        # gleicher Zählerstand: dieselbe Messung, die Quelle kennt den Verbrauch dieser Stunde. Der bisherige kann von einer falschen Übernahme stammen
        gemessen = zeit_q[i] == nach[0] and math.isclose(quelle[i][1], nach[1], rel_tol=1e-9)
        if alt and not gemessen and alt[0] == letzte[0] and nach[0] - alt[0] <= STUNDE + 300:
            soll = ende + eigener
        else:
            soll = ende + (bekannt if zeit_q[i] == nach[0] else _zuwachs(letzte, nach, bekannt, ersatz if alt else eigener, verhalten, gleich and not alt))

        ist, genau = nach[2] + hub, _toleranz(nach[2] + hub, soll)
        if alt:
            heben = soll - ist
        elif vor:
            heben = soll - ist if ist - ende < -verhalten.rueckwaerts((nach[0] - letzte[0]) / STUNDE) - genau else 0.0
        else:
            heben = max(0.0, soll - ist)
            beginn += max(0.0, ist - soll)
        if abs(heben) > genau:
            plan.anheben.append((nach[0], heben))
            hub += heben
        plan.neu += [(w[0], w[1], beginn + w[2] - erste[2], w[3]) for w in (quelle[i] for i in block)]
    return plan


def verbrauch(ziel: Sequence[Zeile], plan: Plan | None = None) -> dict[int, float]:
    """{Stunde: Verbrauch}, wie Home Assistant ihn nach der Übernahme zeigt; die erste Stunde hat keine Vorgängerin und fehlt."""
    plan = plan or Plan()
    neu = {w[0] for w in plan.neu}
    zeilen = sorted([(w[0], w[2] + math.fsum(b for ab, b in plan.anheben if ab <= w[0])) for w in ziel if w[0] not in neu] + [(w[0], w[2]) for w in plan.neu])
    return {b[0]: b[1] - a[1] for a, b in zip(zeilen, zeilen[1:])}
