"""De zes eisen als één toets: wat in de voorregistraties staat, is wat de code doet."""

import json
import shutil
from dataclasses import replace
from datetime import date, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from statistics import NormalDist

import pytest

from halal_ebt import eisen
from halal_ebt.eisen import (
    C1,
    H1,
    ONDERWERP_UITWERKING,
    UITWERKING,
    Speelveld,
    ToetsGeweigerd,
    Toetsplan,
    kluistoets,
    leg_oordeel_vast,
    ontwikkeltoets,
    uitslag_kluis,
    uitslag_ontwikkeling,
)
from halal_ebt.kern import UTC, Koers, Waarneming
from halal_ebt.kluis import KLUIS_BEGINT, open_de_kluis
from halal_ebt.kosten import CRYPTO_LIMIETORDERS_VOORLOPIG, ETC_NA_AFWIKKELING_VOORLOPIG, Kostenmodel
from halal_ebt.kunstdata import toevalspad, trendpad, weekmomentumpad
from halal_ebt.logboek import KluisAlOpen, Logboek
from halal_ebt.maatstaven import totaalrendement
from halal_ebt.tijdmachine import StrategieFout, speel
from halal_ebt.wereld import Stand, Wereld
from halal_ebt.werker import laad_strategie
from hulp import dagkaarsen

REPOSITORY = Path(__file__).resolve().parents[1]
MAANDAG = date(2015, 1, 5)
WEKEN = 372  # van januari 2015 tot in februari 2022
KOSTEN = CRYPTO_LIMIETORDERS_VOORLOPIG

# Een klein plan in de vorm van C1: vier jaar ontwikkelen, twee jaar kluis, drie vensters.
K1 = Toetsplan(
    hypothese="K1",
    regel="halal_ebt.regels.c1_weekmomentum:WeekMomentum",
    knop="weken",
    hoofdvariant=1,
    plateau=(2,),
    instrumenten=("munt",),
    ontwikkeling=(2016, 2019),
    kluis=(2020, 2021),
    vensterjaren=2,
    vensters_nodig=2,
    drempel=1.96,  # eenzijdig 5 procent, gedeeld door twee pogingen
    min_trades=50,
)
# En een in de vorm van H1: weinig trades, dus eis 1 wordt apart beoordeeld.
T1 = replace(
    K1,
    hypothese="T1",
    regel="halal_ebt.regels.h1_trend:TrendPerMaand",
    knop="maanden",
    hoofdvariant=3,
    instrumenten=("metaal",),
    min_trades=None,
    eis1_elders="apart te beoordelen op andere grondstoffen",
)


@lru_cache
def patroon(zaad: int = 1, instrument: str = "munt") -> tuple[Koers, ...]:
    """Koersen met ingebouwd weekmomentum: hier hoort de regel te winnen."""
    return tuple(weekmomentumpad(WEKEN, zaad, instrument=instrument, begin=MAANDAG))


@lru_cache
def toeval(zaad: int = 1, instrument: str = "munt") -> tuple[Koers, ...]:
    """Koersen zonder patroon: hier valt niets te halen."""
    return tuple(toevalspad(WEKEN * 7, zaad, instrument=instrument, begin=MAANDAG, beweging=0.03, zeven_dagen=True))


def golven(weken: int = WEKEN, op: float = 0.01, neer: float = 0.01) -> list[Koers]:
    """Zes weken een procent omhoog, zes weken een procent omlaag, en zo verder."""
    sloten, slot = [], 100.0
    for week in range(weken):
        factor = (1 + op if week % 12 < 6 else 1 - neer) ** (1 / 7)
        for _ in range(7):
            slot *= factor
            sloten.append(slot)
    return dagkaarsen(sloten, begin=MAANDAG, instrument="munt")


def boek(map_: Path, *plannen: Toetsplan) -> Logboek:
    """Een logboek waarin de hypothese van elk plan is vastgelegd."""
    (map_ / "voorregistraties").mkdir(exist_ok=True)
    logboek = Logboek(map_ / "logboek.jsonl")
    for plan in plannen:
        (map_ / "voorregistraties" / f"{plan.hypothese}.md").write_text("Als A, dan B.\n", encoding="utf-8")
        logboek.registreer_hypothese(
            plan.hypothese,
            "een proef",
            f"voorregistraties/{plan.hypothese}.md",
            "2026-12-04",
            tijd=datetime(2020, 1, 1, tzinfo=UTC),
        )
    return logboek


@pytest.fixture(scope="module")
def geslaagd(tmp_path_factory) -> Path:
    """Een map met een logboek waarin K1 de ontwikkeltoets op het patroon heeft gehaald."""
    map_ = tmp_path_factory.mktemp("geslaagd")
    assert toets(K1, patroon(), boek(map_, K1)).gehaald
    return map_


def kopie(bron: Path, doel: Path) -> Logboek:
    """Een eigen kopie van een logboek met zijn voorregistraties, om op verder te gaan."""
    shutil.copytree(bron, doel / "kopie")
    return Logboek(doel / "kopie" / "logboek.jsonl")


