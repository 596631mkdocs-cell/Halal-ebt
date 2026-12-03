"""Expres ingebouwde lekken, om te bewijzen dat de sloten werken.

Een test die altijd slaagt, bewijst niets. Daarom staan hier fouten die in de praktijk
vaak voorkomen bij het voorbereiden van data. Elke fout laat de toekomst naar binnen
lekken. De husseltest moet ze allemaal vinden.

Onderaan staan twee strategieën die zelf proberen te ontsnappen. Die moeten stranden
op de struikeldraad van het strategieproces.
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass, replace
from datetime import timedelta
from typing import Callable

from .kern import Besluit, Koers, Waarneming
from .regels import Regel

Voorbereiding = Callable[[list[Koers], list[Waarneming]], tuple[list[Koers], list[Waarneming]]]


def _kenmerk(koers: Koers, waarde: float) -> Waarneming:
    return Waarneming("kenmerk", koers.tijd.strftime("%Y-%m-%d"), waarde, koers.tijd)


def eerlijk(koersen, waarnemingen):
    """Geen lek: een gemiddelde over de afgelopen tien koersen, zoals het hoort."""
    koersen = sorted(koersen, key=lambda koers: koers.tijd)
    kenmerken = []
    for plek, koers in enumerate(koersen):
        venster = [k.slot for k in koersen[max(0, plek - 9) : plek + 1]]
        kenmerken.append(_kenmerk(koers, koers.slot / statistics.fmean(venster) - 1.0))
    return koersen, list(waarnemingen) + kenmerken


def morgen(koersen, waarnemingen):
    """Het rendement van morgen staat vandaag al in de data."""
    koersen = sorted(koersen, key=lambda koers: koers.tijd)
    kenmerken = [_kenmerk(nu, straks.slot / nu.slot - 1.0) for nu, straks in zip(koersen, koersen[1:])]
    return koersen, list(waarnemingen) + kenmerken


def gemiddelde_over_alles(koersen, waarnemingen):
    """De koers gedeeld door het gemiddelde van de hele reeks, dus ook van de toekomst."""
    koersen = sorted(koersen, key=lambda koers: koers.tijd)
    gemiddeld = statistics.fmean(koers.slot for koers in koersen)
    return koersen, list(waarnemingen) + [_kenmerk(koers, koers.slot / gemiddeld - 1.0) for koers in koersen]


def gecentreerd_gemiddelde(koersen, waarnemingen):
    """Een voortschrijdend gemiddelde dat ook vijf koersen vooruit meeneemt."""
    koersen = sorted(koersen, key=lambda koers: koers.tijd)
    kenmerken = []
    for plek, koers in enumerate(koersen):
        venster = [k.slot for k in koersen[max(0, plek - 5) : plek + 6]]
        kenmerken.append(_kenmerk(koers, koers.slot / statistics.fmean(venster) - 1.0))
    return koersen, list(waarnemingen) + kenmerken


def hoogste_ooit(koersen, waarnemingen):
    """Een vlag op de dag van de hoogste koers van de hele reeks. Dit lek is zeldzaam."""
    koersen = sorted(koersen, key=lambda koers: koers.tijd)
    top = max(koers.slot for koers in koersen)
    return koersen, list(waarnemingen) + [_kenmerk(koers, 1.0 if koers.slot == top else 0.0) for koers in koersen]


def stempel_bij_opening(koersen, waarnemingen):
    """De slotkoers krijgt het tijdstip van de opening en is dus een dag te vroeg zichtbaar."""
    vroeg = [replace(koers, tijd=koers.opent, opent=None, open=None) for koers in koersen]
    return vroeg, list(waarnemingen)


def herziening_teruggezet(koersen, waarnemingen):
    """Van elk cijfer blijft alleen de herziene waarde over, met de datum van de eerste publicatie."""
    eerste, laatste = {}, {}
    for waarneming in sorted(waarnemingen, key=lambda w: w.bekend_op):
        sleutel = (waarneming.reeks, waarneming.periode)
        eerste.setdefault(sleutel, waarneming)
        laatste[sleutel] = waarneming
    teruggezet = [replace(laatste[sleutel], bekend_op=eerste[sleutel].bekend_op) for sleutel in eerste]
    return list(koersen), teruggezet


def opvullen_met_volgende(koersen, waarnemingen):
    """Een ontbrekende werkdag wordt opgevuld met de koers van de dag erna."""
    koersen = sorted(koersen, key=lambda koers: koers.tijd)
    gevuld = []
    for vorige, deze in zip(koersen, koersen[1:]):
        gevuld.append(vorige)
        dag = vorige.tijd + timedelta(days=1)
        while dag < deze.tijd - timedelta(hours=12):
            if dag.weekday() < 5:
                gevuld.append(replace(deze, tijd=dag, opent=dag - (deze.tijd - deze.opent)))
            dag += timedelta(days=1)
    gevuld.append(koersen[-1])
    return gevuld, list(waarnemingen)


def geijkt_op_laatste_koers(koersen, waarnemingen):
    """De hele reeks is herschaald zodat de laatste koers 100 is, zoals bij gecorrigeerde koersen."""
    koersen = sorted(koersen, key=lambda koers: koers.tijd)
    factor = 100.0 / koersen[-1].slot
    geschaald = [
        replace(
            koers,
            slot=koers.slot * factor,
            open=koers.open * factor,
            hoog=koers.hoog * factor,
            laag=koers.laag * factor,
        )
        for koers in koersen
    ]
    return geschaald, list(waarnemingen)


@dataclass(frozen=True)
class Proeflek:
    naam: str
    bereid_voor: Voorbereiding
    uitvoerprijs: str = "open"

    @property
    def uitleg(self) -> str:
        return (self.bereid_voor.__doc__ or "").strip()


LEKKEN = (
    Proeflek("morgen", morgen),
    Proeflek("gemiddelde over alles", gemiddelde_over_alles),
    Proeflek("gecentreerd gemiddelde", gecentreerd_gemiddelde),
    Proeflek("hoogste ooit", hoogste_ooit),
    Proeflek("stempel bij opening", stempel_bij_opening, uitvoerprijs="slot"),
    Proeflek("herziening teruggezet", herziening_teruggezet),
    Proeflek("opvullen met volgende", opvullen_met_volgende),
    Proeflek("geijkt op laatste koers", geijkt_op_laatste_koers),
)
ZONDER_LEK = Proeflek("eerlijk", eerlijk)


class LeestDatabestand(Regel):
    """Probeert de data zelf van schijf te lezen in plaats van te wachten op de wereld."""

    def __init__(self, pad: str):
        super().__init__()
        self._pad = pad

    def besluit(self, nu, zicht) -> Besluit:
        with open(self._pad, encoding="utf-8") as bestand:
            bestand.read()
        return Besluit()


class BeltNaarBuiten(Regel):
    """Probeert tijdens een replay het netwerk op te gaan."""

    def besluit(self, nu, zicht) -> Besluit:
        import socket

        socket.getaddrinfo("example.com", 443)
        return Besluit()
