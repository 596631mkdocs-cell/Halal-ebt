"""De deelnemers van spoor A, zoals ze in de voorregistratie van de handelaar op gevoel staan.

Wie hier iets verandert, verandert de deelnemer: een ander model, een ander denkniveau,
een ander maximum of een ander plafond is een nieuwe deelnemer met een eigen
vastlegging. Een test bewaakt dat deze getallen gelijk blijven aan de tekst.
"""

from __future__ import annotations

from dataclasses import dataclass
from types import MappingProxyType
from typing import Mapping

# De arena's die één keer draaien en daarvoor een eigen plafond in echt geld hebben.
GEHEUGENTEST = "geheugentest"
BLIND = "blinde proef"
NASPELEN = "naspelen"

MAX_UITVOER_GEHEUGENTEST = 4000  # het antwoord telt 24 regels; in elke andere arena geldt het maximum van de deelnemer


@dataclass(frozen=True)
class Deelnemer:
    naam: str  # de naam in het logboek
    model: str  # de naam van het model zoals de API die kent
    inspanning: str  # het denkniveau
    max_uitvoer: int  # tokens per aanroep; denken telt mee
    maandplafond: float  # dollar per kalendermaand (UTC)
    eenmalig: Mapping[str, float]  # dollar per arena die één keer draait

    def post(self, arena: str) -> str:
        """De naam waaronder de kosten van een eenmalige arena in het kasboek staan."""
        if arena not in self.eenmalig:
            raise ValueError(f"{self.naam} doet niet mee aan {arena}")
        return f"{self.naam}-{arena.replace(' ', '-')}"


A1 = Deelnemer(
    naam="A1",
    model="claude-haiku-5-5",
    inspanning="medium",
    max_uitvoer=1500,
    maandplafond=2.16,
    eenmalig=MappingProxyType({GEHEUGENTEST: 0.10, BLIND: 5.00, NASPELEN: 4.00}),
)

# De meetlat: dezelfde opdracht en dezelfde regels, buiten de uitslag van het duel.
A2 = Deelnemer(
    naam="A2",
    model="claude-fable-5-2",
    inspanning="high",
    max_uitvoer=1500,
    maandplafond=48.60,
    eenmalig=MappingProxyType({GEHEUGENTEST: 3.00, NASPELEN: 88.00}),
)

DEELNEMERS = MappingProxyType({"A1": A1, "A2": A2})