def toets(plan, koersen, logboek, instrument=None, kosten=KOSTEN, **meer):
    veld = Speelveld(koersen, kosten=kosten)
    return ontwikkeltoets(plan, instrument or plan.instrumenten[0], veld, logboek, apart_proces=False, **meer)


def soorten(logboek) -> list[str]:
    return [regel["soort"] for regel in logboek.regels()]


def uitkomst_van(logboek, plek: int = 0) -> dict:
    return [regel["inhoud"]["uitkomst"] for regel in logboek.regels() if regel["soort"] == "uitkomst"][plek]


# ------------------------------------------------------- de plannen en de voorregistraties


def _tekst(naam: str) -> str:
    """De voorregistratie als één lange regel, zodat een regeleinde midden in een zin niet stoort."""
    return " ".join((REPOSITORY / "logboek" / "voorregistraties" / naam).read_text(encoding="utf-8").split())


def test_de_plannen_van_h1_en_c1_volgen_de_voorregistraties():
    h1, c1 = _tekst("H1-trend-goud-zilver.md"), _tekst("C1-weekmomentum-bitcoin-ether.md")

    assert (H1.hoofdvariant, H1.plateau, H1.ontwikkeling, H1.kluis) == (12, (9, 6), (2012, 2022), (2023, 2026))
    assert "`TrendPerMaand`, met `maanden=12`" in h1 and "9 en 6 maanden: alleen voor de eis van een plateau" in h1
    assert "2012 tot en met 2022: ontwikkelperiode" in h1 and "2023 tot en met 2026: de kluis" in h1
    assert len(H1.vensters()) == 9 and H1.vensters()[0] == (2012, 2014) and H1.vensters()[-1] == (2020, 2022)
    assert "Vensters van drie jaar" in h1 and "Dat zijn er negen" in h1 and "In minstens zes" in h1
    assert H1.pogingen == 6 and "Dat zijn zes pogingen" in h1 and "boven 2,39" in h1 and H1.drempel == 2.39
    assert H1.min_trades is None and "haalt geen 100 trades" in h1

    assert (C1.hoofdvariant, C1.plateau, C1.ontwikkeling, C1.kluis) == (1, (2, 3, 4), (2019, 2024), (2025, 2026))
    assert "`WeekMomentum`, met `weken=1`" in c1 and "2, 3 en 4 weken terugkijken: alleen voor de eis" in c1
    assert "2019 tot en met 2024: ontwikkelperiode" in c1 and "2025 en 2026: de kluis" in c1
    assert len(C1.vensters()) == 5 and C1.vensters()[0] == (2019, 2020) and C1.vensters()[-1] == (2023, 2024)
    assert "Vensters van twee jaar" in c1 and "Dat zijn er vijf" in c1 and "In minstens vier" in c1
    assert C1.pogingen == 8 and "Dat zijn acht pogingen" in c1 and "boven 2,50" in c1 and C1.drempel == 2.50
    assert C1.min_trades == 100 and "Minstens 100 trades in de ontwikkelperiode" in c1
    assert C1.kosten.per_kant() * 2 == pytest.approx(0.003) and "Standaard 0,3 procent per retourtje" in c1

    for plan, soort in ((H1, "dagdata"), (C1, "crypto")):
        # De drempel is eenzijdig 5 procent, gedeeld door het aantal pogingen.
        assert round(NormalDist().inv_cdf(1 - 0.05 / plan.pogingen), 2) == plan.drempel
        assert plan.kluis_begint == KLUIS_BEGINT[soort]
        for waarde in plan.varianten:  # de regel bestaat en kent de knop
            laad_strategie(plan.regel)(**{"instrument": plan.instrumenten[0], plan.knop: waarde})


def test_een_plan_dat_niet_klopt_wordt_geweigerd():
    for fout in (
        {"plateau": (1,)},  # de hoofdvariant nog een keer
        {"instrumenten": ()},
        {"kluis": (2021, 2022)},  # een gat tussen ontwikkelen en de kluis
        {"vensters_nodig": 4},  # er zijn maar drie vensters
        {"min_trades": None},  # zonder te zeggen hoe eis 1 dan wel beoordeeld wordt
    ):
        with pytest.raises(ValueError):
            replace(K1, **fout)


def test_de_uitwerking_staat_in_het_logboek_van_voor_de_eerste_test():
    """Wie de uitwerking in de code verandert, moet dat ook in het logboek zetten."""
    regels = Logboek(REPOSITORY / "logboek" / "logboek.jsonl").regels()
    notities = [r for r in regels if r["soort"] == "notitie" and r["inhoud"].get("onderwerp") == ONDERWERP_UITWERKING]
    assert notities, "de uitwerking van de zes eisen staat nog niet in het logboek"
    assert notities[-1]["inhoud"]["punten"] == list(UITWERKING)
    pogingen = [regel["nr"] for regel in regels if regel["soort"] == "poging"]
    assert not pogingen or notities[-1]["nr"] < min(pogingen)


