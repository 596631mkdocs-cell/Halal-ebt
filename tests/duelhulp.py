"""Hulpmiddelen voor de tests van het naspelen: vier verzonnen markten en een verzonnen wisselkoers."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from halal_ebt.bewakers import ShariaBewaker
from halal_ebt.eisen import C1, H1, Speelveld
from halal_ebt.gevoel import naspelen, oefenen
from halal_ebt.gevoel.deelnemers import Deelnemer
from halal_ebt.gevoel.markten import Markt, van_veld
from halal_ebt.gevoel.model import NepModel
from halal_ebt.kern import UTC, Waarneming
from halal_ebt.kunstdata import toevalspad

GOUD = toevalspad(700, 1, instrument="goud", begin=date(2019, 6, 3), start=40.0, beweging=0.01)
ZILVER = toevalspad(700, 3, instrument="zilver", begin=date(2019, 6, 3), start=15.0, beweging=0.02)
BITCOIN = toevalspad(1000, 2, instrument="bitcoin", begin=date(2019, 6, 1), start=9000.0, beweging=0.03, zeven_dagen=True)
ETHER = toevalspad(1000, 4, instrument="ether", begin=date(2019, 6, 1), start=200.0, beweging=0.04, zeven_dagen=True)
EERSTE, LAATSTE = date(2021, 11, 1), date(2021, 12, 15)  # 33 werkdagen en 45 dagen
WEINIG = 8  # willekeurige handelaren per markt in de tests: met de 200 van het echte naspelen duurt elke test seconden langer


def vier_markten() -> list[Markt]:
    """Goud, zilver, bitcoin en ether op verzonnen koersen, elk met het speelveld van de toets van spoor B."""
    bewaker = ShariaBewaker({"goud", "zilver"}, afwikkel_koersen=2)
    metalen = Speelveld(GOUD + ZILVER, kosten=H1.kosten, uitvoerprijs="slot", sharia=bewaker, verboden_paden=["/nergens"])
    munten = Speelveld(BITCOIN + ETHER, kosten=C1.kosten)
    return [
        van_veld("goud", H1, metalen),
        van_veld("zilver", H1, metalen),
        van_veld("bitcoin", C1, munten),
        van_veld("ether", C1, munten),
    ]


def eurusd(van: date = date(2021, 1, 1), tot: date = date(2021, 12, 31), waarde: float = 1.10) -> list[Waarneming]:
    """Een referentiekoers op elke werkdag, bekend om 16:00 UTC, zoals de lader van de ECB hem geeft."""
    koersen, dag = [], van
    while dag <= tot:
        if dag.weekday() < 5:
            koersen.append(Waarneming("eurusd", dag.isoformat(), waarde, datetime(dag.year, dag.month, dag.day, 16, tzinfo=UTC)))
        dag += timedelta(days=1)
    return koersen


def nep(deelnemer: Deelnemer) -> NepModel:
    """Het nepmodel van het oefenen: willekeurige antwoorden, bij dezelfde vraag altijd dezelfde."""
    return NepModel(deelnemer.model, oefenen.willekeurig_antwoord)


def speel(deelnemer: Deelnemer, uit, *, eerste: date = EERSTE, laatste: date = LAATSTE, **keuzes) -> naspelen.Nagespeeld:
    """Laat een deelnemer de vier verzonnen markten naspelen, in dit proces en met weinig willekeurige handelaren."""
    markten = keuzes.pop("markten", None) or vier_markten()
    keuzes.setdefault("maak_model", nep)
    keuzes.setdefault("eurusd", eurusd())
    keuzes.setdefault("apart_proces", False)
    keuzes.setdefault("willekeurige_handelaren", WEINIG)
    return naspelen.naspeel(
        markten, deelnemer, uit, eerste=eerste, laatste={markt.naam: laatste for markt in markten}, **keuzes
    )
