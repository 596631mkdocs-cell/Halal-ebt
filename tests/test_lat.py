"""De lat van het duel, nagerekend op runs die met de hand gemaakt zijn.

Hier speelt niemand: de uitkomsten zijn rijtjes getallen waarvan het antwoord vooraf
vaststaat. Zo is te zien dat elk van de zes punten doet wat de voorregistratie zegt, en
dat de uitslag alleen verschillen noemt.
"""

import inspect
from dataclasses import replace
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from halal_ebt import maatstaven
from halal_ebt.gevoel import lat
from halal_ebt.gevoel.markten import POT
from halal_ebt.gevoel.samenvoegen import MAX_VERSCHIL
from halal_ebt.kern import UTC, tijd_naar_tekst
from halal_ebt.tijdmachine import Uitkomst
from halal_ebt.wereld import Stand, Uitvoering

MARKTEN = ("goud", "zilver", "bitcoin", "ether")
BEGIN = date(2026, 8, 3)
VOORREGISTRATIE = Path(__file__).resolve().parents[1] / "logboek" / "voorregistraties" / "A1-handelaar-op-gevoel.md"


def test_de_getallen_van_de_lat_zijn_die_uit_de_voorregistratie():
    tekst = " ".join(VOORREGISTRATIE.read_text(encoding="utf-8").split())
    grens = f"{lat.GRENS:.2f}".replace(".", ",")
    eens = f"{round(lat.MIN_EENS * 100)} procent"
    for zin in (
        f"verdeeld in vier gelijke potjes van {POT:.0f} euro, één per markt",
        f"het middelste resultaat van {lat.WILLEKEURIGE_HANDELAREN} handelaren",
        f"(`maatstaven.willekeurtoets`, zaad {lat.WILLEKEUR_ZAAD})",
        "Per kalenderdag (UTC) nemen we het resultaat van A1 min dat van spoor B, in euro over de vier potjes",
        f"Het gemiddelde daarvan moet meer dan {grens} standaardfouten boven nul liggen",
        f"bij minstens {eens} van de besluiten is er een groep van drie binnen {MAX_VERSCHIL * 100:.0f} punten",
        f"Geen oordeel vóór {lat.MIN_BESLUITEN} besluiten per markt",
        f"zijn dagelijkse verschil met vasthouden meer dan {grens} standaardfouten onder nul ligt",
    ):
        assert zin in tekst, zin
    knoppen = inspect.signature(maatstaven.willekeurtoets).parameters
    assert knoppen["aantal"].default == lat.WILLEKEURIGE_HANDELAREN and knoppen["zaad"].default == lat.WILLEKEUR_ZAAD
    assert len(MARKTEN) * POT == 1000


def dagen(aantal: int, begin: date = BEGIN) -> list[date]:
    return [begin + timedelta(days=nummer) for nummer in range(aantal)]


def uitkomst(op, waarden, *, start=250.0, zekerheden=None, kosten=(), middernacht=False) -> Uitkomst:
    """Een run met op elke dag één stap en de gegeven waarde van het potje aan het eind van die dag.

    Met ``middernacht`` sluit de dag zoals een dagkaars van een munt: om 00:00 UTC van de dag erna.
    """
    tijden = [
        datetime(dag.year, dag.month, dag.day, tzinfo=UTC) + (timedelta(days=1) if middernacht else timedelta(hours=17))
        for dag in op
    ]
    zekerheden = zekerheden if zekerheden is not None else [None] * len(tijden)
    stappen = [
        {"nu": tijd_naar_tekst(tijd), "besluit": {"doel": None, "zekerheid": zekerheid}}
        for tijd, zekerheid in zip(tijden, zekerheden)
    ]
    orders = [Uitvoering("x", tijden[0], tijden[0], 1.0, 1.0, 1.0, bedrag) for bedrag in kosten]
    return Uitkomst(stappen, orders, [Stand(tijd, waarde, 1.0) for tijd, waarde in zip(tijden, waarden)], start)


def lijn(aantal: int, per_dag: float, *, om_en_om: float = 0.0) -> list[float]:
    """De waarde van een potje dat elke dag ``per_dag`` wint; op oneven dagen staat het ``om_en_om`` hoger."""
    return [250.0 + per_dag * dag + (om_en_om if dag % 2 else 0.0) for dag in range(1, aantal + 1)]


