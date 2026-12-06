"""De zes eisen als één toets: wat in de voorregistraties staat, is wat de code doet."""

import json
import math
import random
import shutil
from dataclasses import replace
from datetime import date, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from statistics import NormalDist, fmean, stdev

import pytest

import hulp
from halal_ebt import eisen
from halal_ebt.bewakers import ShariaBewaker
from halal_ebt.eisen import (
    C1,
    GROEPSMAAT,
    H1,
    H2,
    ONDERWERP_UITWERKING,
    UITWERKING,
    Speelveld,
    ToetsGeweigerd,
    Toetsplan,
    groepskeuze,
    groepstoets,
    kluistoets,
    leg_oordeel_vast,
    ontwikkeltoets,
    uitslag_groep,
    uitslag_kluis,
    uitslag_ontwikkeling,
)
from halal_ebt.kern import UTC, Koers, Waarneming
from halal_ebt.kluis import KLUIS_BEGINT, open_de_kluis
from halal_ebt.kosten import (
    CRYPTO_LIMIETORDERS_VOORLOPIG,
    ETC_NA_AFWIKKELING_VOORLOPIG,
    H1_ETC_MET_WISSELKOSTEN,
    Kostenmodel,
)
from halal_ebt.kunstdata import toevalspad, trendpad, weekmomentumpad
from halal_ebt.logboek import KluisAlOpen, Logboek
from halal_ebt.maatstaven import totaalrendement
from halal_ebt.tijdmachine import StrategieFout, speel
from halal_ebt.wereld import Stand, Wereld
from halal_ebt.werker import laad_strategie
from hulp import dagkaarsen, koersen_op, werkdagen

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


# En een in de vorm van H2: de regel wisselt tussen twee instrumenten, en van de gewonnen vensters
# mogen er twee elkaar niet overlappen.
P1 = replace(
    T1,
    hypothese="P1",
    regel="halal_ebt.regels.h2_verhouding:WisselOpVerhouding",
    hoofdvariant=4,
    plateau=(6,),
    instrumenten=("goud/zilver",),
    losse_vensters=2,
    eis1_elders="apart te beoordelen op andere paren",
)
P0 = replace(P1, hypothese="P0", losse_vensters=0)
PAARBEWAKER = ShariaBewaker({"goud", "zilver"}, afwikkel_koersen=2, opbrengst_afwachten=True)


@lru_cache
def wip(alleen: tuple[int, ...] | None = None, d: float = 0.03) -> tuple[Koers, ...]:
    """Goud en zilver waarvan de verhouding elke maand heen en weer wipt, van 2015 tot en met 2021.

    Goud stijgt elke werkdag een fractie. De logaritme van goud gedeeld door zilver staat aan het eind
    van de ene maand op +d en aan het eind van de volgende op -d, met een rechte lijn ertussen. Wie bij
    een hoge verhouding zilver koopt, heeft de maand erna de wind mee. Met ``alleen`` wipt de verhouding
    alleen in die jaren en staat ze verder stil op nul.
    """
    dagen = werkdagen(date(2015, 1, 1), date(2021, 12, 31))
    per_maand: dict[tuple[int, int], list[date]] = {}
    for dag in dagen:
        per_maand.setdefault((dag.year, dag.month), []).append(dag)
    goud, zilver, slot, vorig_eind = {}, {}, 100.0, 0.0
    for nummer, (maand, van_de_maand) in enumerate(per_maand.items()):
        eind = 0.0 if alleen is not None and maand[0] not in alleen else (d if nummer % 2 == 0 else -d)
        for plek, dag in enumerate(van_de_maand, start=1):
            slot *= 1.0002
            verhouding = vorig_eind + (eind - vorig_eind) * plek / len(van_de_maand)
            goud[dag], zilver[dag] = slot, slot / math.exp(verhouding)
        vorig_eind = eind
    return tuple(koersen_op(dagen, goud, instrument="goud") + koersen_op(dagen, zilver, instrument="zilver"))


def paarveld(koersen=None, sharia=PAARBEWAKER) -> Speelveld:
    return Speelveld(wip() if koersen is None else koersen, kosten=H1_ETC_MET_WISSELKOSTEN, sharia=sharia)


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


def test_het_plan_van_h2_volgt_de_voorregistratie():
    h2 = _tekst("H2-wissel-goud-zilver.md")

    assert (H2.hoofdvariant, H2.plateau, H2.ontwikkeling, H2.kluis) == (12, (9, 15), (2012, 2022), (2023, 2026))
    assert "`WisselOpVerhouding`, met `maanden=12`, op het paar `goud/zilver`" in h2
    assert H2.instrumenten == ("goud/zilver",) and "Er is dus één oordeel, niet één per metaal" in h2
    assert "9 en 15 maandeinden: alleen voor de eis van een plateau" in h2
    assert "2012 tot en met 2022: ontwikkelperiode" in h2 and "2023 tot en met 2026: de kluis" in h2
    assert len(H2.vensters()) == 9 and H2.vensters()[0] == (2012, 2014) and H2.vensters()[-1] == (2020, 2022)
    assert "Vensters van drie jaar" in h2 and "Dat zijn er negen" in h2 and "In minstens zes" in h2
    assert H2.vensters_nodig == 6 and H2.losse_vensters == 3
    assert "minstens drie zijn die elkaar niet overlappen" in h2
    assert H2.pogingen == 3 and "Dat zijn drie pogingen" in h2 and "boven 2,13" in h2 and H2.drempel == 2.13
    assert round(NormalDist().inv_cdf(1 - 0.05 / H2.pogingen), 2) == H2.drempel
    # Eis 1 valt buiten de toets en houdt de kluis dicht tot er een oordeel is.
    assert H2.min_trades is None and "haalt naar verwachting geen 100 trades" in h2
    assert "hoeveel trades hij zelf ook haalt" in h2 and "hoeveel trades hij zelf ook haalt" in H2.eis1_elders
    assert "blijft de kluis dicht" in h2
    assert H2.vooraf == ("databron", "kosten")
    # Dezelfde kosten als H1: 0,2 procent per koop of verkoop, dus 0,4 procent per wissel.
    assert H2.kosten == H1.kosten and H2.kosten.per_kant() * 2 == pytest.approx(0.004)
    assert "0,4 procent per wissel" in h2
    assert H2.kluis_begint == KLUIS_BEGINT["dagdata"]
    for waarde in H2.varianten:  # de regel bestaat, kent de knop en speelt op het paar
        regel = laad_strategie(H2.regel)(**{"instrument": H2.instrumenten[0], H2.knop: waarde})
        assert (regel.eerste, regel.tweede, regel.maanden) == ("goud", "zilver", waarde)