# ----------------------------------------------------------------------- de bouwstenen


def test_dubbele_kosten_raken_alleen_het_handelen():
    kosten = Kostenmodel(
        "proef", commissie=0.001, spread=0.002, wisselkosten=0.003, vast_per_order=1.0, beheer_per_jaar=0.004
    )
    dubbel = kosten.handel_maal(2)
    assert (dubbel.commissie, dubbel.spread, dubbel.wisselkosten, dubbel.vast_per_order) == (0.002, 0.004, 0.006, 2.0)
    assert dubbel.beheer_per_jaar == 0.004 and dubbel.naam == "proef, handel x2"
    assert kosten.maal(2).beheer_per_jaar == 0.008  # de oude knop verdubbelt alles


def test_per_dag_telt_de_laatste_stand_van_elke_kalenderdag():
    def stand(dag, uur, waarde):
        return Stand(datetime(2024, 1, dag, uur, tzinfo=UTC), waarde, 1.0)

    verloop = [stand(1, 16, 100.0), stand(2, 9, 100.0), stand(2, 16, 110.0), stand(3, 9, 110.0), stand(3, 16, 99.0)]
    assert eisen._dagrendementen(verloop) == pytest.approx([0.10, -0.10])
    assert eisen._per_jaar(0.21, 2.0) == pytest.approx(0.10)
    assert eisen._periode(2019, 2020) == (datetime(2019, 1, 1, tzinfo=UTC), datetime(2021, 1, 1, tzinfo=UTC))


# -------------------------------------------------------------------- de ontwikkeltoets


def test_een_ingebouwd_patroon_haalt_de_ontwikkeltoets_en_daarna_de_kluis(tmp_path):
    logboek = boek(tmp_path, K1)
    uitslag = toets(K1, patroon(), logboek)

    assert uitslag.gehaald and uitslag.gezakt_op == []
    assert [(eis.nummer, eis.gehaald) for eis in uitslag.eisen] == [(n, True) for n in (1, 2, 3, 4, 5)]
    # Eerst aanmelden, dan de uitkomst: de hoofdvariant, en daarna het plateau.
    assert soorten(logboek) == ["hypothese", "poging", "uitkomst", "poging", "uitkomst"]
    hoofd, plateau = logboek.pogingen("K1")
    assert hoofd["inhoud"]["variant"] == {"weken": 1, "instrument": "munt"}
    assert plateau["inhoud"]["variant"] == {"weken": 2, "instrument": "munt"}
    aanmelding = hoofd["inhoud"]
    assert (aanmelding["begin"], aanmelding["eind"], aanmelding["kluis"]) == ("2016-01-01", "2019-12-31", False)

    # De cijfers in het logboek zijn die van een gewone run over dezelfde periode, met dezelfde kosten.
    cijfers = uitkomst_van(logboek)
    koersen = [koers for koers in patroon() if koers.tijd < datetime(2020, 1, 1, tzinfo=UTC)]

    def los(strategie, instellingen):
        wereld = Wereld(koersen, kosten=KOSTEN, begin=datetime(2016, 1, 1, tzinfo=UTC))
        return speel(wereld, strategie, {"instrument": "munt", **instellingen}, apart_proces=False)

    regel, vast = los(K1.regel, {"weken": 1}), los(eisen.VASTHOUDEN, {})
    assert cijfers["rendement"] == pytest.approx(totaalrendement(regel.verloop))
    assert cijfers["vasthouden"] == pytest.approx(totaalrendement(vast.verloop))
    assert cijfers["voorsprong"] == pytest.approx(cijfers["rendement"] - cijfers["vasthouden"])
    jaren = 1460 / 365.25  # van 1 januari 2016 tot en met 31 december 2019
    per_jaar = (1 + cijfers["rendement"]) ** (1 / jaren) - (1 + cijfers["vasthouden"]) ** (1 / jaren)
    assert cijfers["voorsprong_per_jaar"] == pytest.approx(per_jaar)
    assert cijfers["orders"] == len(regel.uitvoeringen) >= 50
    assert (cijfers["eerste"], cijfers["laatste"]) == ("2016-01-01T00:00:00Z", "2019-12-31T00:00:00Z")
    assert cijfers["dossier"] == regel.stappen[-1]["dossier"]
    assert [venster["jaren"] for venster in cijfers["vensters"]] == [[2016, 2017], [2017, 2018], [2018, 2019]]
    assert cijfers["dagen"] == 1460 and cijfers["t"] > cijfers["drempel"] == 1.96
    assert cijfers["dubbele_kosten"]["voorsprong"] < cijfers["voorsprong"]

    # De kluis: één keer, en de uitkomst staat daarna vast.
    kluis = kluistoets(K1, Speelveld(patroon(), kosten=KOSTEN), logboek, apart_proces=False)["munt"]
    assert kluis.gehaald and [(eis.nummer, eis.gehaald) for eis in kluis.eisen] == [(6, True)]
    assert soorten(logboek)[5:] == ["poging", "uitkomst"]
    aanmelding = logboek.pogingen("K1")[-1]["inhoud"]
    assert aanmelding["kluis"] is True and aanmelding["variant"] == {"weken": 1, "instrumenten": ["munt"]}
    assert (aanmelding["begin"], aanmelding["eind"]) == ("2020-01-01", "2021-12-31")
    in_de_kluis = uitkomst_van(logboek, -1)["instrumenten"]["munt"]
    assert in_de_kluis["ontwikkeling_per_jaar"] == cijfers["voorsprong_per_jaar"]
    assert in_de_kluis["voorsprong_per_jaar"] >= 0.5 * cijfers["voorsprong_per_jaar"] > 0
    assert (in_de_kluis["eerste"], in_de_kluis["laatste"]) == ("2020-01-01T00:00:00Z", "2021-12-31T00:00:00Z")

    opnieuw = kluistoets(K1, Speelveld(patroon(), kosten=KOSTEN), logboek, apart_proces=False)["munt"]
    assert opnieuw == kluis and len(logboek.regels()) == 7  # geen tweede run
    with pytest.raises(KluisAlOpen):
        open_de_kluis(logboek, "K1", {"weken": 1}, "2020-01-01", "2021-12-31")
    assert logboek.controleer() == []
    for regel in logboek.regels():
        json.dumps(regel, allow_nan=False)


