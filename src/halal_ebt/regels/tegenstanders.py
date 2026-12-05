"""De twee tegenstanders waar elke strategie tegen moet opboksen.

* ``Vasthouden``: één keer kopen en niets meer doen.
* ``Willekeurig``: op toevallige momenten in- en uitstappen, zonder naar koersen te kijken.
"""

from __future__ import annotations

import random

from ..kern import Besluit
from . import Regel


class Vasthouden(Regel):
    def __init__(self, instrument: str):
        super().__init__()
        self.instrument = instrument
        self._gekocht = False

    def besluit(self, nu, zicht) -> Besluit:
        if self._gekocht or self.instrument not in self.koersen:
            return Besluit()
        self._gekocht = True
        return Besluit(doel={self.instrument: 1.0}, reden="kopen en vasthouden")


class Willekeurig(Regel):
    """Wisselt met een vaste kans per koers tussen belegd en contant.

    Met ``kans_in`` en ``kans_uit`` stel je in hoe vaak hij wisselt en welk deel van de
    tijd hij belegd is. Zo kan hij even vaak handelen en even lang in de markt zitten
    als de strategie waarmee je hem vergelijkt, maar dan zonder kennis.
    """

    def __init__(self, instrument: str, zaad: int, kans_in: float = 0.05, kans_uit: float = 0.05):
        super().__init__()
        self.instrument = instrument
        self.kans_in = kans_in
        self.kans_uit = kans_uit
        self._toeval = random.Random(zaad)
        self._belegd = False

    def besluit(self, nu, zicht) -> Besluit:
        if self.instrument not in zicht["koersen"]:
            return Besluit()
        worp = self._toeval.random()
        if self._belegd and worp < self.kans_uit:
            self._belegd = False
            return Besluit(doel={self.instrument: 0.0}, reden="willekeurig uitgestapt")
        if not self._belegd and worp < self.kans_in:
            self._belegd = True
            return Besluit(doel={self.instrument: 1.0}, reden="willekeurig ingestapt")
        return Besluit()