def potje(markt: str, op, *, speler=0.7, vasthouden=0.5, spoor_b=0.2, dubbel=0.6, vast_dubbel=0.49, **anders) -> lat.Potje:
    """Eén markt waarin elke speler elke dag een vast bedrag wint. De speler wisselt om en om een dubbeltje."""
    aantal = len(op)
    velden = {
        "markt": markt,
        "speler": uitkomst(op, lijn(aantal, speler, om_en_om=0.1), kosten=[0.5, 0.25]),
        "vasthouden": uitkomst(op, lijn(aantal, vasthouden)),
        "spoor_b": uitkomst(op, lijn(aantal, spoor_b)),
        "speler_dubbel": uitkomst(op, lijn(aantal, dubbel)),
        "vasthouden_dubbel": uitkomst(op, lijn(aantal, vast_dubbel)),
        "willekeurig": 10.0,
        "sloten": tuple(100.0 + dag for dag in range(aantal)),
        "eens": aantal * 5 // 6,
    }
    return lat.Potje(**{**velden, **anders})


def stuk(aantal: int = 120, *, naam: str = "naspelen", begin: date = BEGIN, cent_per_dag: float = 0.01, **anders) -> lat.Stuk:
    """Vier markten op dezelfde dagen. De modelkosten zijn elke dag één bedrag, geboekt op die dag."""
    op = dagen(aantal, begin)
    return lat.Stuk(naam, tuple(potje(markt, op, **anders) for markt in MARKTEN), tuple((dag, cent_per_dag) for dag in op))


def getallen(inhoud) -> list[float]:
    """Alle getallen in een uitslag, hoe diep ze ook staan."""
    if isinstance(inhoud, dict):
        return [getal for waarde in inhoud.values() for getal in getallen(waarde)]
    if isinstance(inhoud, (list, tuple)):
        return [getal for waarde in inhoud for getal in getallen(waarde)]
    return [float(inhoud)] if isinstance(inhoud, (int, float)) and not isinstance(inhoud, bool) else []


def sleutels(inhoud) -> set[str]:
    if isinstance(inhoud, dict):
        return set(inhoud).union(*(sleutels(waarde) for waarde in inhoud.values()))
    if isinstance(inhoud, list):
        return set().union(*(sleutels(deel) for deel in inhoud))
    return set()


# ------------------------------------------------------------------- de dagreeksen


def test_een_stand_hoort_bij_de_dag_waarop_zijn_koers_liep():
    assert lat.dag_van(datetime(2026, 8, 3, 16, 30, tzinfo=UTC)) == date(2026, 8, 3)
    assert lat.dag_van(datetime(2026, 8, 4, 0, 0, tzinfo=UTC)) == date(2026, 8, 3)  # een dagkaars die om middernacht sluit
    assert lat.dag_van(datetime(2026, 8, 4, 0, 0, 1, tzinfo=UTC)) == date(2026, 8, 4)


def test_een_dag_zonder_koers_is_een_dag_zonder_verandering():
    # Een metaal slaat het weekend over: vrijdag 7, maandag 10 en dinsdag 11 augustus.
    op = [date(2026, 8, 7), date(2026, 8, 10), date(2026, 8, 11)]
    metaal = uitkomst(op, [251.0, 249.0, 254.0])
    kalender = dagen(5, date(2026, 8, 7))
    assert lat.dagresultaten(metaal.verloop, kalender, 250.0) == [1.0, 0.0, 0.0, -2.0, 5.0]
    assert sum(lat.dagresultaten(metaal.verloop, kalender, 250.0)) == pytest.approx(lat.resultaat(metaal))
    # Een munt loopt elke dag, en haar kaars van zaterdag sluit op zondag om middernacht.
    munt = uitkomst(kalender, [250.5, 251.0, 250.0, 252.0, 253.0], middernacht=True)
    assert lat.dagresultaten(munt.verloop, kalender, 250.0) == pytest.approx([0.5, 0.5, -1.0, 2.0, 1.0])
    with pytest.raises(lat.LatFout, match="loopt door na de laatste dag"):
        lat.dagresultaten(munt.verloop, kalender[:3], 250.0)