def test_toeval_zakt_en_wie_zakt_stopt(tmp_path):
    logboek = boek(tmp_path, K1)
    uitslag = toets(K1, toeval(), logboek)

    assert not uitslag.gehaald and uitslag.stand == "gezakt" and uitslag.gezakt_op == [2, 3, 5]
    assert soorten(logboek) == ["hypothese", "poging", "uitkomst"]  # het plateau is niet meer aangemeld
    assert uitslag.als_tekst().splitlines()[0] == "K1, munt: ontwikkelperiode 2016 tot en met 2019"
    assert "  eis 4  open     niet meer getoetst: wie één eis mist, stopt" in uitslag.als_tekst()
    assert "Oordeel: gezakt op eis 2, 3 en 5." in uitslag.als_tekst()
    assert "zonder apart proces" in uitslag.als_tekst()

    with pytest.raises(ToetsGeweigerd, match="de kluis blijft dicht"):
        kluistoets(K1, Speelveld(toeval(), kosten=KOSTEN), logboek, apart_proces=False)
    assert len(logboek.regels()) == 3


def test_geluk_is_geen_bewijs_en_slechter_dan_vasthouden_ook_niet(tmp_path):
    """Op toeval kan een regel alle vensters winnen en de dubbele kosten overleven. Eis 5 houdt dat tegen."""
    (tmp_path / "geluk").mkdir()
    geluk = boek(tmp_path / "geluk", K1)
    uitslag = toets(K1, toeval(zaad=9), geluk)
    cijfers = uitkomst_van(geluk)
    assert cijfers["vensters_gewonnen"] == 3 and cijfers["dubbele_kosten"]["voorsprong"] > 0.5
    assert 0 < cijfers["t"] < cijfers["drempel"]
    assert uitslag.gezakt_op == [5] and soorten(geluk) == ["hypothese", "poging", "uitkomst"]

    # Het omgekeerde patroon: na een goede week volgt een slechte. De regel is dan duidelijk slechter dan
    # vasthouden, en een groot verschil de verkeerde kant op telt niet als significant.
    (tmp_path / "averechts").mkdir()
    averechts = boek(tmp_path / "averechts", K1)
    koersen = weekmomentumpad(WEKEN, 1, instrument="munt", begin=MAANDAG, doorwerking=-0.5)
    uitslag = toets(K1, koersen, averechts)
    assert uitkomst_van(averechts)["t"] < -uitkomst_van(averechts)["drempel"]
    assert uitslag.gezakt_op == [2, 3, 5]


def test_een_uitkomst_is_definitief(tmp_path):
    logboek = boek(tmp_path, K1)
    eerste = toets(K1, toeval(), logboek)
    regels = logboek.regels()

    assert toets(K1, toeval(), logboek) == eerste  # dezelfde vraag: het antwoord uit het logboek
    assert toets(K1, toeval(), logboek, herhaling="ik wil een betere uitkomst") == eerste
    with pytest.raises(ToetsGeweigerd, match="veranderd sinds poging 2"):
        toets(K1, toeval(zaad=2), logboek)  # andere data
    with pytest.raises(ToetsGeweigerd, match="veranderd sinds poging 2"):
        toets(K1, toeval(), logboek, kosten=KOSTEN.maal(0.5))  # andere kosten
    assert logboek.regels() == regels  # er is niets bijgekomen
    assert uitslag_ontwikkeling(K1, "munt", logboek) == eerste


