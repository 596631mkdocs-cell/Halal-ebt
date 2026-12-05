"""De husseltest: bewijzen dat er niets vooruitkijkt.

We kiezen een moment T, vervangen alles wat ná T bekend werd door onzin en spelen de
periode opnieuw. Elke stap tot en met T moet letter voor letter hetzelfde dossier en
hetzelfde besluit opleveren. Verandert er één, dan keek er iets vooruit.

Twee dingen maken deze test streng:

* We verstoren de ruwe data en bouwen de wereld daarna opnieuw op. Een lek in de
  voorbereiding van de data, zoals een gemiddelde over de hele reeks, valt zo ook op.
* We vergelijken het dossier en niet alleen het besluit. Een lek dat het besluit
  toevallig niet raakt, wordt toch gezien.

Eén moment en één soort onzin is niet genoeg: een lek dat zelden optreedt glipt er dan
doorheen. Daarom toetsen we op veel momenten en met meerdere soorten onzin.

Wat deze test niet kan zien: data waarvan het tijdstempel zelf niet klopt, bijvoorbeeld
een bron die herziene cijfers aanbiedt met de datum van de eerste publicatie. Dat is
een eigenschap van de bron en moet per bron worden nagetrokken.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Callable, Iterable, Sequence

from .kern import Koers, Waarneming, tekst_naar_tijd, tijd_naar_tekst
from .tijdmachine import Uitkomst, speel
from .wereld import Wereld

SOORTEN = ("ruis", "spiegel", "sprong", "vlak", "weg")


def hussel(
    koersen: Iterable[Koers], waarnemingen: Iterable[Waarneming], grens: datetime, soort: str, zaad: int = 0
) -> tuple[list[Koers], list[Waarneming]]:
    """Vervang alles wat na ``grens`` bekend werd door onzin van de gevraagde soort.

    * ``ruis``: elke koers maal een toevallige factor.
    * ``spiegel``: stijgingen worden dalingen en omgekeerd.
    * ``sprong``: alles tien keer zo hoog.
    * ``vlak``: de koers blijft staan op het laatste slot van vóór de grens.
    * ``weg``: de toekomst bestaat niet.
    """
    if soort not in SOORTEN:
        raise ValueError(f"onbekende soort onzin: {soort}")
    toeval = random.Random(f"{zaad}:{soort}:{tijd_naar_tekst(grens)}")
    koersen = sorted(koersen, key=lambda koers: (koers.tijd, koers.instrument))
    anker: dict[str, float] = {}
    for koers in koersen:
        if koers.tijd <= grens:
            anker[koers.instrument] = koers.slot

    nieuwe_koersen = []
    for koers in koersen:
        if koers.tijd <= grens:
            nieuwe_koersen.append(koers)
            continue
        if soort == "weg":
            continue
        vast = anker.get(koers.instrument, koers.slot)
        factor = math.exp(toeval.gauss(0.0, 0.5))

        def onzin(prijs: float | None) -> float | None:
            if prijs is None:
                return None
            if soort == "ruis":
                return prijs * factor
            if soort == "spiegel":
                return vast * vast / prijs
            if soort == "sprong":
                return prijs * 10.0
            return vast

        hoog, laag = onzin(koers.hoog), onzin(koers.laag)
        if soort == "spiegel":
            hoog, laag = laag, hoog
        nieuwe_koersen.append(replace(koers, slot=onzin(koers.slot), open=onzin(koers.open), hoog=hoog, laag=laag))

    nieuwe_waarnemingen = []
    for waarneming in sorted(waarnemingen, key=lambda w: (w.bekend_op, w.reeks, w.periode)):
        if waarneming.bekend_op <= grens:
            nieuwe_waarnemingen.append(waarneming)
        elif soort == "ruis":
            nieuwe_waarnemingen.append(replace(waarneming, waarde=waarneming.waarde + toeval.gauss(0.0, 1.0)))
        elif soort == "spiegel":
            nieuwe_waarnemingen.append(replace(waarneming, waarde=-waarneming.waarde))
        elif soort == "sprong":
            nieuwe_waarnemingen.append(replace(waarneming, waarde=waarneming.waarde * 10.0 + 1.0))
        elif soort == "vlak":
            nieuwe_waarnemingen.append(replace(waarneming, waarde=0.0))
    return nieuwe_koersen, nieuwe_waarnemingen


@dataclass(frozen=True)
class Afwijking:
    grens: datetime
    soort: str
    stap: int
    wat: str  # "dossier", "besluit", "aantal stappen" of een foutmelding


@dataclass(frozen=True)
class Husselresultaat:
    getoetst: int  # aantal combinaties van moment en soort onzin
    afwijkingen: list[Afwijking]
    grenzen: list[datetime]  # de momenten waarop is getoetst

    @property
    def geslaagd(self) -> bool:
        return not self.afwijkingen

    @property
    def geraakt(self) -> int:
        """Aantal combinaties dat een afwijking liet zien."""
        return len({(afwijking.grens, afwijking.soort) for afwijking in self.afwijkingen})


def _spreid(basis: Uitkomst, aantal: int | None) -> list[datetime]:
    """Kies momenten gelijkmatig over de run, of alle momenten als ``aantal`` ``None`` is.

    Het laatste moment valt af: daarna komt niets meer.
    """
    stappen = len(basis.stappen)
    if stappen < 2:
        raise ValueError("een husseltest heeft minstens twee stappen nodig")
    aantal = stappen - 1 if aantal is None else min(aantal, stappen - 1)
    plekken = sorted({round(i * (stappen - 2) / max(aantal - 1, 1)) for i in range(aantal)})
    return [tekst_naar_tijd(basis.stappen[plek]["nu"]) for plek in plekken]


def husseltest(
    maak_wereld: Callable[[list[Koers], list[Waarneming]], Wereld],
    koersen: Sequence[Koers],
    waarnemingen: Sequence[Waarneming] = (),
    *,
    strategie,
    instellingen: dict | None = None,
    grenzen: int | str | Sequence[datetime] = 20,
    soorten: Sequence[str] = SOORTEN,
    zaad: int = 0,
    apart_proces: bool = True,
    vergelijk_besluiten: bool = True,
) -> Husselresultaat:
    """Speel de periode opnieuw met een verhaspelde toekomst en vergelijk elke stap tot de grens.

    ``maak_wereld`` krijgt de ruwe koersen en waarnemingen en bouwt de wereld, inclusief
    alle voorbereiding van de data. ``grenzen`` is een aantal momenten, gelijkmatig
    gespreid, een eigen lijst, of ``"alle"`` voor elk moment van de run. Alleen ``"alle"``
    vindt met zekerheid een lek dat maar op enkele dagen optreedt; dat kost wel het
    kwadraat van het aantal stappen, dus doe het op een stuk van de data. Voor een agent
    die niet elke keer hetzelfde antwoordt, zet je ``vergelijk_besluiten`` uit: dan telt
    alleen het dossier.
    """
    if not isinstance(strategie, str):
        raise ValueError("geef de strategie op als 'module:Klasse', zodat elke run met een verse strategie begint")
    koersen, waarnemingen = list(koersen), list(waarnemingen)
    basis = speel(maak_wereld(list(koersen), list(waarnemingen)), strategie, instellingen, apart_proces=apart_proces)
    if isinstance(grenzen, str):
        if grenzen != "alle":
            raise ValueError("grenzen is een aantal, een lijst momenten of 'alle'")
        momenten = _spreid(basis, None)
    elif isinstance(grenzen, int):
        momenten = _spreid(basis, grenzen)
    else:
        momenten = list(grenzen)

    afwijkingen: list[Afwijking] = []
    getoetst = 0
    for grens in momenten:
        verwacht = [stap for stap in basis.stappen if tekst_naar_tijd(stap["nu"]) <= grens]
        for soort in soorten:
            getoetst += 1
            verstoord = hussel(koersen, waarnemingen, grens, soort, zaad)
            try:
                proef = speel(
                    maak_wereld(*verstoord), strategie, instellingen, apart_proces=apart_proces, stop_na=grens
                )
            except Exception as fout:  # noqa: BLE001 - een run die stukloopt is ook een afwijking
                afwijkingen.append(Afwijking(grens, soort, -1, f"de verstoorde run liep stuk: {fout!r}"))
                continue
            gevonden = None
            for stap, (oud, nieuw) in enumerate(zip(verwacht, proef.stappen)):
                if oud["dossier"] != nieuw["dossier"]:
                    gevonden = Afwijking(grens, soort, stap, "dossier")
                    break
                if vergelijk_besluiten and oud["besluit"] != nieuw["besluit"]:
                    gevonden = Afwijking(grens, soort, stap, "besluit")
                    break
            if gevonden is None and len(verwacht) != len(proef.stappen):
                gevonden = Afwijking(grens, soort, min(len(verwacht), len(proef.stappen)), "aantal stappen")
            if gevonden is not None:
                afwijkingen.append(gevonden)
    return Husselresultaat(getoetst, afwijkingen, momenten)
