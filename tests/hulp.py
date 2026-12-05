"""Hulpmiddelen voor de tests: handgemaakte koersen en strategieën die zich misdragen."""

from __future__ import annotations

import random
import subprocess
import time
from datetime import date, datetime, timedelta

from halal_ebt.kern import UTC, Besluit, Koers

GEHEIM = None  # een test zet hier iets neer dat alleen in zijn eigen proces bestaat


def dagkoers(dag: int, open_: float, slot: float, instrument: str = "X", maand: int = 1, jaar: int = 2024) -> Koers:
    """Een dagkoers die om 08:00 UTC opent en om 16:30 UTC sluit."""
    middernacht = datetime(jaar, maand, 1, tzinfo=UTC) + timedelta(days=dag - 1)
    return Koers(
        instrument,
        middernacht + timedelta(hours=16, minutes=30),
        slot,
        open=open_,
        opent=middernacht + timedelta(hours=8),
        hoog=max(open_, slot),
        laag=min(open_, slot),
    )


def werkdagen(van: date, tot: date) -> list[date]:
    """Alle maandagen tot en met vrijdagen van ``van`` tot en met ``tot``."""
    dagen, dag = [], van
    while dag <= tot:
        if dag.weekday() < 5:
            dagen.append(dag)
        dag += timedelta(days=1)
    return dagen


def koersen_op(dagen, sloten: dict | None = None, standaard: float = 50.0, instrument: str = "X") -> list[Koers]:
    """Eén dagkoers per dag. ``sloten`` geeft per datum een eigen slot, de rest krijgt ``standaard``."""
    sloten = sloten or {}
    koersen = []
    for dag in dagen:
        middernacht = datetime(dag.year, dag.month, dag.day, tzinfo=UTC)
        slot = float(sloten.get(dag, standaard))
        koersen.append(
            Koers(
                instrument,
                middernacht + timedelta(hours=16, minutes=30),
                slot,
                open=slot,
                opent=middernacht + timedelta(hours=8),
            )
        )
    return koersen


def dagkaarsen(sloten, begin: date = date(2024, 1, 1), instrument: str = "X", zonder=()) -> list[Koers]:
    """Kaarsen van 00:00 tot 00:00 UTC, zeven dagen per week, één slot per dag vanaf ``begin``.

    De opening is het vorige slot. ``zonder`` zijn de volgnummers van dagen die ontbreken.
    """
    koersen, vorige = [], float(sloten[0])
    for nummer, slot in enumerate(sloten):
        opent = datetime(begin.year, begin.month, begin.day, tzinfo=UTC) + timedelta(days=nummer)
        if nummer not in zonder:
            koersen.append(Koers(instrument, opent + timedelta(days=1), float(slot), open=vorige, opent=opent))
        vorige = float(slot)
    return koersen


def doelen(uitkomst, instrument: str = "X") -> list[tuple[str, float]]:
    """De stappen waarop een strategie een doel opgaf, als (dag, gewicht)."""
    return [
        (stap["nu"][:10], stap["besluit"]["doel"][instrument])
        for stap in uitkomst.stappen
        if stap["besluit"]["doel"] is not None
    ]


class Script:
    """Speelt een vaste lijst besluiten af en onthoudt wat hij te zien kreeg."""

    def __init__(self, besluiten=()):
        self.besluiten = list(besluiten)
        self.gezien: list[dict] = []

    def beslis(self, zicht: dict) -> Besluit:
        self.gezien.append(zicht)
        return self.besluiten.pop(0) if self.besluiten else Besluit()


class Kapot:
    def beslis(self, zicht: dict) -> Besluit:
        raise RuntimeError("deze strategie is stuk")


class ValtOm:
    """Heeft de knoppen van een echte regel, maar valt om bij de eerste stap."""

    def __init__(self, instrument: str, weken: int = 1):
        self.instrument = instrument

    def beslis(self, zicht: dict) -> Besluit:
        raise RuntimeError("omgevallen")


class GeenBesluit:
    def beslis(self, zicht: dict):
        return {"doel": {"X": 1.0}}


class Traag:
    def beslis(self, zicht: dict) -> Besluit:
        time.sleep(30)
        return Besluit()


class Wispelturig:
    """Geeft bij dezelfde beelden elke keer een ander antwoord."""

    def beslis(self, zicht: dict) -> Besluit:
        return Besluit(reden=str(random.SystemRandom().random()))


class KijktInHetGeheugen:
    """Vertelt wat er in zijn eigen proces op de plek van ``GEHEIM`` staat."""

    def beslis(self, zicht: dict) -> Besluit:
        return Besluit(reden=str(GEHEIM))


class LeestBijHetOpstarten:
    """Grijpt al bij het opstarten naar de data, nog vóór de eerste stap."""

    def __init__(self, pad: str):
        with open(pad, encoding="utf-8") as bestand:
            self.gelezen = bestand.read()

    def beslis(self, zicht: dict) -> Besluit:
        return Besluit()


class StartEenProgramma:
    def beslis(self, zicht: dict) -> Besluit:
        subprocess.run(["true"], check=False)
        return Besluit()
