"""De regels van spoor B doen wat in de voorregistratie staat, en de tegenstanders weten niets."""

from datetime import date, datetime

import pytest

from halal_ebt.kern import UTC, Waarneming
from halal_ebt.kunstdata import toevalspad
from halal_ebt.regels.c1_weekmomentum import WeekMomentum
from halal_ebt.regels.h1_trend import TrendPerMaand
from halal_ebt.tijdmachine import speel
from halal_ebt.wereld import Wereld
from hulp import dagkaarsen, doelen, koersen_op, werkdagen

H1 = "halal_ebt.regels.h1_trend:TrendPerMaand"
C1 = "halal_ebt.regels.c1_weekmomentum:WeekMomentum"
VASTHOUDEN = "halal_ebt.regels.tegenstanders:Vasthouden"
WILLEKEURIG = "halal_ebt.regels.tegenstanders:Willekeurig"


def h1(koersen, waarnemingen=(), **instellingen):
    wereld = Wereld(koersen, waarnemingen, begin=instellingen.pop("begin", None))
    return speel(wereld, H1, {"instrument": "X", **instellingen}, apart_proces=False)


def c1(koersen, **instellingen):
    return speel(Wereld(koersen), C1, {"instrument": "X", **instellingen}, apart_proces=False)


# ------------------------------------------------------------------ H1: trend per maand


def test_h1_beslist_op_de_laatste_werkdag_van_de_maand_met_alleen_de_maandsloten():
    sloten = {date(2024, 1, 31): 100, date(2024, 2, 29): 110, date(2024, 3, 29): 105, date(2024, 4, 30): 105}
    koersen = koersen_op(werkdagen(date(2024, 1, 1), date(2024, 5, 3)), sloten, standaard=50)
    uitkomst = h1(koersen, maanden=1)
    # Januari heeft nog geen maand om mee te vergelijken. Eind april is het rendement precies nul: contant.
    assert doelen(uitkomst) == [("2024-02-29", 1.0), ("2024-03-29", 0.0), ("2024-04-30", 0.0)]
    assert [(u.tijd.date(), u.stuks > 0) for u in uitkomst.uitvoeringen] == [
        (date(2024, 3, 1), True),  # gekocht op de eerste handelsdag na het besluit
        (date(2024, 4, 1), False),
    ]


def test_h1_vangnet_als_het_maandeinde_op_een_feestdag_valt():
    """Goede Vrijdag 29 maart 2024 en Paasmaandag 1 april: geen koers."""
    feestdagen = (date(2024, 3, 29), date(2024, 4, 1))
    dagen = [dag for dag in werkdagen(date(2024, 1, 1), date(2024, 5, 3)) if dag not in feestdagen]
    sloten = {
        date(2024, 1, 31): 100,
        date(2024, 2, 29): 110,
        date(2024, 3, 27): 120,
        date(2024, 3, 28): 105,  # het laatste slot van maart: lager dan eind februari
        date(2024, 4, 30): 105,
    }
    uitkomst = h1(koersen_op(dagen, sloten, standaard=50), maanden=1)
    assert doelen(uitkomst) == [("2024-02-29", 1.0), ("2024-04-02", 0.0), ("2024-04-30", 0.0)]
    (inhaal,) = [stap for stap in uitkomst.stappen if stap["nu"].startswith("2024-04-02")]
    assert "tot en met 2024-03" in inhaal["besluit"]["reden"]


def _een_jaar(rentes=()):
    """Eind 2022 staat de koers op 100, eind 2023 op 103: drie procent in twaalf maanden."""
    dagen = werkdagen(date(2022, 12, 1), date(2024, 1, 5))
    koersen = koersen_op(dagen, {date(2022, 12, 30): 100, date(2023, 12, 29): 103}, standaard=80)
    return koersen, list(rentes)


def _rente(procent, bekend_op=None):
    """De rente van elke maand van 2023, standaard gepubliceerd op de eerste van die maand."""
    return [
        Waarneming("rente", f"2023-{maand:02d}", procent, bekend_op or datetime(2023, maand, 1, 9, tzinfo=UTC))
        for maand in range(1, 13)
    ]


def test_h1_kijkt_twaalf_maanden_terug():
    koersen, _ = _een_jaar()
    uitkomst = h1(koersen)
    assert doelen(uitkomst) == [("2023-12-29", 1.0)]
    eerder = [stap["besluit"]["reden"] for stap in uitkomst.stappen if stap["nu"].startswith("2023-11-30")]
    assert eerder == ["te weinig geschiedenis voor 12 maanden terug"]


@pytest.mark.parametrize("procent, gewicht", [(4.0, 0.0), (3.1, 0.0), (2.9, 1.0), (2.0, 1.0)])
def test_h1_trekt_de_rente_over_dezelfde_twaalf_maanden_af(procent, gewicht):
    koersen, rentes = _een_jaar(_rente(procent))
    assert doelen(h1(koersen, rentes, rentereeks="rente")) == [("2023-12-29", gewicht)]


def test_h1_gebruikt_de_rente_zoals_die_op_het_beslismoment_bekend_was():
    te_laat = _rente(2.0, bekend_op=datetime(2024, 1, 3, 9, tzinfo=UTC))
    koersen, rentes = _een_jaar(_rente(4.0) + te_laat)
    assert doelen(h1(koersen, rentes, rentereeks="rente")) == [("2023-12-29", 0.0)]

    op_tijd = _rente(2.0, bekend_op=datetime(2023, 12, 20, 9, tzinfo=UTC))
    koersen, rentes = _een_jaar(_rente(4.0) + op_tijd)
    assert doelen(h1(koersen, rentes, rentereeks="rente")) == [("2023-12-29", 1.0)]