def test_een_plan_dat_niet_klopt_wordt_geweigerd():
    for fout in (
        {"plateau": (1,)},  # de hoofdvariant nog een keer
        {"instrumenten": ()},
        {"instrumenten": ("a/a",)},  # een paar bestaat uit twee verschillende instrumenten
        {"instrumenten": ("a/b/c",)},
        {"instrumenten": ("a/",)},
        {"kluis": (2021, 2022)},  # een gat tussen ontwikkelen en de kluis
        {"vensters_nodig": 4},  # er zijn maar drie vensters
        {"losse_vensters": 3},  # in vier jaar passen maar twee vensters van twee jaar naast elkaar
        {"losse_vensters": -1},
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


# ---------------------------------------------------------------------- een regel op een paar


def test_een_paar_speelt_in_een_wereld_met_allebei_tegen_het_eerste_vasthouden(tmp_path):
    logboek = boek(tmp_path, P1)
    uitslag = ontwikkeltoets(P1, "goud/zilver", paarveld(), logboek, apart_proces=False)

    assert uitslag.stand == "open" and uitslag.gezakt_op == []
    assert [eis.gehaald for eis in uitslag.eisen] == [None, True, True, True, True]
    assert uitslag.titel.startswith("P1, goud/zilver:")
    assert uitslag.eisen[1].uitleg == (
        "3 van de 3 vensters beter dan goud vasthouden, nodig: 2; daarvan overlappen er 2 elkaar niet, nodig: 2"
    )
    hoofd, plateau = logboek.pogingen("P1")
    assert hoofd["inhoud"]["variant"] == {"maanden": 4, "instrument": "goud/zilver"}
    assert plateau["inhoud"]["variant"] == {"maanden": 6, "instrument": "goud/zilver"}

    # De cijfers zijn die van een gewone run in een wereld met goud en zilver, naast goud vasthouden.
    cijfers = uitkomst_van(logboek)
    koersen = [koers for koers in wip() if koers.tijd < datetime(2020, 1, 1, tzinfo=UTC)]

    def los(strategie, instellingen):
        wereld = Wereld(
            koersen, kosten=H1_ETC_MET_WISSELKOSTEN, sharia=PAARBEWAKER, begin=datetime(2016, 1, 1, tzinfo=UTC)
        )
        return speel(wereld, strategie, instellingen, apart_proces=False)

    regel = los(P1.regel, {"instrument": "goud/zilver", "maanden": 4})
    vast = los(eisen.VASTHOUDEN, {"instrument": "goud"})
    assert cijfers["rendement"] == pytest.approx(totaalrendement(regel.verloop))
    assert cijfers["vasthouden"] == pytest.approx(totaalrendement(vast.verloop))
    assert cijfers["voorsprong"] > 0.5 and cijfers["orders"] == len(regel.uitvoeringen)
    assert cijfers["omstandigheden"]["opbrengst_afwachten"] is True
    assert cijfers["omstandigheden"]["toegestaan"] == ["goud", "zilver"]

    # De regel wisselt elke maand: verkopen, en twee koersen later kopen met de afgewikkelde opbrengst.
    wissels = [u for u in regel.uitvoeringen if u.stuks < 0]
    assert len(wissels) >= 40
    for verkoop in wissels[:-1]:
        koop = next(u for u in regel.uitvoeringen if u.tijd > verkoop.tijd)
        tussen = [stand for stand in regel.verloop if verkoop.tijd <= stand.tijd < koop.tijd]
        assert koop.stuks > 0 and koop.instrument != verkoop.instrument and len(tussen) == 2
        assert all(stand.belegd == 0.0 for stand in tussen)
    in_bezit = cijfers["deel_van_de_tijd_in"]
    assert set(in_bezit) == {"goud", "zilver"} and 0.3 < in_bezit["zilver"] < in_bezit["goud"] < 0.6
    assert sum(in_bezit.values()) == pytest.approx(cijfers["deel_van_de_tijd_belegd"], abs=0.01)

    # Eis 1 valt buiten deze toets: de kluis blijft dicht tot er een oordeel is, en gaat dan open voor het paar.
    with pytest.raises(ToetsGeweigerd, match="eis 1 van P1 heeft nog geen oordeel: apart te beoordelen op andere paren"):
        kluistoets(P1, paarveld(), logboek, apart_proces=False)
    leg_oordeel_vast(logboek, P1, 1, True, "werkt op de vastgelegde groep van paren")
    kluis = kluistoets(P1, paarveld(), logboek, apart_proces=False)["goud/zilver"]
    assert kluis.gehaald and [(eis.nummer, eis.gehaald) for eis in kluis.eisen] == [(6, True)]
    aanmelding = logboek.pogingen("P1")[-1]["inhoud"]
    assert aanmelding["kluis"] is True and aanmelding["variant"] == {"maanden": 4, "instrumenten": ["goud/zilver"]}
    assert logboek.controleer() == []


def test_gewonnen_vensters_die_overlappen_zijn_geen_losse_tijdvakken(tmp_path):
    """Het patroon zit alleen in 2017. Twee van de drie vensters zijn gewonnen, maar ze delen dat ene jaar."""
    logboek = boek(tmp_path, P1, P0)
    veld = paarveld(wip(alleen=(2017,)))

    streng = ontwikkeltoets(P1, "goud/zilver", veld, logboek, apart_proces=False)
    assert streng.gezakt_op == [2]
    assert streng.eisen[1].uitleg == (
        "2 van de 3 vensters beter dan goud vasthouden, nodig: 2; daarvan overlappen er 1 elkaar niet, nodig: 2"
    )
    cijfers = uitkomst_van(logboek)
    assert [venster["gewonnen"] for venster in cijfers["vensters"]] == [True, True, False]
    assert (cijfers["vensters_gewonnen"], cijfers["vensters_los"], cijfers["vensters_los_nodig"]) == (2, 1, 2)

    # Zonder die extra eis is twee van de drie genoeg, en staat er niets over overlappen in de uitkomst.
    soepel = ontwikkeltoets(P0, "goud/zilver", veld, logboek, apart_proces=False)
    assert soepel.eisen[1].gehaald is True
    assert soepel.eisen[1].uitleg == "2 van de 3 vensters beter dan goud vasthouden, nodig: 2"
    assert "vensters_los" not in uitkomst_van(logboek, 1)


def test_losse_vensters_telt_het_grootste_aantal_dat_elkaar_niet_overlapt():
    negen = H2.vensters()
    assert eisen._losse_vensters([]) == 0 and eisen._losse_vensters(negen) == 3
    assert eisen._losse_vensters([negen[0], negen[3], negen[6]]) == 3  # 2012-2014, 2015-2017 en 2018-2020
    assert eisen._losse_vensters(negen[:3]) == 1  # 2012-2014, 2013-2015 en 2014-2016 delen 2014
    # Zes van de negen gewonnen is niet vanzelf drie losse tijdvakken: twee klonten van drie zijn er twee.
    assert eisen._losse_vensters([negen[plek] for plek in (1, 2, 3, 5, 6, 7)]) == 2


def test_een_paar_vraagt_data_en_een_bewaker_voor_allebei(tmp_path):
    logboek = boek(tmp_path, P1)
    alleen_goud = [koers for koers in wip() if koers.instrument == "goud"]
    for match, veld in (
        ("de data van zilver dekt 2016-01-01 tot 2020-01-01 niet: 0 koersen", paarveld(alleen_goud)),
        ("laat zilver niet toe", paarveld(sharia=ShariaBewaker({"goud"}))),
        # Wie op afwikkeling wacht, moet bij een paar ook op de opbrengst van de verkoop wachten.
        ("opbrengst_afwachten", paarveld(sharia=ShariaBewaker({"goud", "zilver"}, afwikkel_koersen=2))),
    ):
        with pytest.raises(ToetsGeweigerd, match=match):
            ontwikkeltoets(P1, "goud/zilver", veld, logboek, apart_proces=False)
    with pytest.raises(ToetsGeweigerd, match="goud hoort niet bij P1"):
        ontwikkeltoets(P1, "goud", paarveld(), logboek, apart_proces=False)
    # De groepstoets van H1 speelt op losse instrumenten en past niet op een paar.
    with pytest.raises(ToetsGeweigerd, match="P1 speelt op een paar"):
        groepstoets(P1, paarveld(), logboek, apart_proces=False)
    assert soorten(logboek) == ["hypothese"]  # er is niets aangemeld


def test_op_de_opbrengst_wachten_hoort_bij_de_omstandigheden_maar_alleen_als_het_aan_staat():
    """Zo blijven de omstandigheden bij de uitkomsten van H1 en C1 in het logboek wat ze waren."""
    gewoon = eisen._omstandigheden(paarveld(sharia=ShariaBewaker({"goud", "zilver"}, afwikkel_koersen=2)))
    assert "opbrengst_afwachten" not in gewoon
    assert eisen._omstandigheden(paarveld()) == {**gewoon, "opbrengst_afwachten": True}


# ------------------------------------------------------------------------ de groepstoets

# Een plan in de vorm van H1, met een snelle regel: eis 1 wordt op een groep andere instrumenten beoordeeld.
G1 = Toetsplan(
    hypothese="G1",
    regel="hulp:Meeloper",
    knop="dagen",
    hoofdvariant=2,
    plateau=(3,),
    instrumenten=("eigen",),
    ontwikkeling=(2016, 2016),
    kluis=(2017, 2017),
    vensterjaren=1,
    vensters_nodig=1,
    drempel=1.96,
    min_trades=None,
    eis1_elders="de groepstoets beoordeelt dit op andere instrumenten",
    vooraf=("eis 1",),
)
NAMEN = tuple(f"g{nummer:02d}" for nummer in range(1, 13))
START = date(2015, 11, 2)  # een maandag: twee maanden voorgeschiedenis vóór 2016
GROEPSKOSTEN = ETC_NA_AFWIKKELING_VOORLOPIG
JAAR = (datetime(2016, 1, 1, tzinfo=UTC), datetime(2017, 1, 1, tzinfo=UTC))
# Kop of munt voor H1, beurt 1, op de eerste tien werkdagen van 2016: waar staat gespiegeld?
EERSTE_TIEN_H1 = [False, False, False, True, False, False, True, True, True, False]


@lru_cache
def golf(naam: str, zaad: int, aantal: int = 310) -> tuple[Koers, ...]:
    """Korte trends van zes tot twaalf dagen: een snelle trendvolger hoort hier op de goede dagen belegd te zijn."""
    return tuple(trendpad(aantal, zaad, instrument=naam, begin=START, drift=0.01, beweging=0.004, fase=(6, 12)))


@lru_cache
def daling(naam: str, zaad: int, aantal: int = 310) -> tuple[Koers, ...]:
    """Een dalende markt zonder patroon: elke dag een toevallige stap rond min 0,3 procent."""
    return tuple(toevalspad(aantal, zaad, instrument=naam, begin=START, beweging=0.01, drift=-0.003))


def groepsveld(maak=golf, **meer) -> Speelveld:
    """De hele groep onder dezelfde omstandigheden als het eigen instrument; de bewaker laat de groep toe."""
    koersen = [koers for nummer, naam in enumerate(NAMEN) for koers in maak(naam, 100 + nummer)]
    return Speelveld(koersen, **{"kosten": GROEPSKOSTEN, "sharia": ShariaBewaker(set(NAMEN)), **meer})


EIGEN = Speelveld(golf("eigen", 7, 570), kosten=GROEPSKOSTEN, sharia=ShariaBewaker({"eigen"}))


@pytest.fixture
def negentien(monkeypatch):
    """Negentien beurten in plaats van 199: het kleinste aantal waarbij onderdeel b nog te halen is."""
    monkeypatch.setattr(eisen, "GROEP_BEURTEN", 19)


@pytest.fixture(scope="module")
def wachtend(tmp_path_factory) -> Path:
    """Een map met een logboek waarin G1 op het eigen instrument alles haalde, op eis 1 na: die wacht op de groep."""
    map_ = tmp_path_factory.mktemp("wachtend")
    logboek = boek(map_, G1)
    logboek.leg_vast("G1", "eis 1", groepskeuze(G1, NAMEN, "kunstmatig"))
    assert ontwikkeltoets(G1, "eigen", EIGEN, logboek, apart_proces=False).stand == "open"
    return map_


def test_de_groepskeuze_legt_groep_bron_en_maat_vast():
    keuze = groepskeuze(G1, NAMEN, "kunstmatig")
    assert keuze == {"groep": list(NAMEN), "bron": "kunstmatig", "maat": list(GROEPSMAAT)}
    for match, groep, bron in (
        ("minstens 12 instrumenten, deze telt er 11", NAMEN[:11], "kunstmatig"),
        ("elk instrument komt één keer voor", NAMEN + NAMEN[:1], "kunstmatig"),
        ("andere instrumenten dan die van G1: eigen", NAMEN + ("eigen",), "kunstmatig"),
        ("een lijst met de namen", NAMEN[:11] + ("",), "kunstmatig"),
        ("de bron van de data", NAMEN, " "),
    ):
        with pytest.raises(ToetsGeweigerd, match=match):
            groepskeuze(G1, groep, bron)

    # De getallen in de tekst van de maat zijn die van de code.
    tekst, beurten = " ".join(GROEPSMAAT), eisen.GROEP_BEURTEN
    assert f"telt minstens {eisen.GROEP_MINSTENS} instrumenten" in tekst
    assert f"samen minstens {eisen.GROEP_TRADES} uitgevoerde orders" in tekst
    assert f"speelt op {beurten} van zulke toevalsversies" in tekst and f"n van 1 tot en met {beurten}" in tekst
    assert f"hooguit {eisen._groep_hooguit(1)} van de {beurten} een groepsscore" in tekst
    assert f"({eisen._groep_hooguit(1)} + 1) / ({beurten} + 1)" in tekst
    assert f"hooguit {eisen._groep_hooguit(2)} van de {beurten} minstens zo goed" in tekst
    assert f"'hypothese:{eisen.ONDERWERP_EIS1}:n'" in tekst


def test_de_groepskeuze_in_het_logboek_past_bij_de_code():
    """Wie de maat in de code verandert nadat de groep is vastgelegd, krijgt het hier te horen."""
    keuze = Logboek(REPOSITORY / "logboek" / "logboek.jsonl").vastgelegd("H1").get(eisen.ONDERWERP_EIS1)
    if eisen._is_groepskeuze(keuze):
        assert eisen._lees_groepskeuze(H1, keuze) == keuze["groep"]


def test_de_drempel_van_onderdeel_b_is_vijf_procent_gedeeld_door_het_aantal_aanmeldingen(monkeypatch):
    assert [eisen._groep_hooguit(aangemeld) for aangemeld in range(1, 12)] == [9, 4, 2, 1, 1, 0, 0, 0, 0, 0, -1]
    for aangemeld in range(1, 12):  # het grootste aantal waarbij (aantal + 1) / 200 binnen de gedeelde 5 procent blijft
        hooguit = eisen._groep_hooguit(aangemeld)
        assert (hooguit + 1) * 100 * aangemeld <= 5 * 200 < (hooguit + 2) * 100 * aangemeld
    monkeypatch.setattr(eisen, "GROEP_BEURTEN", 19)
    assert [eisen._groep_hooguit(aangemeld) for aangemeld in (1, 2)] == [0, -1]


def test_kop_of_munt_per_dag_ligt_vast_door_het_zaad():
    kalender = werkdagen(date(2016, 1, 1), date(2016, 12, 30))
    dagen = eisen._spiegeldagen("G1", 1, kalender)
    assert dagen == eisen._spiegeldagen("G1", 1, kalender) and dagen <= set(kalender)
    # Zoals het in de maat staat: elke dag in kalendervolgorde een toevalsgetal, en onder een half wordt gespiegeld.
    toeval = random.Random("G1:eis 1:1")
    assert dagen == {dag for dag in kalender if toeval.random() < 0.5}
    assert 0.4 < len(dagen) / len(kalender) < 0.6
    versies = [eisen._spiegeldagen(naam, beurt, kalender) for naam in ("G1", "H1") for beurt in (1, 2)]
    assert len({frozenset(versie) for versie in versies}) == 4  # elke hypothese en elke beurt haar eigen worpen
    # Vastgepind, zodat een andere generator of een ander zaad niet ongemerkt andere toevalsversies geeft.
    eerste_tien = [dag in eisen._spiegeldagen("H1", 1, kalender) for dag in kalender[:10]]
    assert eerste_tien == EERSTE_TIEN_H1


def _bewegingen(rij, veld="slot"):
    """Per koers de logaritme van een veld gedeeld door het slot ervoor."""
    return [math.log(getattr(koers, veld) / vorige.slot) for vorige, koers in zip(rij, rij[1:])]


def test_spiegelen_keert_de_beweging_van_een_dag_om_en_laat_de_rest_staan():
    koersen = toevalspad(30, 3, instrument="x", begin=date(2015, 12, 21), drift=0.002)
    begin, eind = datetime(2016, 1, 1, tzinfo=UTC), datetime(2016, 1, 25, tzinfo=UTC)
    voor = [koers for koers in koersen if koers.tijd < begin]
    binnen = [koers for koers in koersen if begin <= koers.tijd < eind]
    assert (len(voor), len(binnen)) == (9, 16)
    dagen = {koers.tijd.date() for koers in binnen[::3]}  # elke derde dag gespiegeld

    nieuw = eisen._gespiegeld(koersen, begin, eind, dagen)
    assert nieuw[:9] == voor and len(nieuw) == 25  # de voorgeschiedenis blijft staan, wat na de periode komt vervalt
    assert [(k.instrument, k.tijd, k.opent) for k in nieuw] == [(k.instrument, k.tijd, k.opent) for k in voor + binnen]

    echt, midden = voor[-1:] + binnen, fmean(_bewegingen(voor[-1:] + binnen))
    for veld, tegenhanger in (("slot", "slot"), ("open", "open"), ("hoog", "laag"), ("laag", "hoog")):
        rijen = zip(binnen, _bewegingen(echt, veld), _bewegingen(echt, tegenhanger), _bewegingen(nieuw[8:], veld))
        for koers, zelfde, gespiegeld, werd in rijen:
            # Een gespiegelde dag ligt even ver aan de andere kant van het gemiddelde; hoog en laag wisselen van plaats.
            verwacht = 2 * midden - gespiegeld if koers.tijd.date() in dagen else zelfde
            assert werd == pytest.approx(verwacht, abs=1e-12)
    assert all(k.laag <= min(k.open, k.slot) and max(k.open, k.slot) <= k.hoog for k in nieuw)

    # Zonder gespiegelde dagen verandert er niets; alle dagen twee keer spiegelen geeft de echte koersen terug.
    ongemoeid = eisen._gespiegeld(koersen, begin, eind, set())
    assert [k.slot for k in ongemoeid] == pytest.approx([k.slot for k in voor + binnen])
    alle = {koers.tijd.date() for koers in binnen}
    heen = eisen._gespiegeld(koersen, begin, eind, alle)
    # Met alle dagen gespiegeld blijven de gemiddelde richting en dus het eindpunt gelijk, en is de weg erheen anders.
    assert fmean(_bewegingen(heen[8:])) == pytest.approx(midden) and heen[-1].slot == pytest.approx(binnen[-1].slot)
    assert max(abs(nieuwe.slot / koers.slot - 1) for nieuwe, koers in zip(heen[9:], binnen)) > 0.01
    terug = eisen._gespiegeld(heen, begin, eind, alle)
    assert [k.slot for k in terug[9:]] == pytest.approx([k.slot for k in binnen])
    assert [k.hoog for k in terug[9:]] == pytest.approx([k.hoog for k in binnen])

    # Zonder voorgeschiedenis heeft de eerste koers geen beweging: hij blijft staan en de rest spiegelt.
    zonder = eisen._gespiegeld(binnen, begin, eind, alle)
    eigen_midden = fmean(_bewegingen(binnen))
    assert zonder[0] == binnen[0]
    assert _bewegingen(zonder) == pytest.approx([2 * eigen_midden - beweging for beweging in _bewegingen(binnen)])
    # Koersen met alleen een slot, en een periode zonder koersen.
    kaal = eisen._gespiegeld([Koers("x", k.tijd, k.slot) for k in koersen], begin, eind, alle)
    assert [k.slot for k in kaal] == pytest.approx([k.slot for k in heen])
    assert all(k.open is None and k.opent is None and k.hoog is None and k.laag is None for k in kaal)
    assert eisen._gespiegeld(voor, begin, eind, alle) == voor


def test_de_score_telt_wanneer_de_regel_belegd_was_en_niet_hoe_vaak():
    # Vier dagkoersen, die sluiten op 4 tot en met 7 januari: 10 procent omhoog, 10 omlaag, 10 omhoog.
    koersen = dagkaarsen([100.0, 110.0, 99.0, 108.9], begin=date(2016, 1, 3), instrument="x")

    def verloop(*standen):
        dagen = [datetime(2016, 1, 4 + nummer, tzinfo=UTC) for nummer in range(len(standen))]
        return [Stand(dag, waarde, deel) for dag, (waarde, deel) in zip(dagen, standen)]

    # Belegd op de twee dagen dat de koers steeg en contant op de dag dat hij daalde: twee derde van de tijd belegd.
    toets, belegd = eisen._tijdkeuze(verloop((1000.0, 1.0), (1100.0, 0.0), (1100.0, 1.0), (1210.0, 1.0)), koersen)
    assert belegd == pytest.approx(2 / 3)
    # Per dag: 10% - 2/3 x 10%, 0% + 2/3 x 10% en 10% - 2/3 x 10%.
    assert toets.aantal == 3 and toets.gemiddeld == pytest.approx(4 / 90) and toets.t == pytest.approx(4.0)

    # Precies andersom belegd: even vaak, op de verkeerde dagen.
    toets, belegd = eisen._tijdkeuze(verloop((1000.0, 0.0), (1000.0, 1.0), (900.0, 0.0), (900.0, 0.0)), koersen)
    assert belegd == pytest.approx(1 / 3) and toets.gemiddeld == pytest.approx((-0.1 - 0.1 / 3) / 3)
    # Steeds voor de helft belegd verdient geld in een stijgende markt, maar kiest geen moment: de score is nul.
    half = verloop((1000.0, 0.5), (1050.0, 0.5), (997.5, 0.5), (1047.375, 0.5))
    toets, belegd = eisen._tijdkeuze(half, koersen)
    assert belegd == 0.5 and toets.gemiddeld == pytest.approx(0.0, abs=1e-15)
    # Een dag zonder nieuwe koers telt voor het instrument als nul.
    met_gat = [koersen[0], koersen[1], koersen[3]]
    toets, _ = eisen._tijdkeuze(verloop((1000.0, 1.0), (1100.0, 1.0), (1100.0, 1.0), (1089.0, 1.0)), met_gat)
    assert toets.gemiddeld == pytest.approx(0.0, abs=1e-15)

    begin, eind = datetime(2016, 1, 1, tzinfo=UTC), datetime(2016, 2, 1, tzinfo=UTC)
    assert eisen._beweeglijkheid(koersen, begin, eind) == pytest.approx(stdev([0.10, -0.10, 0.10]))
    assert eisen._beweeglijkheid(koersen[:2], begin, eind) == 0.0  # te weinig dagen om iets te meten
    assert eisen._beweeglijkheid(koersen, datetime(2016, 1, 5, 12, tzinfo=UTC), eind) == 0.0  # alleen binnen de periode


def test_de_groepstoets_haalt_eis_1_als_de_regel_op_de_groep_de_goede_dagen_kiest(wachtend, tmp_path, negentien):
    logboek = kopie(wachtend, tmp_path)
    assert uitslag_groep(G1, logboek).stand == "niet getoetst"
    assert uitslag_ontwikkeling(G1, "eigen", logboek).stand == "open"
    veld, runs = groepsveld(golf), tmp_path / "runs"

    uitslag = groepstoets(G1, veld, logboek, logmap=runs)  # de echte runs in een apart proces, zoals het hoort
    assert uitslag.gehaald and [(eis.nummer, eis.gehaald) for eis in uitslag.eisen] == [(1, True)]
    assert uitslag.opmerkingen == ()
    # Eerst aanmelden, dan de uitkomst, dan het oordeel over eis 1.
    assert soorten(logboek)[-3:] == ["poging", "uitkomst", "oordeel"]
    aanmelding = logboek.pogingen("G1")[-1]
    nummer, inhoud = aanmelding["nr"], aanmelding["inhoud"]
    assert inhoud["variant"] == {"dagen": 2, "groep": list(NAMEN)} and "toelichting" not in inhoud
    assert (inhoud["begin"], inhoud["eind"], inhoud["kluis"]) == ("2016-01-01", "2016-12-31", False)
    # Van elke echte run een logbestand; de toevalsversies laten er geen achter.
    assert sorted(pad.name for pad in runs.iterdir()) == [f"G1-poging{nummer}-groep-{naam}.jsonl" for naam in NAMEN]

    uitkomst = uitkomst_van(logboek, -1)
    assert uitkomst["toets"] == "groep" and uitkomst["apart_proces"] is True
    assert list(uitkomst["instrumenten"]) == list(NAMEN)
    assert uitkomst["orders"] == sum(cijfers["orders"] for cijfers in uitkomst["instrumenten"].values()) >= 100
    assert uitkomst["orders_nodig"] == 100 and uitkomst["aangemeld"] == 1 and uitkomst["hooguit"] == 0
    assert uitkomst["score"] == pytest.approx(fmean(cijfers["score"] for cijfers in uitkomst["instrumenten"].values()))
    assert uitkomst["beurten"] == len(uitkomst["toeval"]) == 19 and uitkomst["minstens_zo_goed"] == 0
    assert max(uitkomst["toeval"]) < 0.1 * uitkomst["score"]  # met een toevallige richting blijft er niets van over
    assert uitkomst["onderdelen"] == {"a": True, "b": True} and uitkomst["eisen"] == {"1": True} and uitkomst["door"]

    # De cijfers van één instrument zijn die van een gewone run, en de score volgt de maat.
    begin, eind = JAAR
    voor_de_kluis = [koers for koers in veld.koersen if koers.tijd < eind]
    kalender = sorted({koers.tijd.date() for koers in voor_de_kluis if koers.tijd >= begin})
    assert uitkomst["dagen"] == len(kalender) == 261

    def los(koersen, naam):
        wereld = Wereld(koersen, kosten=GROEPSKOSTEN, sharia=veld.sharia, begin=begin, eind=eind - timedelta(seconds=1))
        return speel(wereld, G1.regel, {"instrument": naam, "dagen": 2}, apart_proces=False)

    g01 = [koers for koers in voor_de_kluis if koers.instrument == "g01"]
    run, cijfers = los(g01, "g01"), uitkomst["instrumenten"]["g01"]
    assert cijfers["rendement"] == pytest.approx(totaalrendement(run.verloop))
    assert cijfers["orders"] == len(run.uitvoeringen) and cijfers["dossier"] == run.stappen[-1]["dossier"]
    sloten = [koers.slot for koers in g01 if koers.tijd >= begin]
    beweeglijkheid = stdev(nu / vorige - 1 for vorige, nu in zip(sloten, sloten[1:]))
    standen = run.verloop
    belegd = fmean(stand.belegd for stand in standen[:-1])
    verschillen = [
        nu.waarde / vorige.waarde - 1 - belegd * (slot_nu / slot_vorige - 1)
        for vorige, nu, slot_vorige, slot_nu in zip(standen, standen[1:], sloten, sloten[1:])
    ]
    assert cijfers["belegd_per_dag"] == pytest.approx(belegd) and 0.3 < belegd < 0.7
    assert cijfers["beweeglijkheid_per_dag"] == pytest.approx(beweeglijkheid)
    assert cijfers["tijdkeuze_per_dag"] == pytest.approx(fmean(verschillen))
    assert cijfers["score"] == pytest.approx(fmean(verschillen) / beweeglijkheid)

    # De eerste toevalsversie, nagespeeld buiten de toets om: voor elk instrument dezelfde dagen gespiegeld.
    dagen = eisen._spiegeldagen("G1", 1, kalender)
    scores = []
    for naam in NAMEN:
        versie = eisen._gespiegeld([k for k in voor_de_kluis if k.instrument == naam], begin, eind, dagen)
        toets, _ = eisen._tijdkeuze(los(versie, naam).verloop, versie)
        scores.append(toets.gemiddeld / uitkomst["instrumenten"][naam]["beweeglijkheid_per_dag"])
    assert uitkomst["toeval"][0] == pytest.approx(fmean(scores))

    # Het oordeel over eis 1 staat in het logboek en telt voor het eigen instrument.
    oordeel = logboek.regels()[-1]["inhoud"]
    toelichting = (
        f"groepstoets, poging {nummer}: {uitkomst['orders']} trades op 12 andere instrumenten, nodig: minstens 100; "
        "0 van de 19 toevalsversies deden het minstens zo goed als de echte koersen, nodig: hooguit 0"
    )
    assert oordeel == {"hypothese": "G1", "eis": 1, "gehaald": True, "toelichting": toelichting, "poging": nummer}
    eigen = uitslag_ontwikkeling(G1, "eigen", logboek)
    assert eigen.gehaald and eigen.eisen[0].gehaald is True
    assert f"apart beoordeeld: {toelichting}" in eigen.eisen[0].uitleg

    # De uitkomst is definitief: dezelfde vraag geeft het antwoord uit het logboek, andere data wordt geweigerd.
    regels = logboek.regels()
    assert groepstoets(G1, veld, logboek) == uitslag == uitslag_groep(G1, logboek)
    for anders in (groepsveld(daling), replace(veld, startkapitaal=500.0)):
        with pytest.raises(ToetsGeweigerd, match=f"veranderd sinds poging {nummer}"):
            groepstoets(G1, anders, logboek)
    assert logboek.regels() == regels

    # Brak de run af tussen de uitkomst en het oordeel, dan komt het oordeel er bij de volgende aanroep alsnog bij.
    tekst = logboek.pad.read_text(encoding="utf-8").splitlines(keepends=True)
    logboek.pad.write_text("".join(tekst[:-1]), encoding="utf-8")
    assert uitslag_ontwikkeling(G1, "eigen", logboek).stand == "open"
    assert groepstoets(G1, veld, logboek) == uitslag and logboek.regels()[-1]["inhoud"] == oordeel

    # Nu eis 1 een oordeel heeft, kan de kluis open.
    assert kluistoets(G1, EIGEN, logboek, apart_proces=False)["eigen"].eisen[0].nummer == 6
    assert logboek.controleer() == []
    for regel in logboek.regels():
        json.dumps(regel, allow_nan=False)


def test_een_dalende_markt_is_geen_bewijs_ook_niet_met_voorsprong_op_vasthouden(wachtend, tmp_path, negentien):
    """Op een dalende markt zonder patroon wint de regel ruim van vasthouden, alleen door vaak contant te staan."""
    logboek = kopie(wachtend, tmp_path)
    uitslag = groepstoets(G1, groepsveld(daling), logboek, apart_proces=False)

    uitkomst = uitkomst_van(logboek, -1)
    assert uitkomst["voorsprong_gemiddeld"] > 0.2 and uitkomst["orders"] >= 100
    assert all(cijfers["vasthouden"] < 0 for cijfers in uitkomst["instrumenten"].values())
    assert uitkomst["minstens_zo_goed"] > uitkomst["hooguit"] == 0
    assert uitkomst["onderdelen"] == {"a": True, "b": False} and uitkomst["eisen"] == {"1": False}
    assert uitslag.stand == "gezakt" and uitslag.gezakt_op == [1]
    assert "komt niet uit het kiezen van de goede dagen" in uitslag.als_tekst()
    assert "zonder apart proces" in uitslag.als_tekst()

    eigen = uitslag_ontwikkeling(G1, "eigen", logboek)
    assert eigen.stand == "gezakt" and eigen.gezakt_op == [1]
    with pytest.raises(ToetsGeweigerd, match="de kluis blijft dicht"):
        kluistoets(G1, EIGEN, logboek, apart_proces=False)


def test_te_weinig_trades_op_de_groep_is_eis_1_gemist_zonder_de_richting_te_toetsen(wachtend, tmp_path, negentien):
    def recht(naam, zaad):  # elke dag een procent dezelfde kant op: de regel handelt hooguit één keer
        return trendpad(310, zaad, instrument=naam, begin=START, drift=0.01, beweging=0.001, fase=(400, 400))

    logboek = kopie(wachtend, tmp_path)
    uitslag = groepstoets(G1, groepsveld(recht), logboek, apart_proces=False)

    uitkomst = uitkomst_van(logboek, -1)
    assert uitkomst["orders"] <= 12 and uitkomst["onderdelen"] == {"a": False, "b": None}
    assert uitkomst["toeval"] == [] and uitkomst["beurten"] == 0 and uitkomst["minstens_zo_goed"] is None
    assert uitslag.gezakt_op == [1] and "de richting is niet meer getoetst" in uitslag.als_tekst()
    assert soorten(logboek)[-3:] == ["poging", "uitkomst", "oordeel"]


def test_de_groepstoets_begint_niet_als_er_vooraf_iets_niet_klopt(wachtend, tmp_path, negentien):
    logboek = kopie(wachtend, tmp_path)
    veld = groepsveld(golf)
    zonder_g12 = replace(veld, koersen=[koers for koers in veld.koersen if koers.instrument != "g12"])
    laat = groepsveld(lambda naam, zaad: golf(naam, zaad)[60:] if naam == "g03" else golf(naam, zaad))
    vlak = koersen_op(werkdagen(START, date(2017, 1, 6)), instrument="g05")
    stil = replace(veld, koersen=[koers for koers in veld.koersen if koers.instrument != "g05"] + vlak)
    wacht_twee_dagen, duurder = ShariaBewaker(set(NAMEN), afwikkel_koersen=2), GROEPSKOSTEN.maal(2)

    for match, poging in (
        ("wordt door de ontwikkeltoets zelf beoordeeld", lambda: groepstoets(K1, veld, logboek)),
        ("de koersen van g12 ontbreken", lambda: groepstoets(G1, zonder_g12, logboek)),
        ("de data van g03 dekt 2016-01-01 tot 2017-01-01 niet: de eerste", lambda: groepstoets(G1, laat, logboek)),
        ("de koers van g05 beweegt niet", lambda: groepstoets(G1, stil, logboek)),
        ("wijken nu af van die van eigen", lambda: groepstoets(G1, replace(veld, kosten=duurder), logboek)),
        ("wijken nu af van die van eigen", lambda: groepstoets(G1, replace(veld, sharia=wacht_twee_dagen), logboek)),
        ("wijken nu af van die van eigen", lambda: groepstoets(G1, replace(veld, uitvoerprijs="slot"), logboek)),
        ("laat g01 niet toe", lambda: groepstoets(G1, replace(veld, sharia=EIGEN.sharia), logboek)),
        ("is vastgelegd als groepstoets", lambda: leg_oordeel_vast(logboek, G1, 1, True, "met de hand")),
    ):
        with pytest.raises(ToetsGeweigerd, match=match):
            poging()
    assert logboek.regels() == Logboek(wachtend / "logboek.jsonl").regels()  # er is niets aangemeld

    # Zonder vastgelegde groep, met een andere maat, of vóór de ontwikkeltoets begint de groepstoets ook niet.
    for naam, keuze, match in (
        ("leeg", None, "moet in het logboek staan: eis 1"),
        ("met de hand", {"wijze": "met de hand, op twintig grondstoffen"}, "is niet als groepstoets vastgelegd"),
        ("andere maat", {**groepskeuze(G1, NAMEN, "kunstmatig"), "maat": ["iets anders"]}, "niet die van deze code"),
        ("te vroeg", groepskeuze(G1, NAMEN, "kunstmatig"), "komt na de ontwikkeltoets: maak die eerst af voor eigen"),
    ):
        (tmp_path / naam).mkdir()
        ander = boek(tmp_path / naam, G1)
        if keuze is not None:
            ander.leg_vast("G1", "eis 1", keuze)
        with pytest.raises(ToetsGeweigerd, match=match):
            groepstoets(G1, veld, ander, apart_proces=False)
        assert "poging" not in soorten(ander)


def test_de_groepstoets_vervalt_als_geen_eigen_instrument_de_rest_haalde(tmp_path, negentien):
    """Wie één eis mist, stopt: dan is er niets meer waarvoor de groep nog bewijs zou moeten leveren."""
    logboek = boek(tmp_path, G1)
    logboek.leg_vast("G1", "eis 1", groepskeuze(G1, NAMEN, "kunstmatig"))
    stijgend = toevalspad(570, 7, instrument="eigen", begin=START, beweging=0.01, drift=0.003)
    eigen = ontwikkeltoets(G1, "eigen", replace(EIGEN, koersen=stijgend), logboek, apart_proces=False)
    assert eigen.stand == "gezakt" and 1 not in eigen.gezakt_op

    with pytest.raises(ToetsGeweigerd, match="geen enkel instrument van G1 haalde de rest van de ontwikkeltoets"):
        groepstoets(G1, groepsveld(golf), logboek, apart_proces=False)
    assert soorten(logboek) == ["hypothese", "vastlegging", "poging", "uitkomst"]
    assert uitslag_groep(G1, logboek).stand == "niet getoetst"


def test_een_regel_die_tussen_runs_iets_onthoudt_krijgt_geen_uitkomst_en_herhalen_maakt_strenger(
    wachtend, tmp_path, negentien, monkeypatch
):
    """De toevalsversies spelen in één proces. Een regel die daar iets van run tot run meeneemt, valt door de mand
    doordat hij de echte koersen vóór of na die beurten anders naspeelt dan in de echte run."""
    lek, veld = replace(G1, regel="hulp:OnthoudtTussenRuns"), groepsveld(golf)

    # De regel telt hoe vaak hij in hetzelfde proces is opgestart en blijft na de tweede keer contant. De echte
    # runs hebben elk een eigen proces en merken niets; in het proces van de toets loopt het naspelen meteen stuk.
    monkeypatch.setattr(hulp, "_GESPEELD", [0])
    (tmp_path / "vroeg").mkdir()
    vroeg = kopie(wachtend, tmp_path / "vroeg")
    with pytest.raises(RuntimeError, match="de echte koersen van g01 vóór de toevalsversies anders na"):
        groepstoets(lek, veld, vroeg)
    assert soorten(vroeg)[-1] == "poging"  # aangemeld, en geen uitkomst

    # Het lek begint pas tijdens de toevalsversies: het naspelen vooraf klopt nog, dat achteraf niet meer.
    # (Tot en met het naspelen vooraf start de regel 48 keer op: 24 keer bij de controle vooraf, 12 echte runs
    # en 12 keer naspelen.)
    monkeypatch.setattr(hulp, "_GESPEELD", [0])
    monkeypatch.setattr(hulp.OnthoudtTussenRuns, "LEK_NA", 60)
    logboek = kopie(wachtend, tmp_path)
    with pytest.raises(RuntimeError, match="de echte koersen van g01 na de toevalsversies anders na"):
        groepstoets(lek, veld, logboek, apart_proces=False)
    assert soorten(logboek)[-1] == "poging" and uitslag_groep(G1, logboek).stand == "niet af"
    assert uitslag_ontwikkeling(G1, "eigen", logboek).stand == "open"
    with pytest.raises(ToetsGeweigerd, match="eis 1 van G1 heeft nog geen oordeel"):
        kluistoets(G1, EIGEN, logboek, apart_proces=False)

    # Opnieuw draaien kan alleen met de reden erbij, en maakt onderdeel b strenger: 5 procent gedeeld door twee
    # aanmeldingen is met negentien beurten niet meer te halen. Met 199 beurten mogen er dan nog 4 minstens zo
    # goed zijn.
    with pytest.raises(ToetsGeweigerd, match="heeft geen uitkomst"):
        groepstoets(G1, veld, logboek, apart_proces=False)
    reden = "de regel hield een teller bij tussen de runs; hersteld"
    uitslag = groepstoets(G1, veld, logboek, apart_proces=False, herhaling=reden)
    assert logboek.pogingen("G1")[-1]["inhoud"]["toelichting"] == reden
    uitkomst = uitkomst_van(logboek, -1)
    assert uitkomst["aangemeld"] == 2 and uitkomst["hooguit"] == -1 and uitkomst["beurten"] == 0
    assert uitkomst["onderdelen"] == {"a": True, "b": False}
    assert uitslag.gezakt_op == [1]
    assert "na 2 aanmeldingen is de drempel voor de richting niet meer te halen" in uitslag.als_tekst()
    # De herhaling van de groepstoets verandert niets meer aan eis 5 van het eigen instrument.
    assert uitkomst_van(logboek, 0)["drempel"] == G1.drempel
    assert uitslag_ontwikkeling(G1, "eigen", logboek).gezakt_op == [1]
