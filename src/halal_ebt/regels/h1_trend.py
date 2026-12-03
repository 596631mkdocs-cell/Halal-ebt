"""H1: trendvolgen per maand, long of contant.

De regel, zoals vastgelegd in ``logboek/voorregistraties/H1-trend-goud-zilver.md``:

    Op de laatste handelsdag van elke maand, na het slot: is het rendement over de
    afgelopen twaalf maanden, min de rente over dezelfde periode, positief? Dan de
    komende maand volledig belegd, anders volledig contant.

Het signaal komt uit Moskowitz, Ooi en Pedersen (2012). Long of contant, zonder hefboom
en zonder weging op volatiliteit, is onze vertaling.
"""

from __future__ import annotations

from datetime import date, timedelta

from ..kern import Besluit, tekst_naar_tijd
from . import Regel


def _volgende_werkdag(dag: date) -> date:
    dag += timedelta(days=1)
    while dag.weekday() >= 5:
        dag += timedelta(days=1)
    return dag


def _maanden_terug(maand: tuple[int, int], aantal: int) -> tuple[int, int]:
    teller = maand[0] * 12 + (maand[1] - 1) - aantal
    return teller // 12, teller % 12 + 1


class TrendPerMaand(Regel):
    """Bedoeld voor instrumenten die op werkdagen handelen, met één koers per dag.

    ``rentereeks`` is de naam van een reeks waarnemingen met de korte rente in procent
    per jaar, met een ``periode`` die begint met jaar en maand (``"2026-11"``). Zonder
    rentereeks telt het kale rendement.

    Wanneer valt het besluit? Op de dag waarna de volgende werkdag in een nieuwe maand
    ligt. Is er op die dag geen koers, bijvoorbeeld door een feestdag, dan valt het
    besluit bij de eerste koers van de nieuwe maand, met het signaal van het maandeinde.
    """

    def __init__(self, instrument: str, maanden: int = 12, rentereeks: str | None = None):
        super().__init__()
        if maanden < 1:
            raise ValueError("maanden moet minstens 1 zijn")
        self.instrument = instrument
        self.maanden = maanden
        self.rentereeks = rentereeks
        self._maandslot: dict[tuple[int, int], float] = {}
        self._beslist: tuple[int, int] | None = None

    def besluit(self, nu, zicht) -> Besluit:
        nieuwe = zicht["koersen"].get(self.instrument)
        if not nieuwe:
            return Besluit()
        for koers in nieuwe:
            tijd = tekst_naar_tijd(koers["tijd"])
            self._maandslot[(tijd.year, tijd.month)] = koers["slot"]

        maand = (tijd.year, tijd.month)
        if _volgende_werkdag(tijd.date()).month != tijd.month:
            doelmaand = maand  # vandaag is de laatste werkdag van de maand
        else:
            doelmaand = _maanden_terug(maand, 1)  # vangnet voor een gemist maandeinde
            if doelmaand not in self._maandslot:
                return Besluit()
        if self._beslist is not None and doelmaand <= self._beslist:
            return Besluit()
        self._beslist = doelmaand

        toen = _maanden_terug(doelmaand, self.maanden)
        if toen not in self._maandslot:
            return Besluit(reden=f"te weinig geschiedenis voor {self.maanden} maanden terug")
        rendement = self._maandslot[doelmaand] / self._maandslot[toen] - 1.0
        rente = self._rente(toen, doelmaand)
        if rente is None:
            return Besluit(reden="de rente over deze periode ontbreekt")
        belegd = rendement - rente > 0
        return Besluit(
            doel={self.instrument: 1.0 if belegd else 0.0},
            reden=(
                f"{self.maanden} maanden tot en met {doelmaand[0]}-{doelmaand[1]:02d}: "
                f"rendement {rendement:+.2%}, rente {rente:.2%}, dus {'belegd' if belegd else 'contant'}"
            ),
        )

    def _rente(self, toen: tuple[int, int], tot: tuple[int, int]) -> float | None:
        """De rente over de periode na ``toen`` tot en met ``tot``, als deel (0,02 is 2 procent)."""
        if self.rentereeks is None:
            return 0.0
        laatste: dict[str, float] = {}
        for waarneming in self.waarnemingen:  # in volgorde van bekend worden: een herziening wint
            if waarneming["reeks"] != self.rentereeks:
                continue
            periode = waarneming["periode"]
            maand = (int(periode[0:4]), int(periode[5:7]))
            if toen < maand <= tot:
                laatste[periode] = waarneming["waarde"]
        if not laatste:
            return None
        gemiddeld = sum(laatste.values()) / len(laatste)
        return gemiddeld / 100.0 * self.maanden / 12.0
