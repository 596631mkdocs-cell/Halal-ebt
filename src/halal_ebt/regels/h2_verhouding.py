"""H2: wisselen tussen twee metalen op hun verhouding.

De regel, zoals beschreven in ``logboek/voorregistraties/H2-wissel-goud-zilver.md``:

    Op de laatste handelsdag van elke maand, na het slot: staat de verhouding tussen
    goud en zilver boven haar gemiddelde over de laatste twaalf maandeinden? Dan de
    komende maand volledig in zilver, anders volledig in goud.

De gedachte is terugkeer naar het gemiddelde: staat de verhouding hoog, dan is zilver
goedkoop ten opzichte van goud en loopt het naar verwachting in. De regel met twaalf
maanden komt uit een praktijkbron (CXO Advisory); de wetenschappelijke literatuur vindt
dat de band tussen de twee metalen komt en gaat. Zie de voorregistratie.
"""

from __future__ import annotations

from datetime import date
from statistics import fmean

from ..kern import PAARTEKEN, Besluit, leden, tekst_naar_tijd
from . import Regel
from .h1_trend import _maanden_terug, _volgende_werkdag


class WisselOpVerhouding(Regel):
    """Bedoeld voor twee instrumenten die op werkdagen handelen, met één koers per dag.

    ``instrument`` is het paar, geschreven als ``"eerste/tweede"``. De verhouding is de
    koers van het eerste gedeeld door die van het tweede. Staat ze boven haar
    gemiddelde, dan is het tweede goedkoop en kiest de regel het tweede; anders het
    eerste. De regel is altijd in één van de twee belegd.

    Wanneer valt het besluit? Op de dag waarna de volgende werkdag in een nieuwe maand
    ligt, zodra beide instrumenten een koers van die dag hebben. Lukt dat niet,
    bijvoorbeeld door een feestdag, dan valt het besluit bij de eerste koers van de
    nieuwe maand, met voor elk instrument zijn laatste slot van de oude maand.
    """

    def __init__(self, instrument: str, maanden: int = 12):
        super().__init__()
        if maanden < 2:
            raise ValueError("een gemiddelde vraagt minstens 2 maandeinden")
        delen = leden(instrument)
        if len(delen) != 2:
            raise ValueError(f"deze regel speelt op een paar, geschreven als 'eerste{PAARTEKEN}tweede': {instrument!r}")
        self.eerste, self.tweede = delen
        self.maanden = maanden
        self._maandslot: dict[str, dict[tuple[int, int], float]] = {self.eerste: {}, self.tweede: {}}
        self._laatste_dag: dict[str, date] = {}
        self._beslist: tuple[int, int] | None = None

    def besluit(self, nu, zicht) -> Besluit:
        nieuw = False
        for naam in (self.eerste, self.tweede):
            for koers in zicht["koersen"].get(naam, ()):
                dag = tekst_naar_tijd(koers["tijd"]).date()
                self._maandslot[naam][(dag.year, dag.month)] = koers["slot"]
                self._laatste_dag[naam] = dag
                nieuw = True
        if not nieuw:
            return Besluit()

        vandaag = max(self._laatste_dag.values())
        maand = (vandaag.year, vandaag.month)
        beide_van_vandaag = all(self._laatste_dag.get(naam) == vandaag for naam in (self.eerste, self.tweede))
        if beide_van_vandaag and _volgende_werkdag(vandaag).month != vandaag.month:
            doelmaand = maand  # vandaag is de laatste werkdag van de maand
        else:
            doelmaand = _maanden_terug(maand, 1)  # vangnet voor een gemist maandeinde
        if any(doelmaand not in self._maandslot[naam] for naam in (self.eerste, self.tweede)):
            return Besluit()
        if self._beslist is not None and doelmaand <= self._beslist:
            return Besluit()
        self._beslist = doelmaand

        maandeinden = [_maanden_terug(doelmaand, terug) for terug in range(self.maanden - 1, -1, -1)]
        if any(einde not in self._maandslot[naam] for naam in (self.eerste, self.tweede) for einde in maandeinden):
            return Besluit(reden=f"te weinig geschiedenis voor een gemiddelde over {self.maanden} maandeinden")
        verhoudingen = [self._maandslot[self.eerste][einde] / self._maandslot[self.tweede][einde] for einde in maandeinden]
        verhouding, gemiddeld = verhoudingen[-1], fmean(verhoudingen)
        keuze, ander = (self.tweede, self.eerste) if verhouding > gemiddeld else (self.eerste, self.tweede)
        return Besluit(
            doel={keuze: 1.0, ander: 0.0},
            reden=(
                f"verhouding {self.eerste}{PAARTEKEN}{self.tweede} eind {doelmaand[0]}-{doelmaand[1]:02d}: "
                f"{verhouding:.4f} tegen gemiddeld {gemiddeld:.4f} over {self.maanden} maandeinden, dus {keuze}"
            ),
        )
