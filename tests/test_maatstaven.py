"""Maatstaven: rendement, terugval, en of een verschil groter is dan toeval."""

import math
from datetime import datetime, timedelta

import pytest

from halal_ebt.kern import UTC, Besluit
from halal_ebt.maatstaven import (
    grootste_terugval,
    samenvatting,
    stapsrendementen,
    totaalrendement,
    vergelijk,
    verschil,
    willekeurtoets,
)
from halal_ebt.tijdmachine import speel
from halal_ebt.wereld import Stand, Wereld
from hulp import Script, dagkoers

VASTHOUDEN = "halal_ebt.regels.tegenstanders:Vasthouden"
KOOP, VERKOOP = Besluit(doel={"X": 1.0}), Besluit(doel={"X": 0.0})


def verloop(*waarden):
    begin = datetime(2024, 1, 1, tzinfo=UTC)
    return [Stand(begin + timedelta(days=dag), waarde, 1.0) for dag, waarde in enumerate(waarden)]


def golven(dagen=200, blok=10):
    """Tien dagen een procent omhoog, tien dagen een procent omlaag, en zo verder."""
    koersen, vorige = [], 100.0
    for dag in range(dagen):
        slot = vorige * (1.01 if (dag // blok) % 2 == 0 else 0.99)
        koersen.append(dagkoers(dag + 1, vorige, slot))
        vorige = slot
    return koersen


def helderziende(dagen=200, blok=10):
    """Besluiten van iemand die de golven kent: instappen vóór elke stijging, uitstappen vóór elke daling."""
    besluiten = []
    for stap in range(dagen):
        morgen = stap + 1
        if stap == 0:
            besluiten.append(KOOP)
        elif morgen % blok == 0 and morgen < dagen:
            besluiten.append(KOOP if (morgen // blok) % 2 == 0 else VERKOOP)
        else:
            besluiten.append(Besluit())
    return besluiten


def test_rendement_en_terugval():
    reeks = verloop(100, 120, 90, 108)
    assert totaalrendement(reeks) == pytest.approx(0.08)
    assert stapsrendementen(reeks) == pytest.approx([0.2, -0.25, 0.2])
    assert grootste_terugval(reeks) == pytest.approx(0.25)  # van 120 naar 90
    assert grootste_terugval(verloop(100, 101, 102)) == 0.0


def test_verschil_is_het_gemiddelde_gedeeld_door_de_standaardfout():
    uitslag = verschil([0.01, 0.03, 0.0], [0.0, 0.0, 0.0])
    # verschillen 0,01 0,03 en 0: gemiddeld 0,0133, standaarddeviatie 0,0153, gedeeld door wortel 3
    assert uitslag.aantal == 3
    assert uitslag.gemiddeld == pytest.approx(0.04 / 3)
    assert uitslag.standaardfout == pytest.approx(math.sqrt(0.0007 / 3 / 3))
    assert uitslag.t == pytest.approx(uitslag.gemiddeld / uitslag.standaardfout)
    assert not uitslag.groter_dan_toeval

    assert verschil([0.01, 0.02], [0.01, 0.02]).t == 0.0
    assert verschil([0.5, 0.75], [0.25, 0.5]).t == math.inf  # elke stap precies evenveel beter
    assert verschil([0.25, 0.5], [0.5, 0.75]).t == -math.inf
    assert verschil([0.011, 0.029, 0.021, 0.019], [0.0, 0.0, 0.0, 0.0]).groter_dan_toeval
    with pytest.raises(ValueError):
        verschil([0.01], [0.01])
    with pytest.raises(ValueError):
        verschil([0.01, 0.02], [0.01])


def test_vergelijken_kan_alleen_over_dezelfde_stappen():
    koersen = golven(40)
    lang = speel(Wereld(koersen), VASTHOUDEN, {"instrument": "X"}, apart_proces=False)
    kort = speel(Wereld(koersen[:30]), VASTHOUDEN, {"instrument": "X"}, apart_proces=False)
    assert vergelijk(lang, lang).t == 0.0
    with pytest.raises(ValueError):
        vergelijk(lang, kort)


def test_wie_de_toekomst_kent_verslaat_vasthouden_en_alle_willekeurige_handelaren():
    koersen = golven()
    ziener = speel(Wereld(koersen), Script(helderziende()), apart_proces=False)
    vasthouden = speel(Wereld(koersen), VASTHOUDEN, {"instrument": "X"}, apart_proces=False)

    cijfers = samenvatting(ziener)
    assert cijfers["rendement"] == pytest.approx(1.01**99 - 1)  # alle stijgende dagen behalve de eerste
    assert cijfers["transacties"] == 20 and cijfers["kosten"] == 0
    assert cijfers["grootste_terugval"] == pytest.approx(0.0)
    assert 0.45 < cijfers["deel_van_de_tijd_belegd"] < 0.55
    # Vasthouden: van de eerste top (dag 10) naar het laatste dal (dag 200), negen golven lager.
    assert samenvatting(vasthouden)["grootste_terugval"] == pytest.approx(1 - 0.99**10 * (1.01 * 0.99) ** 90)

    assert vergelijk(ziener, vasthouden).t > 5
    toets = willekeurtoets(lambda: Wereld(koersen), ziener, "X", aantal=100, zaad=1)
    assert toets.aantal == 100 and toets.deel_minstens_zo_goed == 0.0
    assert toets.mediaan < cijfers["rendement"] / 5


def test_de_willekeurtoets_zegt_niets_als_er_niets_te_timen_valt():
    koersen = golven()
    vasthouden = speel(Wereld(koersen), VASTHOUDEN, {"instrument": "X"}, apart_proces=False)
    stilzitter = speel(Wereld(koersen), Script(), apart_proces=False)
    assert willekeurtoets(lambda: Wereld(koersen), vasthouden, "X") is None  # altijd belegd
    assert willekeurtoets(lambda: Wereld(koersen), stilzitter, "X") is None  # nooit belegd
