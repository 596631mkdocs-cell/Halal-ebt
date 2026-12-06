"""De bewakers: vaste regels in gewone code, met vetorecht over elk besluit.

Een strategie stelt alleen voor. Wat hier wordt geweigerd, wordt niet uitgevoerd, wie het
ook voorstelt.
"""

from __future__ import annotations

from dataclasses import dataclass

_SPELING = 1e-9


@dataclass(frozen=True)
class Oordeel:
    akkoord: bool
    reden: str = ""

    def als_dict(self) -> dict:
        return {"akkoord": self.akkoord, "reden": self.reden}


class ShariaBewaker:
    """Alleen toegestane instrumenten, geen short, geen hefboom, en wachten op afwikkeling.

    ``afwikkel_koersen`` is het aantal koersperioden dat na een transactie in een
    instrument moet verstrijken voordat de volgende transactie in dat instrument mag.
    Bij dagkoersen en afwikkeling na twee dagen is dat 2: maandag gekocht, dan mag
    woensdag de volgende order. De standaard 0 betekent: geen wachttijd.

    Met ``opbrengst_afwachten`` geldt die wachttijd ook voor de kas. Na een verkoop mag
    er pas weer gekocht worden, in welk instrument ook, als de opbrengst is afgewikkeld:
    maandag goud verkocht, dan mag woensdag zilver gekocht worden. Zonder deze stand
    koopt een regel die van het ene instrument naar het andere wisselt het tweede met
    geld dat er nog niet is. Geteld worden de koersperioden van het instrument dat
    gekocht wordt.
    """

    def __init__(
        self, toegestaan: set[str] | None = None, afwikkel_koersen: int = 0, opbrengst_afwachten: bool = False
    ):
        if afwikkel_koersen < 0:
            raise ValueError("afwikkel_koersen kan niet negatief zijn")
        self.toegestaan = None if toegestaan is None else set(toegestaan)
        self.afwikkel_koersen = afwikkel_koersen
        self.opbrengst_afwachten = bool(opbrengst_afwachten)

    def toets_besluit(self, doel: dict[str, float], bekend: set[str]) -> Oordeel:
        for instrument, gewicht in sorted(doel.items()):
            if instrument not in bekend:
                return Oordeel(False, f"onbekend instrument: {instrument}")
            if self.toegestaan is not None and instrument not in self.toegestaan:
                return Oordeel(False, f"instrument niet toegestaan: {instrument}")
            if gewicht < 0:
                return Oordeel(False, f"short is niet toegestaan: {instrument} {gewicht:g}")
            if gewicht > 1 + _SPELING:
                return Oordeel(False, f"hefboom is niet toegestaan: {instrument} {gewicht:g}")
        if sum(doel.values()) > 1 + _SPELING:
            return Oordeel(False, f"hefboom is niet toegestaan: samen {sum(doel.values()):g}")
        return Oordeel(True)

    def mag_handelen(self, koersen_sinds_transactie: int | None) -> bool:
        """Mag er nu gehandeld worden in een instrument, gezien de laatste transactie?"""
        if koersen_sinds_transactie is None:
            return True
        return koersen_sinds_transactie >= self.afwikkel_koersen


class RisicoBewaker:
    """Begrenst hoeveel van het vermogen tegelijk in de markt mag zitten.

    De grenzen voor dagverlies en terugval uit het conceptdocument komen erbij zodra er
    op papier of met geld gehandeld wordt. In een backtest van een gepubliceerde regel
    staan ze uit, omdat ze de regel zouden veranderen.
    """

    def __init__(self, max_per_instrument: float = 1.0, max_samen: float = 1.0):
        if not 0 <= max_per_instrument <= 1 or not 0 <= max_samen <= 1:
            raise ValueError("grenzen liggen tussen 0 en 1")
        self.max_per_instrument = max_per_instrument
        self.max_samen = max_samen

    def toets_besluit(self, doel: dict[str, float], bekend: set[str]) -> Oordeel:
        for instrument, gewicht in sorted(doel.items()):
            if gewicht > self.max_per_instrument + _SPELING:
                return Oordeel(False, f"boven de grens per instrument: {instrument} {gewicht:g}")
        if sum(doel.values()) > self.max_samen + _SPELING:
            return Oordeel(False, f"boven de grens voor het geheel: {sum(doel.values()):g}")
        return Oordeel(True)
