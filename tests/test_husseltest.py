"""De husseltest: het verleden blijft staan, de toekomst wordt onzin, en lekken vallen op."""

from datetime import datetime

import pytest

from halal_ebt.husseltest import SOORTEN, hussel, husseltest
from halal_ebt.kern import UTC
from halal_ebt.kunstdata import reeks_met_herzieningen, toevalspad
from halal_ebt.proeflekken import opvullen_met_volgende
from halal_ebt.wereld import Wereld
from hulp import Script

H1 = "halal_ebt.regels.h1_trend:TrendPerMaand"
VASTHOUDEN = "halal_ebt.regels.tegenstanders:Vasthouden"
KUNST = {"instrument": "KUNST"}


def gewoon(koersen, waarnemingen):
    return Wereld(koersen, waarnemingen)


@pytest.mark.parametrize("soort", SOORTEN)
def test_hussel_laat_het_verleden_staan_en_verandert_de_hele_toekomst(soort):
    koersen = toevalspad(60, 1)
    cijfers = reeks_met_herzieningen(koersen, 2, elke=5, vertraging_dagen=3)
    grens = koersen[29].tijd
    nieuwe_koersen, nieuwe_cijfers = hussel(koersen, cijfers, grens, soort)

    def sleutel(cijfer):
        return (cijfer.bekend_op, cijfer.reeks, cijfer.periode)

    assert [koers for koers in nieuwe_koersen if koers.tijd <= grens] == koersen[:30]
    assert [c for c in nieuwe_cijfers if c.bekend_op <= grens] == sorted(
        (c for c in cijfers if c.bekend_op <= grens), key=sleutel
    )

    straks = [koers for koers in nieuwe_koersen if koers.tijd > grens]
    oud = {sleutel(c): c.waarde for c in cijfers if c.bekend_op > grens}
    nieuw = {sleutel(c): c.waarde for c in nieuwe_cijfers if c.bekend_op > grens}
    assert len(oud) > 5
    if soort == "weg":
        assert straks == [] and nieuw == {}
        return
    assert [koers.tijd for koers in straks] == [koers.tijd for koers in koersen[30:]]
    assert all(na.slot != voor.slot and na.open != voor.open for na, voor in zip(straks, koersen[30:]))
    assert all(koers.laag <= koers.slot <= koers.hoog for koers in straks)
    assert nieuw.keys() == oud.keys() and all(nieuw[s] != oud[s] for s in oud)
    if soort == "vlak":
        assert {koers.slot for koers in straks} == {koersen[29].slot}


def test_een_eerlijke_regel_doorstaat_de_husseltest():
    uitslag = husseltest(
        gewoon, toevalspad(400, 3), strategie=H1, instellingen={**KUNST, "maanden": 3}, grenzen=6, apart_proces=False
    )
    assert uitslag.geslaagd and uitslag.getoetst == 30 and len(uitslag.grenzen) == 6


def test_een_enkele_proef_mist_een_zeldzaam_lek_en_alle_momenten_vinden_het():
    """Eén ontbrekende dag, opgevuld met de koers van de dag erna: zichtbaar op precies één moment."""
    koersen = toevalspad(30, 4)
    weg = koersen.pop(20)
    assert weg.tijd == datetime(2000, 1, 31, 16, 30, tzinfo=UTC)

    def met_lek(k, w):
        return Wereld(*opvullen_met_volgende(k, w))

    een = husseltest(
        met_lek, koersen, strategie=VASTHOUDEN, instellingen=KUNST, grenzen=[koersen[10].tijd], apart_proces=False
    )
    assert een.geslaagd and een.getoetst == 5  # hier is niets te zien, en toch zit het lek erin

    alle = husseltest(met_lek, koersen, strategie=VASTHOUDEN, instellingen=KUNST, grenzen="alle", apart_proces=False)
    assert not alle.geslaagd and alle.getoetst == 29 * 5
    assert {afwijking.grens for afwijking in alle.afwijkingen} == {weg.tijd}
    assert {afwijking.soort for afwijking in alle.afwijkingen} == set(SOORTEN)

    zonder_lek = husseltest(gewoon, koersen, strategie=VASTHOUDEN, instellingen=KUNST, grenzen="alle", apart_proces=False)
    assert zonder_lek.geslaagd


def test_een_strategie_die_elke_keer_iets_anders_zegt_valt_op_tenzij_alleen_het_dossier_telt():
    koersen = toevalspad(10, 1)
    streng = husseltest(gewoon, koersen, strategie="hulp:Wispelturig", grenzen=2, soorten=["ruis"], apart_proces=False)
    assert not streng.geslaagd and {afwijking.wat for afwijking in streng.afwijkingen} == {"besluit"}
    mild = husseltest(
        gewoon,
        koersen,
        strategie="hulp:Wispelturig",
        grenzen=2,
        soorten=["ruis"],
        apart_proces=False,
        vergelijk_besluiten=False,
    )
    assert mild.geslaagd


def test_de_momenten_zijn_gespreid_en_het_laatste_valt_af():
    koersen = toevalspad(10, 1)
    opties = dict(strategie=VASTHOUDEN, instellingen=KUNST, soorten=["weg"], apart_proces=False)
    drie = husseltest(gewoon, koersen, grenzen=3, **opties)
    assert drie.grenzen == [koersen[0].tijd, koersen[4].tijd, koersen[8].tijd]
    alle = husseltest(gewoon, koersen, grenzen="alle", **opties)
    assert alle.grenzen == [koers.tijd for koers in koersen[:-1]] and alle.getoetst == 9
    with pytest.raises(ValueError):
        husseltest(gewoon, koersen, grenzen="sommige", **opties)


def test_een_strategie_als_object_of_een_onbekende_soort_onzin_wordt_geweigerd():
    koersen = toevalspad(10, 1)
    with pytest.raises(ValueError):
        husseltest(gewoon, koersen, strategie=Script())
    with pytest.raises(ValueError):
        hussel(koersen, [], koersen[4].tijd, "chaos")
