"""Het kostenmodel: wat een order kost en wat vasthouden kost.

Elke test draait onder een kostenmodel. De toets met dubbele kosten uit de zes eisen is
``model.handel_maal(2)``: de kosten van handelen verdubbelen, de lopende kosten niet.
"""

from __future__ import annotations

from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Kostenmodel:
    naam: str
    commissie: float = 0.0  # deel van de orderwaarde, per kant
    spread: float = 0.0  # de volledige spread als deel van de koers; per kant betaal je de helft
    wisselkosten: float = 0.0  # deel van de orderwaarde, per kant
    vast_per_order: float = 0.0  # euro per order
    beheer_per_jaar: float = 0.0  # deel van de positie per jaar: lopende kosten of bewaarloon

    def __post_init__(self):
        for naam in ("commissie", "spread", "wisselkosten", "vast_per_order", "beheer_per_jaar"):
            if getattr(self, naam) < 0:
                raise ValueError(f"{naam} kan niet negatief zijn")

    def per_kant(self) -> float:
        """Het deel van de orderwaarde dat één koop of één verkoop kost."""
        return self.commissie + self.spread / 2.0 + self.wisselkosten

    def orderkosten(self, waarde: float) -> float:
        """Kosten in euro van een order met deze waarde."""
        if waarde == 0:
            return 0.0
        return abs(waarde) * self.per_kant() + self.vast_per_order

    def maal(self, factor: float) -> "Kostenmodel":
        """Hetzelfde model met alle kosten vermenigvuldigd, ook de lopende."""
        return replace(
            self,
            naam=f"{self.naam} x{factor:g}",
            commissie=self.commissie * factor,
            spread=self.spread * factor,
            wisselkosten=self.wisselkosten * factor,
            vast_per_order=self.vast_per_order * factor,
            beheer_per_jaar=self.beheer_per_jaar * factor,
        )

    def handel_maal(self, factor: float) -> "Kostenmodel":
        """Alleen de kosten van handelen vermenigvuldigd. De lopende kosten blijven gelijk.

        Lopende kosten drukken wie altijd belegd is het hardst. Ze meeverdubbelen zou
        vasthouden zwaarder treffen dan de regel, en de stresstest dus makkelijker maken.
        """
        return replace(
            self.maal(factor), naam=f"{self.naam}, handel x{factor:g}", beheer_per_jaar=self.beheer_per_jaar
        )


GEEN_KOSTEN = Kostenmodel("geen kosten")

# Voorlopige schattingen uit het conceptdocument, stap 3 van het backtestplan.
# Ze worden vervangen door gemeten waarden zodra die er zijn.
ETC_NA_AFWIKKELING_VOORLOPIG = Kostenmodel(
    "trede 2, ETC na afwikkeling (voorlopig)",
    spread=0.001,  # samen 0,1 procent per retourtje
)
CRYPTO_LIMIETORDERS_VOORLOPIG = Kostenmodel(
    "crypto met limietorders (voorlopig)",
    commissie=0.0015,  # samen 0,3 procent per retourtje
)

# H1, gekozen door Mohamed op 2026-12-05 en vastgelegd in het logboek: 0,1 procent spread
# per retourtje plus 0,15 procent wisselkosten per order, voor als de ETC bij Trading 212
# niet in euro noteert. De lopende kosten zitten al in de NAV van WisdomTree.
H1_ETC_MET_WISSELKOSTEN = Kostenmodel(
    "H1: ETC met spread en wisselkosten",
    spread=0.001,
    wisselkosten=0.0015,
)