def test_de_kalender_loopt_van_de_eerste_tot_de_laatste_handelsdag_van_alle_markten_samen():
    werkdagen = [dag for dag in dagen(10, date(2026, 8, 7)) if dag.weekday() < 5]  # vrijdag 7 tot en met vrijdag 14
    alle = dagen(11, date(2026, 8, 6))  # donderdag 6 tot en met zondag 16
    metaal = potje("goud", werkdagen)
    munt = replace(
        potje("bitcoin", alle),
        **{
            naam: uitkomst(alle, lijn(11, per_dag), middernacht=True)
            for naam, per_dag in (("speler", 0.7), ("vasthouden", 0.5), ("spoor_b", 0.2), ("speler_dubbel", 0.6), ("vasthouden_dubbel", 0.49))
        },
    )
    deel = lat.Stuk("naspelen", (metaal, munt), ((date(2026, 8, 8), 0.02), (date(2026, 8, 8), 0.03), (date(2026, 8, 16), 0.01)))
    assert lat.kalender(deel) == alle
    reeksen = lat.reeksen(deel)
    assert reeksen.dagen == alle and reeksen.modelkosten == pytest.approx(0.06)
    # Donderdag en het weekend bewegen alleen de munt; de kosten gaan af op de dag waarop ze geboekt zijn.
    assert reeksen.vasthouden == pytest.approx([0.5, 1.0, 0.5, 0.5, 1.0, 1.0, 1.0, 1.0, 1.0, 0.5, 0.5])
    assert reeksen.speler[2] == pytest.approx(0.7 - 0.05) and reeksen.speler[10] == pytest.approx(0.7 - 0.01)
    assert sum(reeksen.speler) == pytest.approx(lat.resultaat(metaal.speler) + lat.resultaat(munt.speler) - 0.06)


# ----------------------------------------------------------------- de zes punten


def test_wie_alle_zes_punten_haalt_wint():
    uitslag = lat.lat([stuk()])
    punten = uitslag["punten"]
    assert list(punten) == [
        "1_vasthouden_verslaan",
        "2_spoor_b_en_de_willekeurige_instapper_verslaan",
        "3_voorsprong_op_spoor_b_groter_dan_toeval",
        "4_voorsprong_op_vasthouden_bij_dubbele_handelskosten",
        "5_de_vijf_herhalingen_zijn_het_eens",
        "6_honderd_besluiten_per_markt",
    ]
    # Per markt wint de speler 84 euro, vasthouden 60 en spoor B 24. De modelkosten zijn 120 dagen één cent.
    assert punten["1_vasthouden_verslaan"] == {"speler_min_vasthouden_euro": pytest.approx(4 * 84 - 1.2 - 4 * 60), "gehaald": True}
    twee = punten["2_spoor_b_en_de_willekeurige_instapper_verslaan"]
    assert twee["speler_min_spoor_b_euro"] == pytest.approx(4 * 84 - 1.2 - 4 * 24)
    assert twee["speler_min_willekeurige_instapper_euro"] == pytest.approx(4 * 84 - 1.2 - 4 * 10)
    assert twee["niets_te_timen"] == {} and twee["gehaald"]
    drie = punten["3_voorsprong_op_spoor_b_groter_dan_toeval"]
    assert drie["dagen"] == 120 and drie["gemiddeld_euro_per_dag"] == pytest.approx((4 * 60 - 1.2) / 120)
    assert drie["grens"] == 2.36 and drie["standaardfouten"] > 50 and drie["gehaald"]
    vier = punten["4_voorsprong_op_vasthouden_bij_dubbele_handelskosten"]
    assert vier == {"speler_min_vasthouden_euro": pytest.approx(4 * 72 - 1.2 - 4 * 58.8), "gehaald": True}
    assert punten["5_de_vijf_herhalingen_zijn_het_eens"] == {"deel_van_de_besluiten": pytest.approx(100 / 120), "grens": 0.80, "gehaald": True}
    assert punten["6_honderd_besluiten_per_markt"] == {
        "besluiten_per_markt": {markt: 120 for markt in MARKTEN},
        "nodig": 100,
        "gehaald": True,
    }
    assert uitslag["oordeel"] == lat.GEHAALD and not uitslag["weerlegd_op_dit_meetmoment"]
    assert uitslag["stukken"] == ["naspelen"] and uitslag["dagen"] == 120
    assert (uitslag["eerste_dag"], uitslag["laatste_dag"]) == ("2026-08-03", "2026-11-30")

    erbij = uitslag["erbij"]
    assert erbij["spoor_b_min_vasthouden_euro"] == pytest.approx(4 * 24 - 4 * 60)
    assert erbij["willekeurige_instapper_min_vasthouden_euro"] == pytest.approx(4 * 10 - 4 * 60)
    assert erbij["orders"] == 8 and erbij["handelskosten_euro"] == pytest.approx(3.0)
    assert erbij["modelkosten_euro"] == pytest.approx(1.2)
    assert erbij["kosten_als_deel_van_het_kapitaal"] == pytest.approx(4.2 / 1000)
    assert erbij["grootste_terugval_min_die_van_vasthouden"] == 0.0  # niemand zakte ooit terug
    assert erbij["verschil_met_vasthouden_per_dag"]["standaardfouten"] > 2.36


