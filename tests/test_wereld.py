"""De wereld: wat zichtbaar is, tegen welke koers er wordt uitgevoerd, en wat de bewakers weigeren."""

from datetime import datetime, timedelta

import pytest

from halal_ebt.bewakers import RisicoBewaker, ShariaBewaker
from halal_ebt.kern import UTC, Besluit, Koers, Waarneming, tekst_naar_tijd
from halal_ebt.kosten import Kostenmodel
from halal_ebt.tijdmachine import speel
from halal_ebt.wereld import Wereld
from hulp import Script, dagkoers

DRIE_DAGEN = [dagkoers(1, 100, 100), dagkoers(2, 110, 120), dagkoers(3, 130, 130)]
KOOP = Besluit(doel={"X": 1.0})
VERKOOP = Besluit(doel={"X": 0.0})


def test_uitvoering_tegen_de_volgende_opening_en_niet_tegen_de_beslisprijs():
    uitkomst = speel(Wereld(DRIE_DAGEN), Script([KOOP]), apart_proces=False)
    (koop,) = uitkomst.uitvoeringen
    assert koop.prijs == 110  # de opening van dag 2, niet het slot van dag 1 (100)
    assert koop.besloten_op < koop.tijd
    assert koop.stuks == pytest.approx(1000 / 110)
    assert [stand.waarde for stand in uitkomst.verloop] == pytest.approx([1000, 1000 / 110 * 120, 1000 / 110 * 130])


def test_uitvoering_tegen_het_volgende_slot():
    uitkomst = speel(Wereld(DRIE_DAGEN, uitvoerprijs="slot"), Script([KOOP]), apart_proces=False)
    assert uitkomst.uitvoeringen[0].prijs == 120


def test_een_besluit_op_de_laatste_stap_wordt_niet_meer_uitgevoerd():
    uitkomst = speel(Wereld(DRIE_DAGEN), Script([Besluit(), Besluit(), KOOP]), apart_proces=False)
    assert uitkomst.uitvoeringen == []
    assert uitkomst.eindwaarde == 1000


def test_kosten_gaan_van_de_kas_en_de_kas_wordt_nooit_negatief():
    kosten = Kostenmodel("proef", commissie=0.01, spread=0.02, vast_per_order=1.0)
    wereld = Wereld(DRIE_DAGEN, kosten=kosten)
    uitkomst = speel(wereld, Script([KOOP, VERKOOP]), apart_proces=False)
    koop, verkoop = uitkomst.uitvoeringen
    assert koop.waarde == pytest.approx((1000 - 1) / 1.02)  # per kant 1 procent commissie en de halve spread
    assert koop.kosten == pytest.approx(koop.waarde * 0.02 + 1)
    assert verkoop.prijs == 130 and verkoop.stuks == pytest.approx(-koop.stuks)
    assert verkoop.kosten == pytest.approx(-verkoop.waarde * 0.02 + 1)
    assert uitkomst.eindwaarde == pytest.approx(-verkoop.waarde - verkoop.kosten)
    assert uitkomst.kosten == pytest.approx(koop.kosten + verkoop.kosten)
    assert wereld._kas >= 0 and wereld._stuks["X"] == 0.0


def test_dubbele_kosten_voor_de_stresstest():
    kosten = Kostenmodel("proef", commissie=0.001, spread=0.002, wisselkosten=0.0015, vast_per_order=1.0, beheer_per_jaar=0.002)
    dubbel = kosten.maal(2)
    assert dubbel.per_kant() == pytest.approx(2 * kosten.per_kant())
    assert dubbel.orderkosten(500) == pytest.approx(2 * kosten.orderkosten(500))
    assert dubbel.beheer_per_jaar == pytest.approx(0.004)


@pytest.mark.parametrize(
    "doel, woord",
    [
        ({"X": -0.5}, "short"),
        ({"X": 1.5}, "hefboom"),
        ({"X": 0.6, "Y": 0.6}, "hefboom"),
        ({"Z": 1.0}, "onbekend"),
    ],
)
def test_de_sharia_bewaker_weigert_short_hefboom_en_onbekende_instrumenten(doel, woord):
    koersen = DRIE_DAGEN + [dagkoers(dag, 50, 50, "Y") for dag in (1, 2, 3)]
    uitkomst = speel(Wereld(koersen), Script([Besluit(doel=doel)]), apart_proces=False)
    oordeel = uitkomst.stappen[0]["oordeel"]
    assert oordeel["akkoord"] is False and woord in oordeel["reden"]
    assert uitkomst.uitvoeringen == []


