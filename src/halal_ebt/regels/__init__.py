"""Vaste regels. Elke regel ziet alleen wat de wereld hem per stap opstuurt."""

from __future__ import annotations

from datetime import datetime

from ..kern import Besluit, tekst_naar_tijd


class Regel:
    """Basis voor een vaste regel: onthoudt wat zichtbaar werd en vraagt dan om een besluit.

    Een regel bewaart zijn eigen geschiedenis, want de wereld stuurt per stap alleen
    het nieuwe. Wat hier niet is binnengekomen, bestaat voor de regel niet.
    """

    def __init__(self):
        self.koersen: dict[str, list[dict]] = {}
        self.waarnemingen: list[dict] = []
        self.rekening: dict = {}

    def beslis(self, zicht: dict) -> Besluit:
        for instrument, rij in zicht["koersen"].items():
            self.koersen.setdefault(instrument, []).extend(rij)
        self.waarnemingen.extend(zicht["waarnemingen"])
        self.rekening = zicht["rekening"]
        return self.besluit(tekst_naar_tijd(zicht["nu"]), zicht)

    def besluit(self, nu: datetime, zicht: dict) -> Besluit:  # pragma: no cover - in de regel zelf
        raise NotImplementedError