@pytest.mark.parametrize(
    "anders, punt",
    [
        ({"speler": 0.45, "dubbel": 0.6}, "1_vasthouden_verslaan"),
        ({"spoor_b": 0.75}, "2_spoor_b_en_de_willekeurige_instapper_verslaan"),
        ({"willekeurig": 90.0}, "2_spoor_b_en_de_willekeurige_instapper_verslaan"),
        ({"dubbel": 0.48}, "4_voorsprong_op_vasthouden_bij_dubbele_handelskosten"),
        ({"eens": 95}, "5_de_vijf_herhalingen_zijn_het_eens"),
    ],
)
def test_een_gemist_punt_is_de_lat_niet_gehaald(anders, punt):
    uitslag = lat.lat([stuk(**anders)])
    assert not uitslag["punten"][punt]["gehaald"] and uitslag["oordeel"] == lat.NIET_GEHAALD
    # De andere punten blijven staan, op punt 3 na als spoor B de speler voorbij is.
    gemist = {naam for naam, cijfers in uitslag["punten"].items() if not cijfers["gehaald"]}
    assert gemist <= {punt, "3_voorsprong_op_spoor_b_groter_dan_toeval"}


def test_een_voorsprong_op_spoor_b_die_toeval_kan_zijn_haalt_punt_drie_niet():
    # De speler wint gemiddeld vijf cent per dag meer dan spoor B, maar de ene dag tien euro meer en de andere tien minder.
    grillig = stuk(speler=0.25, spoor_b=0.2, vasthouden=0.1, dubbel=0.2, vast_dubbel=0.1, willekeurig=1.0, cent_per_dag=0.0)
    grillig = replace(
        grillig,
        potjes=tuple(replace(deel, speler=uitkomst(dagen(120), lijn(120, 0.25, om_en_om=10.0))) for deel in grillig.potjes),
    )
    uitslag = lat.lat([grillig])
    drie = uitslag["punten"]["3_voorsprong_op_spoor_b_groter_dan_toeval"]
    assert drie["gemiddeld_euro_per_dag"] == pytest.approx(0.2) and 0 < drie["standaardfouten"] < 1 and not drie["gehaald"]
    assert uitslag["punten"]["2_spoor_b_en_de_willekeurige_instapper_verslaan"]["gehaald"]
    assert uitslag["oordeel"] == lat.NIET_GEHAALD


def test_precies_de_grens_is_niet_genoeg_en_precies_tachtig_procent_wel():
    assert lat.lat([stuk(eens=96)])["punten"]["5_de_vijf_herhalingen_zijn_het_eens"]["gehaald"]  # 96 van 120
    assert not lat.lat([stuk(eens=95)])["punten"]["5_de_vijf_herhalingen_zijn_het_eens"]["gehaald"]
    gelijk = lat.lat([stuk(speler=0.5, cent_per_dag=0.0)])  # precies evenveel als vasthouden: niet verslagen
    assert gelijk["punten"]["1_vasthouden_verslaan"] == {"speler_min_vasthouden_euro": pytest.approx(0.0, abs=1e-9), "gehaald": False}


def test_geen_oordeel_voor_honderd_besluiten_per_markt():
    kort = lat.lat([stuk(99)])
    assert kort["oordeel"] == lat.GEEN_OORDEEL and not kort["punten"]["6_honderd_besluiten_per_markt"]["gehaald"]
    assert all(cijfers["gehaald"] for naam, cijfers in kort["punten"].items() if not naam.startswith("6_"))
    # Eén markt met te weinig handelsdagen is genoeg om het oordeel uit te stellen.
    vol = stuk(120)
    mager = replace(vol, potjes=(potje("goud", dagen(99)),) + vol.potjes[1:])
    uitslag = lat.lat([mager])
    assert uitslag["punten"]["6_honderd_besluiten_per_markt"]["besluiten_per_markt"] == {"goud": 99, "zilver": 120, "bitcoin": 120, "ether": 120}
    assert uitslag["oordeel"] == lat.GEEN_OORDEEL
    assert lat.lat([stuk(100)])["oordeel"] == lat.GEHAALD