def test_niet_toegestaan_instrument_wordt_geweigerd():
    wereld = Wereld(DRIE_DAGEN, sharia=ShariaBewaker(toegestaan={"GOUD"}))
    uitkomst = speel(wereld, Script([KOOP]), apart_proces=False)
    assert "niet toegestaan" in uitkomst.stappen[0]["oordeel"]["reden"]


def test_de_risicobewaker_begrenst_wat_in_de_markt_mag():
    wereld = Wereld(DRIE_DAGEN, risico=RisicoBewaker(max_per_instrument=0.5))
    script = Script([KOOP, Besluit(doel={"X": 0.5})])
    uitkomst = speel(wereld, script, apart_proces=False)
    assert uitkomst.stappen[0]["oordeel"]["akkoord"] is False
    assert script.gezien[1]["oordeel"]["akkoord"] is False  # de strategie hoort de weigering bij de volgende stap
    assert uitkomst.stappen[1]["oordeel"]["akkoord"] is True
    assert uitkomst.uitvoeringen[0].waarde == pytest.approx(500)


def test_wachten_op_afwikkeling():
    koersen = [dagkoers(dag, 100, 100) for dag in range(1, 7)]
    wereld = Wereld(koersen, sharia=ShariaBewaker(afwikkel_koersen=2))
    uitkomst = speel(wereld, Script([KOOP, VERKOOP]), apart_proces=False)
    koop, verkoop = uitkomst.uitvoeringen
    assert koop.tijd == koersen[1].tijd  # gekocht op dag 2
    assert verkoop.tijd == koersen[3].tijd  # verkopen mag pas op dag 4, twee koersen later
    assert verkoop.besloten_op == koersen[1].tijd


def _twee_instrumenten(dagen: int = 9) -> list[Koers]:
    return [dagkoers(dag, 100, 100, instrument=naam) for dag in range(1, dagen + 1) for naam in ("X", "Y")]


def test_wie_op_de_opbrengst_wacht_koopt_pas_als_de_verkoop_is_afgewikkeld():
    """Van X naar Y wisselen: eerst verkopen, twee koersen wachten, dan pas kopen."""
    wissel = Besluit(doel={"X": 0.0, "Y": 1.0})
    script = [KOOP, Besluit(), Besluit(), wissel]

    bewaker = ShariaBewaker(afwikkel_koersen=2, opbrengst_afwachten=True)
    uitkomst = speel(Wereld(_twee_instrumenten(), sharia=bewaker), Script(script), apart_proces=False)
    gedaan = [(u.instrument, u.tijd.day, u.stuks > 0) for u in uitkomst.uitvoeringen]
    # De eerste koop wacht nergens op. Besloten op dag 4: X verkocht op dag 5, Y gekocht op dag 7.
    assert gedaan == [("X", 2, True), ("X", 5, False), ("Y", 7, True)]
    assert uitkomst.uitvoeringen[2].besloten_op.day == 4  # de wens bleef staan tot het geld er was
    assert [stand.belegd for stand in uitkomst.verloop[4:6]] == [0.0, 0.0]  # dag 5 en 6: alles contant
    assert uitkomst.verloop[6].belegd == pytest.approx(1.0)

    # Zonder die stand telt de wachttijd alleen per instrument, en koopt de wereld Y met geld dat er nog niet is.
    per_instrument = ShariaBewaker(afwikkel_koersen=2)
    uitkomst = speel(Wereld(_twee_instrumenten(), sharia=per_instrument), Script(script), apart_proces=False)
    assert [(u.instrument, u.tijd.day) for u in uitkomst.uitvoeringen] == [("X", 2), ("X", 5), ("Y", 5)]


