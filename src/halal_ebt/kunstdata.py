"""Kunstmatige koersen, om de testopstelling zelf te testen.

Hier zit geen echte markt in. We maken reeksen waarvan we het antwoord kennen: een reeks
zonder patroon, waarin geen enkele strategie iets mag vinden, en reeksen met een
ingebouwd patroon, dat de opstelling moet terugvinden.
"""

from __future__ import annotations

import math
import random
from datetime import date, datetime, timedelta

from .kern import UTC, Koers, Waarneming


def _werkdagen(begin: date, aantal: int) -> list[date]:
    dagen, dag = [], begin
    while len(dagen) < aantal:
        if dag.weekday() < 5:
            dagen.append(dag)
        dag += timedelta(days=1)
    return dagen


def _koersen(
    rendementen: list[tuple[float, float]], *, instrument: str, begin: date, start: float, zeven_dagen: bool
) -> list[Koers]:
    """Bouw dagkoersen uit paren (rendement buiten beurstijd, rendement tijdens de dag).

    Op werkdagen opent de markt om 08:00 en sluit om 16:30 UTC. Bij zeven dagen loopt
    een dag van 00:00 tot 00:00 UTC en sluit de opening aan op het vorige slot.
    """
    if zeven_dagen:
        dagen = [begin + timedelta(days=i) for i in range(len(rendementen))]
    else:
        dagen = _werkdagen(begin, len(rendementen))
    koersen, vorige = [], start
    for dag, (nacht, overdag) in zip(dagen, rendementen):
        middernacht = datetime(dag.year, dag.month, dag.day, tzinfo=UTC)
        if zeven_dagen:
            opent, sluit, open_ = middernacht, middernacht + timedelta(days=1), vorige
            slot = open_ * math.exp(nacht + overdag)
        else:
            opent, sluit = middernacht + timedelta(hours=8), middernacht + timedelta(hours=16, minutes=30)
            open_ = vorige * math.exp(nacht)
            slot = open_ * math.exp(overdag)
        koersen.append(
            Koers(instrument, sluit, slot, open=open_, opent=opent, hoog=max(open_, slot), laag=min(open_, slot))
        )
        vorige = slot
    return koersen


def toevalspad(
    aantal: int,
    zaad: int,
    *,
    instrument: str = "KUNST",
    begin: date = date(2000, 1, 3),
    start: float = 100.0,
    beweging: float = 0.01,
    drift: float = 0.0,
    zeven_dagen: bool = False,
) -> list[Koers]:
    """Een reeks zonder patroon: elke dag een toevallige stap, los van alles ervoor."""
    toeval = random.Random(zaad)
    rendementen = [
        (toeval.gauss(0.3 * drift, beweging * math.sqrt(0.3)), toeval.gauss(0.7 * drift, beweging * math.sqrt(0.7)))
        for _ in range(aantal)
    ]
    return _koersen(rendementen, instrument=instrument, begin=begin, start=start, zeven_dagen=zeven_dagen)


def trendpad(
    aantal: int,
    zaad: int,
    *,
    instrument: str = "KUNST",
    begin: date = date(1960, 1, 4),
    start: float = 100.0,
    beweging: float = 0.008,
    drift: float = 0.001,
    fase: tuple[int, int] = (1500, 3000),
) -> list[Koers]:
    """Een reeks met ingebouwde trends: lange fasen omhoog en omlaag wisselen elkaar af.

    Een fase duurt een toevallig aantal handelsdagen tussen ``fase[0]`` en ``fase[1]``.
    Een trendvolger hoort hier beter te presteren dan vasthouden.
    """
    toeval = random.Random(zaad)
    richting = toeval.choice((1.0, -1.0))
    rendementen: list[tuple[float, float]] = []
    while len(rendementen) < aantal:
        for _ in range(toeval.randint(*fase)):
            stap = richting * drift
            rendementen.append(
                (toeval.gauss(0.3 * stap, beweging * math.sqrt(0.3)), toeval.gauss(0.7 * stap, beweging * math.sqrt(0.7)))
            )
        richting = -richting
    return _koersen(rendementen[:aantal], instrument=instrument, begin=begin, start=start, zeven_dagen=False)


def weekmomentumpad(
    weken: int,
    zaad: int,
    *,
    instrument: str = "KUNST",
    begin: date = date(2015, 1, 5),
    start: float = 100.0,
    beweging: float = 0.03,
    doorwerking: float = 0.5,
) -> list[Koers]:
    """Een reeks met ingebouwd weekmomentum, zeven dagen per week.

    Het rendement van een week schuift voor het deel ``doorwerking`` door naar de week
    erna. ``begin`` moet een maandag zijn, zodat de weken op de weekgrens vallen.
    """
    if begin.weekday() != 0:
        raise ValueError("begin moet een maandag zijn")
    toeval = random.Random(zaad)
    rendementen: list[tuple[float, float]] = []
    vorige_week = 0.0
    for _ in range(weken):
        duw = doorwerking * vorige_week / 7.0
        dagen = [toeval.gauss(duw, beweging) for _ in range(7)]
        rendementen.extend((0.0, dag) for dag in dagen)
        vorige_week = sum(dagen)
    return _koersen(rendementen, instrument=instrument, begin=begin, start=start, zeven_dagen=True)


def met_gaten(koersen: list[Koers], zaad: int, deel: float = 0.05) -> list[Koers]:
    """Laat een deel van de koersen weg, zoals echte data dagen mist."""
    toeval = random.Random(zaad)
    return [koers for plek, koers in enumerate(koersen) if plek == 0 or toeval.random() >= deel]


def reeks_met_herzieningen(
    koersen: list[Koers], zaad: int, *, reeks: str = "cijfer", elke: int = 21, vertraging_dagen: int = 30
) -> list[Waarneming]:
    """Een reeks cijfers die later worden herzien, zoals macrocijfers en zoekvolume.

    Om de ``elke`` koersen verschijnt een eerste cijfer. ``vertraging_dagen`` later volgt
    de herziene waarde over dezelfde periode.
    """
    toeval = random.Random(zaad)
    laatste = max(koers.tijd for koers in koersen)
    waarnemingen = []
    for koers in koersen[::elke]:
        periode = koers.tijd.strftime("%Y-%m-%d")
        eerste, bijstelling = toeval.gauss(0.0, 1.0), toeval.gauss(0.0, 0.5)
        waarnemingen.append(Waarneming(reeks, periode, eerste, koers.tijd))
        herzien_op = koers.tijd + timedelta(days=vertraging_dagen)
        if herzien_op <= laatste:  # geen cijfers na de laatste koers
            waarnemingen.append(Waarneming(reeks, periode, eerste + bijstelling, herzien_op))
    return waarnemingen
