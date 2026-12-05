"""Maatstaven: rendement, terugval, kosten en de vraag of een verschil groter is dan toeval."""

from __future__ import annotations

import math
import statistics
from dataclasses import dataclass
from typing import Callable, Sequence

from .regels.tegenstanders import Willekeurig
from .tijdmachine import Uitkomst, speel
from .wereld import Stand, Wereld


def totaalrendement(verloop: Sequence[Stand]) -> float:
    return verloop[-1].waarde / verloop[0].waarde - 1.0


def stapsrendementen(verloop: Sequence[Stand]) -> list[float]:
    return [nu.waarde / vorige.waarde - 1.0 for vorige, nu in zip(verloop, verloop[1:])]


def grootste_terugval(verloop: Sequence[Stand]) -> float:
    """De diepste val vanaf een eerdere top, als deel van die top."""
    top, ergste = -math.inf, 0.0
    for stand in verloop:
        top = max(top, stand.waarde)
        ergste = max(ergste, 1.0 - stand.waarde / top)
    return ergste


def samenvatting(uitkomst: Uitkomst) -> dict:
    return {
        "rendement": totaalrendement(uitkomst.verloop),
        "grootste_terugval": grootste_terugval(uitkomst.verloop),
        "transacties": len(uitkomst.uitvoeringen),
        "kosten": uitkomst.kosten,
        "kosten_als_deel_van_kapitaal": uitkomst.kosten / uitkomst.startkapitaal,
        "deel_van_de_tijd_belegd": statistics.fmean(stand.belegd for stand in uitkomst.verloop),
    }


@dataclass(frozen=True)
class Verschil:
    """Het gemiddelde verschil per stap tussen twee reeksen rendementen."""

    aantal: int
    gemiddeld: float
    standaardfout: float
    t: float  # het gemiddelde gedeeld door de standaardfout

    @property
    def groter_dan_toeval(self) -> bool:
        """De grens uit het plan: meer dan twee keer de standaardfout."""
        return abs(self.t) > 2.0


def verschil(eerste: Sequence[float], tweede: Sequence[float]) -> Verschil:
    """Toets of ``eerste`` per stap gemiddeld afwijkt van ``tweede``.

    We nemen het verschil per stap en delen het gemiddelde door de standaardfout. Dat
    veronderstelt dat de verschillen van stap tot stap niet samenhangen. Voor het
    verschil tussen twee posities in dezelfde markt is dat een redelijke benadering,
    omdat het rendement van morgen nauwelijks van dat van vandaag afhangt.
    """
    if len(eerste) != len(tweede):
        raise ValueError("de reeksen zijn niet even lang")
    if len(eerste) < 2:
        raise ValueError("minstens twee stappen nodig")
    verschillen = [a - b for a, b in zip(eerste, tweede)]
    gemiddeld = statistics.fmean(verschillen)
    fout = statistics.stdev(verschillen) / math.sqrt(len(verschillen))
    if fout == 0:
        t = 0.0 if gemiddeld == 0 else math.copysign(math.inf, gemiddeld)
    else:
        t = gemiddeld / fout
    return Verschil(len(verschillen), gemiddeld, fout, t)


def vergelijk(uitkomst: Uitkomst, referentie: Uitkomst) -> Verschil:
    """Vergelijk twee runs over precies dezelfde stappen."""
    if [stand.tijd for stand in uitkomst.verloop] != [stand.tijd for stand in referentie.verloop]:
        raise ValueError("de runs lopen niet over dezelfde stappen")
    return verschil(stapsrendementen(uitkomst.verloop), stapsrendementen(referentie.verloop))


@dataclass(frozen=True)
class Willekeurtoets:
    aantal: int
    deel_minstens_zo_goed: float  # deel van de willekeurige handelaren dat het minstens zo goed deed
    mediaan: float  # het middelste rendement van de willekeurige handelaren


def willekeurtoets(
    maak_wereld: Callable[[], Wereld], uitkomst: Uitkomst, instrument: str, *, aantal: int = 200, zaad: int = 0
) -> Willekeurtoets | None:
    """Zet de strategie af tegen handelaren die even vaak wisselen, maar op toevallige momenten.

    De willekeurige handelaren zitten gemiddeld even lang in de markt en handelen
    gemiddeld even vaak. Wat de strategie daarbovenop verdient, komt van het moment van
    in- en uitstappen. Geeft ``None`` als de strategie (bijna) altijd of nooit belegd
    is: dan valt er niets te timen.
    """
    stappen = len(uitkomst.verloop)
    belegd = statistics.fmean(stand.belegd for stand in uitkomst.verloop)
    wissels = len(uitkomst.uitvoeringen)
    if wissels == 0 or not 0.02 < belegd < 0.98:
        return None
    kans_uit = min(1.0, wissels / (2.0 * belegd * stappen))
    kans_in = min(1.0, wissels / (2.0 * (1.0 - belegd) * stappen))
    doel = totaalrendement(uitkomst.verloop)
    rendementen = []
    for nummer in range(aantal):
        handelaar = Willekeurig(instrument, zaad=zaad * 1_000_003 + nummer, kans_in=kans_in, kans_uit=kans_uit)
        rendementen.append(totaalrendement(speel(maak_wereld(), handelaar, apart_proces=False).verloop))
    minstens = sum(1 for rendement in rendementen if rendement >= doel)
    return Willekeurtoets(aantal, minstens / aantal, statistics.median(rendementen))