def test_op_de_opbrengst_wachten_houdt_alleen_kopen_tegen():
    half = Besluit(doel={"X": 0.5, "Y": 0.5})
    script = [half, Besluit(), Besluit(), Besluit(doel={"X": 0.0}), Besluit(doel={"Y": 0.0}), KOOP]
    bewaker = ShariaBewaker(afwikkel_koersen=2, opbrengst_afwachten=True)
    uitkomst = speel(Wereld(_twee_instrumenten(), sharia=bewaker), Script(script), apart_proces=False)
    gedaan = [(u.instrument, u.tijd.day, u.stuks > 0) for u in uitkomst.uitvoeringen]
    # Twee kopen op één dag mag: er is niets verkocht. Y verkopen op dag 6 mag ook, een dag na de verkoop
    # van X: dat bezit is al lang afgewikkeld. De koop van dag 6 wacht op de laatste verkoop, die van dag 6.
    assert gedaan == [("X", 2, True), ("Y", 2, True), ("X", 5, False), ("Y", 6, False), ("X", 8, True)]


def test_zonder_wachttijd_mag_de_volgende_koers():
    koersen = [dagkoers(dag, 100, 100) for dag in range(1, 7)]
    uitkomst = speel(Wereld(koersen), Script([KOOP, VERKOOP]), apart_proces=False)
    assert uitkomst.uitvoeringen[1].tijd == koersen[2].tijd


def test_elke_stap_toont_alleen_wat_dan_bekend_is():
    koersen = [dagkoers(dag, 100 + dag, 101 + dag) for dag in range(1, 11)]
    script = Script()
    speel(Wereld(koersen), script, apart_proces=False)
    assert len(script.gezien) == 10
    for koers, zicht in zip(koersen, script.gezien):
        nu = tekst_naar_tijd(zicht["nu"])
        assert nu == koers.tijd
        (zichtbaar,) = zicht["koersen"]["X"]
        assert tekst_naar_tijd(zichtbaar["tijd"]) == nu and zichtbaar["slot"] == koers.slot


def test_voorgeschiedenis_is_zichtbaar_bij_de_eerste_stap_en_de_toekomst_nooit():
    koersen = [dagkoers(dag, 100, 100 + dag) for dag in range(1, 11)]
    script = Script()
    speel(Wereld(koersen, begin=koersen[4].tijd, eind=koersen[6].tijd), script, apart_proces=False)
    assert len(script.gezien) == 3
    assert [koers["slot"] for koers in script.gezien[0]["koersen"]["X"]] == [101, 102, 103, 104, 105]
    alles = [koers["slot"] for zicht in script.gezien for koers in zicht["koersen"]["X"]]
    assert max(alles) == 107  # dag 8, 9 en 10 zijn nooit getoond


def test_een_koers_die_al_liep_toen_het_besluit_viel_telt_niet_als_opening():
    """Twee markten met een andere klok: de opening van vóór het besluit is geen eerlijke prijs."""
    a = [dagkoers(dag, 100 + dag, 100 + dag, "A") for dag in (1, 2, 3)]
    middag = datetime(2024, 1, 2, 12, tzinfo=UTC)
    b = [Koers("B", middag, 50, open=50, opent=middag - timedelta(hours=1))]
    besluit = Besluit(doel={"A": 1.0})

    uitkomst = speel(Wereld(a + b), Script([Besluit(), besluit]), apart_proces=False)
    assert uitkomst.stappen[1]["nu"] == "2024-01-02T12:00:00Z"
    (koop,) = uitkomst.uitvoeringen
    assert koop.tijd == a[2].tijd and koop.prijs == 103  # de opening van dag 3, niet die van dag 2

    uitkomst = speel(Wereld(a + b, uitvoerprijs="slot"), Script([Besluit(), besluit]), apart_proces=False)
    assert uitkomst.uitvoeringen[0].tijd == a[1].tijd  # het slot van dag 2 kwam ná het besluit


def test_beheerkosten_laten_de_positie_slinken():
    koersen = [dagkoers(dag, 100, 100) for dag in range(1, 12)]
    wereld = Wereld(koersen, kosten=Kostenmodel("proef", beheer_per_jaar=0.365))  # 0,1 procent per dag
    uitkomst = speel(wereld, Script([KOOP]), apart_proces=False)
    assert uitkomst.eindwaarde == pytest.approx(1000 * (1 - 0.001) ** 9)