def test_een_handelsdag_zonder_stap_telt_als_besluit_waarbij_de_herhalingen_het_niet_eens_waren():
    # Live: een beursdag waarop de run niet draaide en er dus ook geen koers is. De dag is wel een handelsdag.
    vol = stuk(96, eens=96)
    gemist = replace(vol, potjes=(replace(vol.potjes[0], gemist=4),) + vol.potjes[1:])
    uitslag = lat.lat([gemist])
    besluiten = uitslag["punten"]["6_honderd_besluiten_per_markt"]
    assert besluiten["besluiten_per_markt"] == {"goud": 100, "zilver": 96, "bitcoin": 96, "ether": 96}
    eens = uitslag["punten"]["5_de_vijf_herhalingen_zijn_het_eens"]
    assert eens["deel_van_de_besluiten"] == pytest.approx(4 * 96 / (4 * 96 + 4)) and eens["gehaald"]
    # Genoeg gemiste dagen en punt 5 is niet gehaald, ook al was elke gestelde vraag eensgezind.
    veel = replace(vol, potjes=tuple(replace(potje_, gemist=25) for potje_ in vol.potjes))
    uitslag = lat.lat([veel])
    assert uitslag["punten"]["5_de_vijf_herhalingen_zijn_het_eens"]["deel_van_de_besluiten"] == pytest.approx(96 / 121)
    assert not uitslag["punten"]["5_de_vijf_herhalingen_zijn_het_eens"]["gehaald"]
    assert uitslag["punten"]["6_honderd_besluiten_per_markt"]["gehaald"]  # 121 handelsdagen per markt
    # Aan de waarde van de potjes verandert een gemiste dag niets: de positie bleef staan.
    assert uitslag["punten"]["1_vasthouden_verslaan"] == lat.lat([vol])["punten"]["1_vasthouden_verslaan"]


def test_naspelen_en_live_tellen_samen_en_beginnen_elk_met_volle_potjes():
    naspelen, live = stuk(60), stuk(60, naam="live", begin=date(2026, 12, 14))
    uitslag = lat.lat([naspelen, live])
    assert uitslag["stukken"] == ["naspelen", "live"] and uitslag["dagen"] == 120
    assert (uitslag["eerste_dag"], uitslag["laatste_dag"]) == ("2026-08-03", "2027-02-11")
    # Per stuk en per markt: de speler 42, vasthouden 30. Twee stukken van 60 dagen geven samen genoeg besluiten.
    assert uitslag["punten"]["1_vasthouden_verslaan"]["speler_min_vasthouden_euro"] == pytest.approx(2 * (4 * 42 - 0.6 - 4 * 30))
    assert uitslag["punten"]["6_honderd_besluiten_per_markt"]["besluiten_per_markt"] == {markt: 120 for markt in MARKTEN}
    assert uitslag["oordeel"] == lat.GEHAALD
    assert lat.lat([naspelen])["oordeel"] == lat.GEEN_OORDEEL
    assert uitslag["erbij"]["orders"] == 16 and uitslag["erbij"]["kosten_als_deel_van_het_kapitaal"] == pytest.approx((6.0 + 1.2) / 1000)
    # De sprong tussen de stukken telt niet mee: de eerste dag van live rekent vanaf een vol potje.
    reeks = lat.reeksen(live)
    assert reeks.vasthouden[0] == pytest.approx(4 * 0.5) and reeks.speler[0] == pytest.approx(4 * 0.8 - 0.01)


def test_een_kalenderdag_die_in_twee_stukken_valt_telt_een_keer():
    # De ene markt kan al live zijn terwijl de andere nog wordt nagespeeld: dan vallen dagen in allebei de stukken.
    naspelen, live = stuk(60), stuk(60, naam="live", begin=date(2026, 9, 21))
    uitslag = lat.lat([naspelen, live])
    # Het naspelen loopt tot en met 1 oktober, live begint op 21 september: elf dagen dubbel, dus 109 kalenderdagen.
    assert (uitslag["eerste_dag"], uitslag["laatste_dag"], uitslag["dagen"]) == ("2026-08-03", "2026-11-19", 109)
    voorsprong = 2 * (4 * 42 - 0.6 - 4 * 30)
    assert uitslag["punten"]["1_vasthouden_verslaan"]["speler_min_vasthouden_euro"] == pytest.approx(voorsprong)
    drie = uitslag["punten"]["3_voorsprong_op_spoor_b_groter_dan_toeval"]
    op_spoor_b = 2 * (4 * 42 - 0.6 - 4 * 12)
    assert drie["dagen"] == 109 and drie["gemiddeld_euro_per_dag"] == pytest.approx(op_spoor_b / 109)
    assert uitslag["erbij"]["verschil_met_vasthouden_per_dag"]["dagen"] == 109
    assert uitslag["punten"]["6_honderd_besluiten_per_markt"]["besluiten_per_markt"] == {markt: 120 for markt in MARKTEN}
    # Op een dubbele dag staat één bedrag: dat van het naspelen plus dat van live.
    per_dag = lat._per_kalenderdag([lat.reeksen(naspelen), lat.reeksen(live)], "vasthouden")
    assert per_dag[date(2026, 9, 20)] == pytest.approx(4 * 0.5) and per_dag[date(2026, 9, 21)] == pytest.approx(8 * 0.5)
    assert per_dag[date(2026, 10, 1)] == pytest.approx(8 * 0.5) and per_dag[date(2026, 10, 2)] == pytest.approx(4 * 0.5)
    # De volgorde waarin de stukken worden aangeboden, verandert de cijfers niet.
    assert lat.lat([live, naspelen])["punten"] == uitslag["punten"]


