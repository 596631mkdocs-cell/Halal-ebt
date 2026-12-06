"""De regels van spoor B doen wat in de voorregistratie staat, en de tegenstanders weten niets."""

from datetime import date, datetime

import pytest

from halal_ebt.kern import UTC, Waarneming
from halal_ebt.kunstdata import toevalspad
from halal_ebt.regels.c1_weekmomentum import WeekMomentum
from halal_ebt.regels.h1_trend import TrendPerMaand
from halal_ebt.regels.h2_verhouding import WisselOpVerhouding
from halal_ebt.tijdmachine import speel
from halal_ebt.wereld import Wereld
from hulp import dagkaarsen, doelen, koersen_op, werkdagen

H1 = "halal_ebt.regels.h1_trend:TrendPerMaand"
H2 = "halal_ebt.regels.h2_verhouding:WisselOpVerhouding"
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


def test_h1_kijkt_twaalf_maanden_terug():
    koersen, _ = _een_jaar()
    uitkomst = h1(koersen)
    assert doelen(uitkomst) == [("2023-12-29", 1.0)]
    eerder = [stap["besluit"]["reden"] for stap in uitkomst.stappen if stap["nu"].startswith("2023-11-30")]
    assert eerder == ["te weinig geschiedenis voor 12 maanden terug"]


def test_h1_de_lat_ligt_op_nul():
    """Contant geld levert niets op: elk positief rendement over twaalf maanden is genoeg."""
    dagen = werkdagen(date(2022, 12, 1), date(2024, 1, 5))
    for eind, gewicht in ((100.01, 1.0), (100, 0.0), (99.99, 0.0)):
        koersen = koersen_op(dagen, {date(2022, 12, 30): 100, date(2023, 12, 29): eind}, standaard=80)
        assert doelen(h1(koersen)) == [("2023-12-29", gewicht)]


def test_h1_negeert_rentecijfers():
    koersen, _ = _een_jaar()
    rentes = [Waarneming("rente", "2023-06", 10.0, datetime(2023, 6, 1, 9, tzinfo=UTC))]
    assert doelen(h1(koersen, rentes)) == [("2023-12-29", 1.0)]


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
    with pytest.raises(ValueError, match="minstens 2 maandeinden"):
        WisselOpVerhouding("A/B", maanden=1)
    for geen_paar in ("A", "A/A", "A/B/C", "A/", "A / B"):
        with pytest.raises(ValueError, match="paar"):
            WisselOpVerhouding(geen_paar)


# ------------------------------------------------- H2: wisselen op de verhouding


def _paar(dagen, verhoudingen: dict, tussendoor: float = 9.0, zonder_b=()) -> list:
    """B staat stil op 10. A volgt de opgegeven verhouding A/B per datum; op andere dagen is ze ``tussendoor``."""
    a = koersen_op(dagen, {dag: 10 * waarde for dag, waarde in verhoudingen.items()}, 10 * tussendoor, instrument="A")
    return a + koersen_op([dag for dag in dagen if dag not in zonder_b], standaard=10, instrument="B")


def h2(koersen, **instellingen):
    wereld = Wereld(koersen, begin=instellingen.pop("begin", None))
    return speel(wereld, H2, {"instrument": "A/B", **instellingen}, apart_proces=False)


def test_h2_kiest_op_de_laatste_werkdag_van_de_maand_het_goedkope_van_de_twee():
    maandeinden = {date(2024, 1, 31): 4, date(2024, 2, 29): 6, date(2024, 3, 29): 5, date(2024, 4, 30): 5}
    uitkomst = h2(_paar(werkdagen(date(2024, 1, 1), date(2024, 5, 3)), maandeinden), maanden=2)
    # Eind januari is er nog geen tweede maandeinde. Eind februari staat de verhouding (6) boven haar
    # gemiddelde (5): B is goedkoop. Eind maart eronder (5 tegen 5,5): A. Eind april precies gelijk: A.
    # Wat de verhouding halverwege de maand deed (9), telt niet.
    assert doelen(uitkomst, "B") == [("2024-02-29", 1.0), ("2024-03-29", 0.0), ("2024-04-30", 0.0)]
    assert doelen(uitkomst, "A") == [("2024-02-29", 0.0), ("2024-03-29", 1.0), ("2024-04-30", 1.0)]
    assert [(u.instrument, u.tijd.date(), u.stuks > 0) for u in uitkomst.uitvoeringen] == [
        ("B", date(2024, 3, 1), True),  # gekocht op de eerste handelsdag na het besluit
        ("B", date(2024, 4, 1), False),
        ("A", date(2024, 4, 1), True),  # deze wereld heeft geen bewaker die op de afwikkeling wacht
    ]
    (besluit,) = [stap["besluit"] for stap in uitkomst.stappen if stap["nu"].startswith("2024-02-29")]
    assert besluit["reden"] == "verhouding A/B eind 2024-02: 6.0000 tegen gemiddeld 5.0000 over 2 maandeinden, dus B"


def test_h2_vangnet_als_een_van_de_twee_op_het_maandeinde_geen_koers_heeft():
    maandeinden = {date(2024, 1, 31): 4, date(2024, 2, 29): 6, date(2024, 3, 29): 5, date(2024, 4, 30): 7}
    dagen = werkdagen(date(2024, 1, 1), date(2024, 5, 3))
    uitkomst = h2(_paar(dagen, maandeinden, zonder_b={date(2024, 3, 29)}), maanden=2)
    # Op 29 maart heeft alleen A een koers: geen besluit. Het valt op 1 april, met het laatste slot van maart
    # van allebei: A van de 29e, B van de 28e.
    assert doelen(uitkomst, "B") == [("2024-02-29", 1.0), ("2024-04-01", 0.0), ("2024-04-30", 1.0)]
    (inhaal,) = [stap for stap in uitkomst.stappen if stap["nu"].startswith("2024-04-01")]
    assert "eind 2024-03: 5.0000 tegen gemiddeld 5.5000" in inhaal["besluit"]["reden"]


def test_h2_middelt_over_twaalf_maandeinden_en_wacht_tot_die_er_zijn():
    dagen = werkdagen(date(2022, 12, 1), date(2024, 1, 5))
    laatste = {(dag.year, dag.month): dag for dag in dagen}  # de laatste werkdag van elke maand
    maandeinden = {dag: 5 for dag in laatste.values()}
    maandeinden[laatste[(2023, 11)]] = 5.01  # net boven het gemiddelde van de twaalf: (11 x 5 + 5,01) / 12
    maandeinden[laatste[(2023, 12)]] = 5.0
    uitkomst = h2(_paar(dagen, maandeinden))
    assert doelen(uitkomst, "B") == [("2023-11-30", 1.0), ("2023-12-29", 0.0)]
    eerder = [stap["besluit"]["reden"] for stap in uitkomst.stappen if stap["nu"].startswith("2023-10-31")]
    assert eerder == ["te weinig geschiedenis voor een gemiddelde over 12 maandeinden"]


def test_h2_begint_midden_in_de_data_met_de_voorgeschiedenis():
    dagen = werkdagen(date(2023, 12, 1), date(2024, 2, 9))
    koersen = _paar(dagen, {date(2023, 12, 29): 4, date(2024, 1, 31): 6})
    uitkomst = h2(koersen, maanden=2, begin=datetime(2024, 2, 1, tzinfo=UTC))
    assert doelen(uitkomst, "B") == [("2024-02-01", 1.0)]  # het signaal van eind januari, direct bij de start
    assert [(u.instrument, u.tijd.date()) for u in uitkomst.uitvoeringen] == [("B", date(2024, 2, 2))]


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