def test_de_poging_staat_in_het_logboek_voordat_de_regel_draait_en_herhalen_kost_iets(tmp_path):
    logboek = boek(tmp_path, K1)
    stuk = replace(K1, regel="hulp:ValtOm")
    with pytest.raises(StrategieFout, match="omgevallen"):
        toets(stuk, patroon(), logboek)
    assert soorten(logboek) == ["hypothese", "poging"]  # aangemeld, en geen uitkomst
    assert uitslag_ontwikkeling(K1, "munt", logboek).stand == "niet af"

    with pytest.raises(ToetsGeweigerd, match="heeft geen uitkomst"):
        toets(K1, patroon(), logboek)
    with pytest.raises(ToetsGeweigerd, match="maak eerst de ontwikkeltoets af voor munt"):
        kluistoets(K1, Speelveld(patroon(), kosten=KOSTEN), logboek, apart_proces=False)
    assert len(logboek.regels()) == 2

    reden = "de regel viel om door een fout in de code; hersteld"
    uitslag = toets(K1, patroon(), logboek, herhaling=reden)
    assert soorten(logboek) == ["hypothese", "poging", "poging", "uitkomst", "poging", "uitkomst"]
    _, herhaald, plateau = logboek.pogingen("K1")
    assert herhaald["inhoud"]["toelichting"] == reden and "toelichting" not in plateau["inhoud"]
    # Drie pogingen in plaats van twee: de drempel van eis 5 gaat omhoog.
    strenger = NormalDist().inv_cdf(1 - 0.05 / 3)
    assert uitkomst_van(logboek)["drempel"] == pytest.approx(strenger) and strenger > K1.drempel
    assert uitslag.gehaald and f"nodig: boven {strenger:.2f}".replace(".", ",") in uitslag.als_tekst()


def test_een_venster_waarin_de_regel_steeds_belegd_is_telt_niet(tmp_path):
    logboek = boek(tmp_path, K1)
    stijgend = dagkaarsen([100.0 * 1.001**dag for dag in range(WEKEN * 7)], begin=MAANDAG, instrument="munt")
    uitslag = toets(K1, stijgend, logboek)

    cijfers = uitkomst_van(logboek)
    assert cijfers["orders"] == 1 and cijfers["deel_van_de_tijd_belegd"] > 0.99
    assert cijfers["rendement"] == cijfers["vasthouden"] > 1.0  # precies gelijk aan vasthouden
    assert [(venster["voorsprong"], venster["gewonnen"]) for venster in cijfers["vensters"]] == [(0.0, False)] * 3
    assert cijfers["vensters_gewonnen"] == 0 and cijfers["t"] == 0.0
    assert uitslag.gezakt_op == [1, 2, 3, 5]


def test_bij_dubbele_kosten_kan_een_voorsprong_omslaan(tmp_path):
    """De golven leveren per ronde ruim vier procent op. Dat verdraagt 2,5 procent kosten, maar geen 5."""
    plan = replace(K1, min_trades=30)
    duur = boek(tmp_path, plan)
    uitslag = toets(plan, golven(), duur, kosten=Kostenmodel("duur", commissie=0.0125))
    cijfers = uitkomst_van(duur)
    assert cijfers["orders"] == 36 and cijfers["retourtjes"] == 18
    assert cijfers["voorsprong"] > 0.2 and cijfers["dubbele_kosten"]["voorsprong"] < -0.1
    assert uitslag.gezakt_op == [3] and soorten(duur) == ["hypothese", "poging", "uitkomst"]

    (tmp_path / "goedkoop").mkdir()
    goedkoop = boek(tmp_path / "goedkoop", plan)
    assert toets(plan, golven(), goedkoop, kosten=Kostenmodel("goedkoop", commissie=0.004)).gehaald
    assert uitkomst_van(goedkoop)["dubbele_kosten"]["voorsprong"] > 0.2


def test_het_plateau_stopt_bij_de_eerste_variant_die_mist(tmp_path):
    """Golven in een stijgende markt. Met zes weken terugkijken stapt de regel steeds te laat in en uit:
    hij verdient nog wel, maar minder dan vasthouden. Het gaat om de voorsprong, niet om de winst."""
    plan = replace(K1, min_trades=30, plateau=(6, 2))
    logboek = boek(tmp_path, plan)
    uitslag = toets(plan, golven(op=0.02), logboek, kosten=Kostenmodel("goedkoop", commissie=0.004))

    assert uitslag.stand == "gezakt" and uitslag.gezakt_op == [4]
    assert soorten(logboek) == ["hypothese", "poging", "uitkomst", "poging", "uitkomst"]
    assert [poging["inhoud"]["variant"]["weken"] for poging in logboek.pogingen("K1")] == [1, 6]  # 2 draait niet meer
    zes_weken = uitkomst_van(logboek, -1)
    assert zes_weken["rendement"] > 0 > zes_weken["voorsprong"] and zes_weken["eisen"] == {"4": False}
    assert "  eis 4  gezakt   voorsprong met 6 weken -" in uitslag.als_tekst()