def test_valt_er_op_een_markt_niets_te_timen_dan_geldt_daar_het_eigen_handelsresultaat():
    gewoon = stuk()
    zonder = replace(gewoon, potjes=(replace(gewoon.potjes[0], willekeurig=None),) + gewoon.potjes[1:])
    twee = lat.lat([zonder])["punten"]["2_spoor_b_en_de_willekeurige_instapper_verslaan"]
    assert twee["niets_te_timen"] == {"naspelen": ["goud"]}
    # Op goud staat de speler tegenover zichzelf (84 euro), op de drie andere tegenover de willekeurige instapper (10).
    assert twee["speler_min_willekeurige_instapper_euro"] == pytest.approx(4 * 84 - 1.2 - (84 + 3 * 10))
    # Wie nergens te timen viel, staat tegenover zijn eigen handelsresultaat en verliest dus precies zijn modelkosten.
    nergens = replace(gewoon, potjes=tuple(replace(deel, willekeurig=None) for deel in gewoon.potjes))
    twee = lat.lat([nergens])["punten"]["2_spoor_b_en_de_willekeurige_instapper_verslaan"]
    assert twee["speler_min_willekeurige_instapper_euro"] == pytest.approx(-1.2) and not twee["gehaald"]
    assert twee["niets_te_timen"] == {"naspelen": list(MARKTEN)}


def test_wie_ver_achter_vasthouden_blijft_is_eerder_weerlegd_maar_niet_voor_honderd_besluiten():
    achter = lat.lat([stuk(speler=0.2, dubbel=0.1)])
    assert achter["erbij"]["verschil_met_vasthouden_per_dag"]["standaardfouten"] < -2.36
    assert achter["weerlegd_op_dit_meetmoment"] and achter["oordeel"] == lat.NIET_GEHAALD
    te_vroeg = lat.lat([stuk(99, speler=0.2, dubbel=0.1)])
    assert te_vroeg["erbij"]["verschil_met_vasthouden_per_dag"]["standaardfouten"] < -2.36
    assert not te_vroeg["weerlegd_op_dit_meetmoment"] and te_vroeg["oordeel"] == lat.GEEN_OORDEEL
    # Achterblijven dat toeval kan zijn, is geen weerlegging.
    nipt = stuk(speler=0.45, dubbel=0.4, cent_per_dag=0.0)
    nipt = replace(nipt, potjes=tuple(replace(deel, speler=uitkomst(dagen(120), lijn(120, 0.45, om_en_om=10.0))) for deel in nipt.potjes))
    uitslag = lat.lat([nipt])
    assert -1 < uitslag["erbij"]["verschil_met_vasthouden_per_dag"]["standaardfouten"] < 0 and not uitslag["weerlegd_op_dit_meetmoment"]


def test_de_grootste_terugval_staat_er_als_verschil_met_vasthouden():
    op = dagen(4)
    vlak = {"sloten": (1.0, 1.0, 1.0, 1.0), "eens": 0, "willekeurig": 0.0}

    def markt(naam, speler, vast):
        return lat.Potje(
            markt=naam,
            speler=uitkomst(op, speler),
            vasthouden=uitkomst(op, vast),
            spoor_b=uitkomst(op, [250.0] * 4),
            speler_dubbel=uitkomst(op, speler),
            vasthouden_dubbel=uitkomst(op, vast),
            **vlak,
        )

    # Samen: de speler 500, 550, 495, 520 (tien procent terug vanaf de top); vasthouden 500, 600, 450, 480 (een kwart).
    deel = lat.Stuk("naspelen", (markt("goud", [250.0, 300.0, 270.0, 280.0], [250.0, 320.0, 240.0, 250.0]), markt("zilver", [250.0, 250.0, 225.0, 240.0], [250.0, 280.0, 210.0, 230.0])), ())
    assert lat.lat([deel])["erbij"]["grootste_terugval_min_die_van_vasthouden"] == pytest.approx(0.10 - 0.25)