def test_h1_zonder_rentecijfers_geen_besluit():
    koersen, _ = _een_jaar()
    uitkomst = h1(koersen, rentereeks="rente")
    assert doelen(uitkomst) == []
    redenen = [stap["besluit"]["reden"] for stap in uitkomst.stappen if stap["nu"].startswith("2023-12-29")]
    assert redenen == ["de rente over deze periode ontbreekt"]


def test_h1_begint_midden_in_de_data_met_de_voorgeschiedenis():
    dagen = werkdagen(date(2023, 12, 1), date(2024, 2, 9))
    koersen = koersen_op(dagen, {date(2023, 12, 29): 100, date(2024, 1, 31): 101}, standaard=90)
    uitkomst = h1(koersen, maanden=1, begin=datetime(2024, 2, 1, tzinfo=UTC))
    assert uitkomst.stappen[0]["nu"] == "2024-02-01T16:30:00Z"
    assert doelen(uitkomst) == [("2024-02-01", 1.0)]  # het signaal van eind januari, direct bij de start
    assert uitkomst.uitvoeringen[0].tijd.date() == date(2024, 2, 2)


def test_ongeldige_instellingen_worden_geweigerd():
    with pytest.raises(ValueError):
        TrendPerMaand("X", maanden=0)
    with pytest.raises(ValueError):
        WeekMomentum("X", weken=0)


# --------------------------------------------------------------- C1: momentum per week


def _vier_weken():
    """Vanaf maandag 1 januari 2024. Alleen de sloten van zondag doen ertoe: 100, 110, 105 en 105."""
    sloten = [70.0] * 28
    sloten[6], sloten[13], sloten[20], sloten[27] = 100, 110, 105, 105
    return sloten


def test_c1_beslist_op_de_weekgrens_met_alleen_de_sloten_van_zondag():
    uitkomst = c1(dagkaarsen(_vier_weken()))
    # Na week 1 is er nog geen week om mee te vergelijken. Na week 4 is het rendement precies nul: contant.
    assert doelen(uitkomst) == [("2024-01-15", 1.0), ("2024-01-22", 0.0), ("2024-01-29", 0.0)]
    assert [stap["nu"][11:] for stap in uitkomst.stappen if stap["besluit"]["doel"]] == ["00:00:00Z"] * 3
    koop, verkoop = uitkomst.uitvoeringen
    # Uitgevoerd tegen de opening van de dagkaars die op de weekgrens begint.
    assert (koop.besloten_op, koop.prijs) == (datetime(2024, 1, 15, tzinfo=UTC), 110)
    assert (verkoop.besloten_op, verkoop.prijs) == (datetime(2024, 1, 22, tzinfo=UTC), 105)


def test_c1_met_twee_weken_terugkijken():
    assert doelen(c1(dagkaarsen(_vier_weken()), weken=2)) == [("2024-01-22", 1.0), ("2024-01-29", 0.0)]


def test_c1_vangnet_als_de_kaars_van_zondag_ontbreekt():
    sloten = _vier_weken()
    sloten[12] = 120  # zaterdag 13 januari
    uitkomst = c1(dagkaarsen(sloten, zonder={13}))
    # Het besluit valt een dag later, met het slot van zaterdag: dat is precies 24 uur oud.
    assert doelen(uitkomst) == [("2024-01-16", 1.0), ("2024-01-22", 0.0), ("2024-01-29", 0.0)]


def test_c1_slaat_een_week_over_als_het_laatste_slot_te_oud_is():
    uitkomst = c1(dagkaarsen(_vier_weken(), zonder={12, 13}))
    # Zonder zaterdag en zondag is er op 15 januari geen bruikbaar slot. Die week vervalt, en de
    # week erna ook, want die heeft het slot van 15 januari nodig als beginpunt.
    assert doelen(uitkomst) == [("2024-01-29", 0.0)]
    redenen = {stap["besluit"]["reden"] for stap in uitkomst.stappen if stap["nu"][:10] in ("2024-01-16", "2024-01-22")}
    assert redenen == {"te weinig of onvolledige geschiedenis voor deze week"}


# ------------------------------------------------------------------- de tegenstanders


def test_vasthouden_koopt_een_keer_en_blijft_zitten():
    koersen = toevalspad(50, 1)
    uitkomst = speel(Wereld(koersen), VASTHOUDEN, {"instrument": "KUNST"}, apart_proces=False)
    (koop,) = uitkomst.uitvoeringen
    assert koop.tijd == koersen[1].tijd and koop.prijs == koersen[1].open
    assert uitkomst.eindwaarde == pytest.approx(1000 * koersen[-1].slot / koersen[1].open)


def test_willekeurig_kijkt_niet_naar_de_koersen():
    instellingen = {"instrument": "KUNST", "zaad": 7, "kans_in": 0.3, "kans_uit": 0.3}
    een = speel(Wereld(toevalspad(200, 1)), WILLEKEURIG, instellingen, apart_proces=False)
    twee = speel(Wereld(toevalspad(200, 2)), WILLEKEURIG, instellingen, apart_proces=False)
    assert [stap["besluit"] for stap in een.stappen] == [stap["besluit"] for stap in twee.stappen]
    assert len(een.uitvoeringen) > 20

    ander_zaad = speel(Wereld(toevalspad(200, 1)), WILLEKEURIG, {**instellingen, "zaad": 8}, apart_proces=False)
    assert [stap["besluit"] for stap in een.stappen] != [stap["besluit"] for stap in ander_zaad.stappen]