def test_wat_in_de_kluis_ligt_doet_er_voor_de_ontwikkeltoets_niet_toe(tmp_path):
    grens = datetime(2020, 1, 1, tzinfo=UTC)
    alleen_vroeger = [koers for koers in patroon() if koers.tijd < grens]
    met_onzin = alleen_vroeger + [
        Koers(k.instrument, k.tijd, k.slot * 1000, open=k.open * 1000, opent=k.opent)
        for k in patroon()
        if k.tijd >= grens
    ]
    uitkomsten = []
    for naam, koersen in (("echt", patroon()), ("afgeknipt", alleen_vroeger), ("onzin", met_onzin)):
        (tmp_path / naam).mkdir()
        logboek = boek(tmp_path / naam, K1)
        toets(K1, koersen, logboek)
        uitkomsten.append([regel["inhoud"]["uitkomst"] for regel in logboek.regels() if regel["soort"] == "uitkomst"])
    assert uitkomsten[0] == uitkomsten[1] == uitkomsten[2]


def test_een_run_in_een_apart_proces_laat_van_elke_run_een_logbestand_achter(tmp_path):
    plan = replace(K1, ontwikkeling=(2016, 2017), kluis=(2018, 2018), vensterjaren=1, vensters_nodig=1, min_trades=20)
    logboek, runs = boek(tmp_path, plan), tmp_path / "runs"
    veld = Speelveld(patroon()[: 215 * 7], kosten=KOSTEN, verboden_paden=(str(tmp_path),))
    uitslag = ontwikkeltoets(plan, "munt", veld, logboek, logmap=runs)

    assert uitslag.gehaald and uitslag.opmerkingen == ()  # in een apart proces: dit telt wel
    assert sorted(pad.name for pad in runs.iterdir()) == [
        "K1-poging2-munt-dubbele-kosten.jsonl",
        "K1-poging2-munt-heel.jsonl",
        "K1-poging2-munt-venster-2016-2016.jsonl",
        "K1-poging2-munt-venster-2017-2017.jsonl",
        "K1-poging4-munt-heel.jsonl",
    ]
    logbestand = (runs / "K1-poging2-munt-heel.jsonl").read_text(encoding="utf-8")
    stappen = [json.loads(regel) for regel in logbestand.splitlines()]
    assert stappen[0]["soort"] == "kop" and stappen[0]["apart_proces"] is True
    assert stappen[0]["instellingen"] == {"instrument": "munt", "weken": 1}
    besluiten = [stap for stap in stappen if stap["soort"] == "besluit"]
    assert besluiten[-1]["dossier"] == uitkomst_van(logboek)["dossier"]  # het logboek wijst naar precies deze run
    assert uitkomst_van(logboek)["apart_proces"] is True


# ------------------------------------------------------------------------- weigeringen


def test_de_toets_begint_niet_als_er_vooraf_iets_ontbreekt(tmp_path):
    streng = replace(K1, vooraf=("databron", "kosten"), kosten=KOSTEN)
    logboek = boek(tmp_path, K1)
    kort = [koers for koers in patroon() if koers.tijd >= datetime(2017, 1, 1, tzinfo=UTC)]
    tot_mei = [koers for koers in patroon() if koers.tijd < datetime(2019, 6, 1, tzinfo=UTC)]
    zonder_opening = [Koers(koers.instrument, koers.tijd, koers.slot) for koers in patroon()]

    for match, poging in (
        ("zilver hoort niet bij K1", lambda: toets(K1, patroon(), logboek, instrument="zilver")),
        ("K9 staat niet in het logboek", lambda: toets(replace(K1, hypothese="K9"), patroon(), logboek)),
        ("moet in het logboek staan: databron en kosten", lambda: toets(streng, patroon(), logboek)),
        ("dekt 2016-01-01 tot 2020-01-01 niet: de eerste koers is van 2017-01-01", lambda: toets(K1, kort, logboek)),
        ("tot 2020-01-01 niet: de laatste koers is van 2019-05-31", lambda: toets(K1, tot_mei, logboek)),
        ("dekt 2016-01-01 tot 2020-01-01 niet: 0 koersen", lambda: toets(K1, patroon(instrument="ander"), logboek)),
    ):
        with pytest.raises(ToetsGeweigerd, match=match):
            poging()
    with pytest.raises(ValueError, match="een opening met tijdstip"):
        toets(K1, zonder_opening, logboek)
    with pytest.raises(TypeError):  # een knop die de regel niet kent
        toets(replace(K1, knop="dagen"), patroon(), logboek)
    assert soorten(logboek) == ["hypothese"]  # geen enkele poging aangemeld

    logboek.leg_vast("K1", "databron", {"bron": "kunstmatig"})
    logboek.leg_vast("K1", "kosten", {"commissie": 0.0015})
    with pytest.raises(ToetsGeweigerd, match="legt de kosten vast"):
        toets(streng, patroon(), logboek, kosten=ETC_NA_AFWIKKELING_VOORLOPIG)
    assert toets(streng, patroon(), logboek).gehaald

    # Een logboek waarin geknoeid is, is geen basis voor een toets.
    regels = logboek.pad.read_text(encoding="utf-8").replace("kunstmatig", "echt")
    logboek.pad.write_text(regels, encoding="utf-8")
    with pytest.raises(ToetsGeweigerd, match="het logboek klopt niet"):
        kluistoets(streng, Speelveld(patroon(), kosten=KOSTEN), logboek, apart_proces=False)