# -------------------------------------------------------------------- de zekerheid


def test_de_zekerheid_wordt_nagerekend_tegen_het_volgende_slot():
    op = dagen(7)
    sloten = (10.0, 11.0, 10.5, 10.5, 12.0, 11.0, 13.0)  # hoger, lager, gelijk, hoger, lager, hoger
    zekerheden = [0.9, 0.3, None, 0.7, 0.5, 1.0, 0.8]  # het laatste besluit heeft geen volgend slot
    speler = uitkomst(op, [250.0] * 7, zekerheden=zekerheden)
    deel = lat.Stuk("naspelen", (replace(potje("goud", op), speler=speler, sloten=sloten),), ())
    zeker = lat.zekerheid([deel])
    # 0,9 en hoger; 0,3 en lager; 0,7 en hoger; 0,5 en lager; 1,0 en hoger.
    fouten = [0.1**2, 0.3**2, 0.3**2, 0.5**2, 0.0]
    assert zeker["besluiten"] == 5
    assert zeker["kwadratische_fout_min_die_van_altijd_50"] == pytest.approx(sum(fouten) / 5 - 0.25)
    vakken = {(vak["van_procent"], vak["tot_procent"]): vak for vak in zeker["per_opgegeven_kans"]}
    assert list(vakken) == [(0, 20), (20, 40), (40, 60), (60, 80), (80, 100)]
    assert vakken[(0, 20)] == {"van_procent": 0, "tot_procent": 20, "besluiten": 0, "gemiddeld_opgegeven": None, "deel_hoger": None}
    assert vakken[(20, 40)]["besluiten"] == 1 and vakken[(20, 40)]["deel_hoger"] == 0.0
    assert vakken[(40, 60)]["besluiten"] == 1 and vakken[(60, 80)]["deel_hoger"] == 1.0
    # Honderd procent hoort in het bovenste vak.
    assert vakken[(80, 100)]["besluiten"] == 2 and vakken[(80, 100)]["gemiddeld_opgegeven"] == pytest.approx(0.95)
    assert sum(vak["besluiten"] for vak in vakken.values()) == zeker["besluiten"]

    # Wie altijd 50 procent zegt, scoort precies nul. Zonder besluiten valt er niets te zeggen.
    altijd_50 = replace(deel, potjes=(replace(deel.potjes[0], speler=uitkomst(op, [250.0] * 7, zekerheden=[0.5] * 7)),))
    assert lat.zekerheid([altijd_50])["kwadratische_fout_min_die_van_altijd_50"] == pytest.approx(0.0)
    geen = lat.zekerheid([replace(deel, potjes=(potje("goud", op),))])
    assert geen["besluiten"] == 0 and geen["kwadratische_fout_min_die_van_altijd_50"] is None
    assert "het volgende slot hoger" in lat.ZEKERHEID


# ------------------------------------------------------------ wat niet klopt, weigert


def test_stukken_die_niet_kloppen_worden_geweigerd():
    goed = stuk(10)
    eerste = goed.potjes[0]

    def met(**velden) -> lat.Stuk:
        return replace(goed, potjes=(replace(eerste, **velden),) + goed.potjes[1:])

    for kapot, woord in (
        ([], "zonder stukken"),
        ([replace(goed, potjes=())], "geen potjes"),
        ([goed, replace(goed, naam="live", potjes=goed.potjes[::-1])], "niet dezelfde markten"),
        ([met(spoor_b=uitkomst(dagen(10, date(2026, 8, 4)), lijn(10, 0.2)))], "spoor_b speelde niet op dezelfde dagen"),
        ([met(vasthouden=uitkomst(dagen(9), lijn(9, 0.5)))], "vasthouden speelde niet op dezelfde dagen"),
        ([met(vasthouden_dubbel=uitkomst(dagen(10), lijn(10, 0.5), start=300.0))], "begon met een ander potje"),
        ([met(sloten=eerste.sloten[:-1])], "niet elke handelsdag heeft één stap en één slot"),
        ([met(eens=11)], "past niet bij de handelsdagen"),
        ([met(gemist=-1)], "het aantal gemiste handelsdagen kan niet negatief zijn"),
        ([met(speler=uitkomst([], []))], "geen enkele stap"),
        ([replace(goed, modelkosten=((date(2026, 8, 2), 0.01),))], "een dag buiten het stuk"),
        ([replace(goed, modelkosten=((date(2026, 8, 3), -0.01),))], "negatieve modelkosten"),
    ):
        with pytest.raises(lat.LatFout, match=woord):
            lat.lat(kapot)