def test_lessen_gaan_alleen_vooruit_in_de_tijd():
    notities = [
        {"tijd": "2023-06-01T00:00:00Z", "tekst": "les van vorig jaar"},
        {"tijd": "2024-06-01T00:00:00Z", "tekst": "les uit de toekomst"},
    ]
    script = Script([Besluit(notitie="vandaag geleerd")])
    wereld = Wereld(DRIE_DAGEN, notities=notities)
    uitkomst = speel(wereld, script, apart_proces=False)
    assert [notitie["tekst"] for notitie in script.gezien[0]["notities"]] == ["les van vorig jaar"]
    assert "notities" not in script.gezien[1]
    assert uitkomst.notities == [{"tijd": "2024-01-01T16:30:00Z", "tekst": "vandaag geleerd"}]


def test_waarnemingen_verschijnen_op_het_moment_van_publicatie_ook_herzieningen():
    eerste = Waarneming("cijfer", "2023-12", 1.0, DRIE_DAGEN[0].tijd)
    herzien = Waarneming("cijfer", "2023-12", 2.0, DRIE_DAGEN[2].tijd)
    script = Script()
    speel(Wereld(DRIE_DAGEN, [herzien, eerste]), script, apart_proces=False)
    assert [[w["waarde"] for w in zicht["waarnemingen"]] for zicht in script.gezien] == [[1.0], [], [2.0]]


def test_de_klok_wacht_op_het_besluit():
    wereld = Wereld(DRIE_DAGEN)
    wereld.volgende()
    with pytest.raises(RuntimeError):
        wereld.volgende()
    wereld.verwerk(Besluit())
    with pytest.raises(RuntimeError):
        wereld.verwerk(Besluit())


def test_het_volgende_moment_is_alleen_de_klok():
    wereld = Wereld(DRIE_DAGEN)
    assert wereld.nu is None and wereld.volgend_moment == DRIE_DAGEN[0].tijd
    assert wereld.volgend_moment == DRIE_DAGEN[0].tijd  # kijken zet de klok niet verder
    for plek, koers in enumerate(DRIE_DAGEN):
        zicht = wereld.volgende()
        assert tekst_naar_tijd(zicht["nu"]) == koers.tijd == wereld.nu
        verwacht = DRIE_DAGEN[plek + 1].tijd if plek + 1 < len(DRIE_DAGEN) else None
        assert wereld.volgend_moment == verwacht  # ook terwijl de klok op het besluit wacht
        wereld.verwerk(Besluit())
        assert wereld.volgend_moment == verwacht
    assert wereld.volgende() is None and wereld.volgend_moment is None


def test_het_volgende_moment_telt_de_voorgeschiedenis_niet_mee():
    wereld = Wereld(DRIE_DAGEN, begin=DRIE_DAGEN[1].tijd)
    assert wereld.volgend_moment == DRIE_DAGEN[1].tijd


def test_ongeldige_werelden_worden_geweigerd():
    with pytest.raises(ValueError):
        Wereld([])
    with pytest.raises(ValueError):
        Wereld([dagkoers(1, 100, 100), dagkoers(1, 100, 101)])  # twee koersen op hetzelfde moment
    with pytest.raises(ValueError):
        Wereld([Koers("X", DRIE_DAGEN[0].tijd, 100.0)])  # geen opening, dus niet uit te voeren tegen de opening
    with pytest.raises(ValueError):
        Koers("X", datetime(2024, 1, 1), 100.0)  # geen tijdzone
    with pytest.raises(ValueError):
        Koers("X", DRIE_DAGEN[0].tijd, -1.0)
    Wereld([Koers("X", DRIE_DAGEN[0].tijd, 100.0)], uitvoerprijs="slot")


def test_een_besluit_van_buiten_wordt_streng_gelezen():
    assert Besluit.uit_dict({"doel": {"X": 1}}).doel == {"X": 1.0}
    for fout in ({"doel": {"X": "veel"}}, {"doel": [1]}, {"zekerheid": 2}, {"reden": 5}, {"hefboom": 3}, "koop"):
        with pytest.raises(ValueError):
            Besluit.uit_dict(fout)
    for fout in (float("nan"), float("inf"), True):
        with pytest.raises(ValueError):
            Besluit.uit_dict({"doel": {"X": fout}})