def test_de_kluis_wacht_op_elk_instrument_en_toetst_alleen_wie_slaagde(tmp_path):
    plan = replace(K1, instrumenten=("een", "twee"), drempel=2.24)  # vier pogingen
    koersen = patroon(instrument="een") + toeval(instrument="twee")
    veld = Speelveld(koersen, kosten=KOSTEN)
    logboek = boek(tmp_path, plan)

    assert toets(plan, koersen, logboek, instrument="een").gehaald
    with pytest.raises(ToetsGeweigerd, match="maak eerst de ontwikkeltoets af voor twee"):
        kluistoets(plan, veld, logboek, apart_proces=False)
    assert toets(plan, koersen, logboek, instrument="twee").stand == "gezakt"

    uitslagen = kluistoets(plan, veld, logboek, apart_proces=False, onvolledig="niet nodig: de periode is af")
    assert uitslagen["een"].gehaald and uitslagen["een"].eisen[0].nummer == 6
    assert uitslagen["twee"].stand == "gezakt" and uitslagen["twee"].eisen == ()
    assert "niet in de kluis getoetst" in uitslagen["twee"].als_tekst()
    aanmelding, uitkomst = logboek.regels()[-2:]
    assert aanmelding["inhoud"]["variant"] == {"weken": 1, "instrumenten": ["een"]}
    assert "toelichting" not in aanmelding["inhoud"] and uitslagen["een"].opmerkingen[1:] == ()
    assert list(uitkomst["inhoud"]["uitkomst"]["instrumenten"]) == ["een"]
    assert uitkomst["inhoud"]["uitkomst"]["niet_getoetst"] == ["twee"]
    assert uitslag_kluis(plan, logboek) == uitslagen


def test_de_kluis_eist_dezelfde_data_en_omstandigheden_als_de_ontwikkeltoets(geslaagd, tmp_path):
    logboek = kopie(geslaagd, tmp_path)
    assert uitslag_kluis(K1, logboek)["munt"].stand == "niet getoetst"

    grens = datetime(2020, 1, 1, tzinfo=UTC)
    herschreven = [k for k in patroon(zaad=2) if k.tijd < grens] + [k for k in patroon() if k.tijd >= grens]
    with pytest.raises(ToetsGeweigerd, match="zijn veranderd sinds de ontwikkeltoets"):
        kluistoets(K1, Speelveld(herschreven, kosten=KOSTEN), logboek, apart_proces=False)
    with pytest.raises(ToetsGeweigerd, match="zijn veranderd sinds de ontwikkeltoets"):
        kluistoets(K1, Speelveld(patroon(), kosten=KOSTEN.maal(0.5)), logboek, apart_proces=False)

    # De kluisperiode is nog niet af: wachten, of de reden erbij zetten.
    tot_de_zomer = [koers for koers in patroon() if koers.tijd < datetime(2021, 7, 1, tzinfo=UTC)]
    with pytest.raises(ToetsGeweigerd, match="niet tot het eind: de laatste koers is van 2021-06-30"):
        kluistoets(K1, Speelveld(tot_de_zomer, kosten=KOSTEN), logboek, apart_proces=False)
    assert soorten(logboek).count("poging") == 2  # de kluis is nog dicht

    reden = "afgesproken om in de zomer van 2021 al te toetsen"
    veld = Speelveld(tot_de_zomer, kosten=KOSTEN)
    uitslag = kluistoets(K1, veld, logboek, apart_proces=False, onvolledig=reden)["munt"]
    assert logboek.pogingen("K1")[-1]["inhoud"]["toelichting"] == reden
    assert uitkomst_van(logboek, -1)["instrumenten"]["munt"]["laatste"] == "2021-06-30T00:00:00Z"
    assert f"Let op: de kluisperiode was niet af: {reden}" in uitslag.als_tekst()