# ------------------------------------------------------- twee deelnemers naast elkaar


def test_twee_deelnemers_worden_vergeleken_over_de_dagen_die_ze_allebei_spelen():
    a1 = lat.Stuk("naspelen", (potje("goud", dagen(10)),), tuple((dag, 0.01) for dag in dagen(10)))
    a2 = lat.Stuk("naspelen", (potje("goud", dagen(10, date(2026, 8, 9)), speler=0.4),), ())
    samen = lat.onderling([a1], [a2])
    # Ze spelen allebei op 9 tot en met 12 augustus. Voor A1 zijn dat zijn dag 7 tot en met 10, voor A2 zijn dag 1 tot en met 4.
    assert (samen["eerste_dag"], samen["laatste_dag"], samen["dagen"]) == ("2026-08-09", "2026-08-12", 4)
    van_a1 = (0.7 + 0.1) + (0.7 - 0.1) + (0.7 + 0.1) + (0.7 - 0.1) - 4 * 0.01
    van_a2 = (0.4 + 0.1) + (0.4 - 0.1) + (0.4 + 0.1) + (0.4 - 0.1)
    assert samen["verschil_euro"] == pytest.approx(van_a1 - van_a2)
    assert samen["gemiddeld_euro_per_dag"] == pytest.approx((van_a1 - van_a2) / 4)
    with pytest.raises(lat.LatFout, match="geen enkele dag allebei"):
        lat.onderling([a1], [lat.Stuk("naspelen", (potje("goud", dagen(5, date(2026, 9, 1))),), ())])
    # Valt een dag in twee stukken van dezelfde deelnemer, dan tellen de twee bedragen op die dag op.
    later = lat.Stuk("live", (potje("goud", dagen(4, date(2026, 8, 11))),), ())
    dubbel = lat.onderling([a1, later], [a2])
    assert (dubbel["eerste_dag"], dubbel["laatste_dag"], dubbel["dagen"]) == ("2026-08-09", "2026-08-14", 6)
    van_later = (0.7 + 0.1) + (0.7 - 0.1) + (0.7 + 0.1) + (0.7 - 0.1)
    van_a2 += (0.4 + 0.1) + (0.4 - 0.1)
    assert dubbel["verschil_euro"] == pytest.approx(van_a1 + van_later - van_a2)


# ------------------------------------------------------------ alleen verschillen


def test_de_uitslag_noemt_alleen_verschillen_en_geen_enkel_eindbedrag():
    # Per markt wint de speler 87,60 euro, vasthouden 61,20 en spoor B 27,60; bij dubbele kosten 73,20 en 56,40.
    deel = stuk(speler=0.73, vasthouden=0.51, spoor_b=0.23, dubbel=0.61, vast_dubbel=0.47)
    uitslag = lat.lat([deel])
    assert uitslag["punten"]["1_vasthouden_verslaan"]["speler_min_vasthouden_euro"] == pytest.approx(4 * 87.6 - 1.2 - 4 * 61.2)
    # Wat vasthouden, spoor B en de speler zelf overhielden, staat nergens: per potje niet en samen niet.
    per_potje = [87.6, 61.2, 27.6, 73.2, 56.4]
    verboden = per_potje + [4 * bedrag for bedrag in per_potje] + [250.0 + bedrag for bedrag in per_potje]
    verboden += [4 * 87.6 - 1.2, 4 * 73.2 - 1.2, 1000.0 + 4 * 87.6, 1000.0 + 4 * 61.2, 1000.0]
    aanwezig = getallen(uitslag)
    for bedrag in verboden:
        assert not any(abs(getal - bedrag) < 1e-6 for getal in aanwezig), bedrag
    assert not sleutels(uitslag) & {"waarde", "eindwaarde", "rendement", "verloop", "kas", "stuks", "belegd", "prijs", "sloten"}
    assert all("min" in naam or "verschil" in naam for naam in sleutels(uitslag) if naam.endswith("_euro") and "kosten" not in naam)