def test_een_eis_die_buiten_de_toets_valt_houdt_de_kluis_dicht_tot_er_een_oordeel_is(tmp_path):
    koersen = trendpad(1830, 2, instrument="metaal", begin=MAANDAG, drift=0.002, fase=(150, 300))
    # Twintig keer wordt er 's ochtends iets bekend, op een dag die ook een koers heeft: een extra stap, geen extra dag.
    nieuws = [
        Waarneming("nieuws", f"{k.tijd:%Y-%m-%d}", 1.0, k.tijd.replace(hour=9, minute=0)) for k in koersen[520:540]
    ]
    veld = Speelveld(koersen, nieuws, kosten=ETC_NA_AFWIKKELING_VOORLOPIG)
    (tmp_path / "eerst").mkdir()
    logboek = boek(tmp_path / "eerst", T1, K1)
    uitslag = ontwikkeltoets(T1, "metaal", veld, logboek, apart_proces=False)
    handelsdagen = {k.tijd.date() for k in koersen if date(2016, 1, 1) <= k.tijd.date() <= date(2019, 12, 31)}
    assert uitkomst_van(logboek)["dagen"] == len(handelsdagen) - 1  # eis 5 telt dagen, geen stappen

    assert uitslag.stand == "open" and not uitslag.gehaald and uitslag.gezakt_op == []
    assert uitslag.eisen[0] == eisen.Eis(1, None, "4 trades; apart te beoordelen op andere grondstoffen")
    assert [eis.gehaald for eis in uitslag.eisen[1:]] == [True, True, True, True]  # ook het plateau is gedraaid
    assert "Oordeel: open." in uitslag.als_tekst()
    with pytest.raises(ToetsGeweigerd, match="eis 1 van T1 heeft nog geen oordeel"):
        kluistoets(T1, veld, logboek, apart_proces=False)

    afgewezen = kopie(tmp_path / "eerst", tmp_path)
    leg_oordeel_vast(afgewezen, T1, 1, False, "werkt op 6 van de 20 grondstoffen uit de vastgelegde lijst")
    assert uitslag_ontwikkeling(T1, "metaal", afgewezen).gezakt_op == [1]
    with pytest.raises(ToetsGeweigerd, match="de kluis blijft dicht"):
        kluistoets(T1, veld, afgewezen, apart_proces=False)

    with pytest.raises(ToetsGeweigerd, match="door de toets zelf beoordeeld"):
        leg_oordeel_vast(logboek, K1, 1, True, "dit telt de toets zelf")
    with pytest.raises(ToetsGeweigerd, match="zonder toelichting"):
        leg_oordeel_vast(logboek, T1, 1, True, " ")
    leg_oordeel_vast(logboek, T1, 1, True, "werkt op 14 van de 20 grondstoffen uit de vastgelegde lijst")
    with pytest.raises(ToetsGeweigerd, match="heeft al een oordeel"):
        leg_oordeel_vast(logboek, T1, 1, False, "bij nader inzien")

    uitslag = uitslag_ontwikkeling(T1, "metaal", logboek)
    assert uitslag.gehaald and uitslag.eisen[0].gehaald is True and "14 van de 20" in uitslag.eisen[0].uitleg
    assert kluistoets(T1, veld, logboek, apart_proces=False)["metaal"].eisen[0].nummer == 6
    assert logboek.controleer() == []


def test_een_kluis_die_openging_zonder_uitkomst_gaat_niet_vanzelf_nog_eens_open(geslaagd, tmp_path):
    logboek = kopie(geslaagd, tmp_path)
    veld = Speelveld(patroon(), kosten=KOSTEN)
    with pytest.raises(StrategieFout, match="omgevallen"):
        kluistoets(replace(K1, regel="hulp:ValtOm"), veld, logboek, apart_proces=False)
    assert soorten(logboek)[-1] == "poging" and logboek.pogingen("K1")[-1]["inhoud"]["kluis"] is True
    assert uitslag_kluis(K1, logboek)["munt"].stand == "niet af"
    with pytest.raises(KluisAlOpen, match="heeft geen uitkomst"):
        kluistoets(K1, veld, logboek, apart_proces=False)


def test_in_de_kluis_moet_minstens_de_helft_van_de_voorsprong_overblijven(tmp_path):
    """Tot eind 2019 het sterke patroon, daarna de golven met dure orders: nog winst, maar veel minder."""
    wissel = datetime(2019, 12, 30, tzinfo=UTC)  # een maandag
    vroeger = [koers for koers in patroon() if koers.tijd <= wissel]
    factor = vroeger[-1].slot / 100.0
    later = [
        Koers("munt", k.tijd, k.slot * factor, open=k.open * factor, opent=k.opent)
        for k in dagkaarsen([k.slot for k in golven(weken=112)], begin=wissel.date(), instrument="munt")
    ]
    kosten = Kostenmodel("duur", commissie=0.0125)
    logboek = boek(tmp_path, K1)
    assert toets(K1, vroeger + later, logboek, kosten=kosten).gehaald

    uitslag = kluistoets(K1, Speelveld(vroeger + later, kosten=kosten), logboek, apart_proces=False)["munt"]
    cijfers = uitkomst_van(logboek, -1)["instrumenten"]["munt"]
    assert 0 < cijfers["voorsprong_per_jaar"] < 0.5 * cijfers["ontwikkeling_per_jaar"]
    assert uitslag.stand == "gezakt" and uitslag.gezakt_op == [6]
    assert "Oordeel: gezakt op eis 6." in uitslag.als_tekst()
