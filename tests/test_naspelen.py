"""Arena 4, naspelen: vier markten door elkaar, twee plafonds, afbreken en verdergaan, en de tegenstanders.

Alles op verzonnen koersen en met een nepmodel. Het naspelen na de kennisgrens draait per
deelnemer één keer, dus wat hier mis kan gaan moet hier aan het licht komen. Elke controle
krijgt ook een run voorgelegd waar met opzet iets aan veranderd is: een controle die nooit
kan falen, bewijst niets.
"""

import copy
import json
from dataclasses import replace
from datetime import date, datetime, timedelta
from types import MappingProxyType

import pytest

from duelhulp import EERSTE, LAATSTE, WEINIG, eurusd, nep, speel, vier_markten
from halal_ebt.gevoel import lat, naspelen, oefenen
from halal_ebt.gevoel.deelnemers import A1, A2, NASPELEN
from halal_ebt.gevoel.kostenteller import Kostenteller, Verbruik
from halal_ebt.gevoel.markten import POT, VOLGORDE, dag_van
from halal_ebt.gevoel.model import Antwoord, Antwoordenboek, Modelkamer, NepModel
from halal_ebt.kern import UTC, Besluit, Vraag, Waarneming, vaste_json
from halal_ebt.maatstaven import willekeurtoets
from halal_ebt.tijdmachine import speel as speel_run

POST = "A1-naspelen"
FORMULIER = "POSITIE: 50\nZEKERHEID: 60\nREDEN: Zo zie ik het.\nWEERLEGGING: Een lager slot."
NOVEMBER = datetime(2021, 11, 10, 16, 30, tzinfo=UTC)
DECEMBER = datetime(2021, 12, 1, 16, 30, tzinfo=UTC)


def vraag(nummer: int, lengte: int = 100) -> Vraag:
    """Een vraag met een dossier van precies ``lengte`` tekens. Elk nummer is een andere vraag."""
    return Vraag("opdracht", f"{nummer:04d}".ljust(lengte, "x"), 5)


def vast_antwoord(vraag, nummer):
    return FORMULIER


def met_plafond(deelnemer, *, maand=None, eenmalig=None):
    """Dezelfde deelnemer met een krapper plafond."""
    if maand is not None:
        deelnemer = replace(deelnemer, maandplafond=maand)
    if eenmalig is not None:
        deelnemer = replace(deelnemer, eenmalig=MappingProxyType({**deelnemer.eenmalig, NASPELEN: eenmalig}))
    return deelnemer


def gewijzigd(spel, stap=None, **velden):
    """Een kopie van een run, met andere velden of met één stap die een bewerking kreeg."""
    kopie = replace(spel, uitkomst=copy.deepcopy(spel.uitkomst), **velden)
    if stap is not None:
        nummer, bewerk = stap
        bewerk(kopie.uitkomst.stappen[nummer])
    return kopie


def getallen(inhoud) -> list[float]:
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


# ------------------------------------------------------- het kasboek met twee plafonds


def twee_plafonds(pad, maand=1.0, eenmalig=1.2) -> Kostenteller:
    return Kostenteller(pad, {"A1": maand, POST: eenmalig}, eenmalig=[POST], telt_mee={POST: "A1"})


def test_een_post_kan_onder_een_eenmalig_plafond_en_een_maandplafond_tegelijk_vallen(tmp_path):
    pad = tmp_path / "kasboek.jsonl"
    teller = twee_plafonds(pad)
    halve_dollar = Verbruik(uitvoer=1_000_000)  # Haiku: een halve dollar
    teller.boek(POST, A1.model, NOVEMBER, halve_dollar, "naspelen")

    # De boeking telt voor het eenmalige plafond van de arena en voor het maandplafond van de deelnemer.
    assert teller.uitgegeven(POST, NOVEMBER) == teller.uitgegeven("A1", NOVEMBER) == pytest.approx(0.5)
    assert teller.ruimte(POST, NOVEMBER) == pytest.approx(0.5)  # het maandplafond is de krapste
    assert teller.knelpunt(POST, NOVEMBER, 0.4) is None and teller.mag(POST, NOVEMBER, 0.4)
    assert teller.knelpunt(POST, NOVEMBER, 0.6) == "maand" and not teller.mag(POST, NOVEMBER, 0.6)
    # In december is de maand weer open, maar het eenmalige plafond telt door.
    assert teller.uitgegeven("A1", DECEMBER) == 0.0 and teller.uitgegeven(POST, DECEMBER) == pytest.approx(0.5)
    assert teller.ruimte(POST, DECEMBER) == pytest.approx(0.7)
    assert teller.knelpunt(POST, DECEMBER, 0.6) is None and teller.knelpunt(POST, DECEMBER, 0.8) == "eenmalig"

    # Wat de deelnemer zelf in die maand kost (live), telt voor zijn maandplafond en niet voor de arena.
    teller.boek("A1", A1.model, DECEMBER, halve_dollar, "live")
    assert teller.uitgegeven("A1", DECEMBER) == pytest.approx(0.5) and teller.uitgegeven(POST, DECEMBER) == pytest.approx(0.5)
    assert teller.knelpunt(POST, DECEMBER, 0.6) == "maand" and teller.knelpunt("A1", DECEMBER, 0.6) == "maand"
    assert teller.knelpunt("A1", DECEMBER, 0.4) is None

    # Een nieuwe teller op hetzelfde bestand telt hetzelfde.
    opnieuw = twee_plafonds(pad)
    for post in (POST, "A1"):
        for moment in (NOVEMBER, DECEMBER):
            assert opnieuw.uitgegeven(post, moment) == pytest.approx(teller.uitgegeven(post, moment))
    assert [json.loads(regel)["speler"] for regel in pad.read_text("utf-8").splitlines()] == [POST, "A1"]


def test_houden_beide_plafonds_een_uitgave_tegen_dan_geldt_het_maandplafond(tmp_path):
    teller = twee_plafonds(tmp_path / "kasboek.jsonl", maand=1.0, eenmalig=1.05)
    teller.boek(POST, A1.model, NOVEMBER, Verbruik(uitvoer=1_800_000), "naspelen")  # 0,90 dollar
    assert teller.knelpunt(POST, NOVEMBER, 0.2) == "maand"  # past onder geen van beide
    assert teller.knelpunt(POST, NOVEMBER, 0.12) == "maand"  # past alleen onder het eenmalige plafond
    assert teller.knelpunt(POST, DECEMBER, 0.2) == "eenmalig"  # de maand is weer open, de arena niet
    assert teller.knelpunt(POST, DECEMBER, 0.12) is None


def test_alleen_een_eenmalige_post_kan_meetellen_voor_een_maandplafond(tmp_path):
    pad = tmp_path / "kasboek.jsonl"
    with pytest.raises(ValueError, match="alleen een eenmalige post"):
        Kostenteller(pad, {"A1": 1.0, POST: 1.0}, telt_mee={POST: "A1"})
    with pytest.raises(ValueError, match="geen post met een maandplafond"):
        Kostenteller(pad, {"A1": 1.0, POST: 1.0}, eenmalig=[POST], telt_mee={POST: "A2"})
    with pytest.raises(ValueError, match="geen post met een maandplafond"):
        Kostenteller(pad, {"A1": 1.0, POST: 1.0}, eenmalig=[POST, "A1"], telt_mee={POST: "A1"})
    with pytest.raises(ValueError, match="geen plafond"):
        twee_plafonds(pad).knelpunt("vreemde", NOVEMBER, 0.1)
    pad.write_text('{"speler": 7, "tijd": "2021-11-10T16:30:00Z", "dollar": 0.1}\n', encoding="utf-8")
    with pytest.raises(ValueError, match="onleesbare post"):
        twee_plafonds(pad)


def test_een_kasboek_van_een_andere_arena_telt_mee_en_wordt_nooit_aangevuld(tmp_path):
    oud, eigen = tmp_path / "kasboek-naspelen-A1.jsonl", tmp_path / "kasboek-live-A1.jsonl"
    twee_plafonds(oud).boek(POST, A1.model, DECEMBER, Verbruik(uitvoer=1_000_000), "naspelen")  # een halve dollar
    voor = oud.read_bytes()

    def live(**keuzes) -> Kostenteller:
        return Kostenteller(eigen, {"A1": 1.0, POST: 1.2}, eenmalig=[POST], telt_mee={POST: "A1"}, **keuzes)

    teller = live(ook_lezen=[oud])
    # De nagespeelde besluiten van december tellen mee voor het maandplafond van december, en voor geen andere maand.
    assert teller.uitgegeven("A1", DECEMBER) == pytest.approx(0.5) and teller.uitgegeven("A1", NOVEMBER) == 0.0
    assert teller.knelpunt("A1", DECEMBER, 0.6) == "maand" and teller.knelpunt("A1", DECEMBER, 0.4) is None
    assert teller.knelpunt("A1", NOVEMBER, 0.6) is None
    assert teller.boek("A1", A1.model, DECEMBER, Verbruik(uitvoer=600_000), "live") == pytest.approx(0.3)
    assert teller.uitgegeven("A1", DECEMBER) == pytest.approx(0.8) and teller.knelpunt("A1", DECEMBER, 0.25) == "maand"
    # Er komt alleen iets bij in het eigen kasboek.
    assert oud.read_bytes() == voor and [json.loads(regel)["speler"] for regel in eigen.read_text("utf-8").splitlines()] == ["A1"]
    assert live(ook_lezen=[oud]).uitgegeven("A1", DECEMBER) == pytest.approx(0.8)

    # Zonder het andere kasboek telt alleen het eigene. Een kasboek dat er nog niet is, is leeg.
    assert live().uitgegeven("A1", DECEMBER) == pytest.approx(0.3)
    assert live(ook_lezen=[tmp_path / "bestaat-nog-niet.jsonl"]).uitgegeven("A1", DECEMBER) == pytest.approx(0.3)
    with pytest.raises(ValueError, match="het eigen kasboek hoeft niet ook nog eens gelezen te worden"):
        live(ook_lezen=[eigen])
    oud.write_text("geen post\n", encoding="utf-8")
    with pytest.raises(ValueError, match=r"kasboek-naspelen-A1\.jsonl, regel 1: onleesbare post"):
        live(ook_lezen=[oud])


# ------------------------------------------------------------------ de modelkamer


def kamer_met(tmp_path, maand, eenmalig, moment=NOVEMBER, max_uitvoer=300):
    teller = twee_plafonds(tmp_path / "kasboek.jsonl", maand, eenmalig)
    model = NepModel(A1.model, vast_antwoord)
    return Modelkamer(model, teller, POST, max_uitvoer=max_uitvoer, klok=lambda: moment), model


def test_de_modelkamer_zegt_welk_plafond_een_vraag_tegenhoudt_zonder_iets_te_vragen(tmp_path):
    ruim, _ = kamer_met(tmp_path / "ruim", 1.0, 1.0)
    hoogstens = ruim.hoogstens(vraag(1))
    assert hoogstens == pytest.approx(5 * ((len("opdracht") + 100 + 100) * 0.125 + 300 * 0.50) / 1_000_000)
    assert ruim.knelpunt(vraag(1)) is None

    kamer, model = kamer_met(tmp_path / "krap", 0.9 * hoogstens, 1.0)
    assert kamer.knelpunt(vraag(1)) == "maand" and model.gesteld == []
    verslag = kamer.beantwoord(vraag(1))
    assert verslag["plafond"] == "maand" and verslag["dollar"] == 0.0 and model.gesteld == []
    assert "het maandplafond houdt haar tegen" in verslag["melding"] and "er is niets gevraagd" in verslag["melding"]
    assert [antwoord["tekst"] for antwoord in verslag["antwoorden"]] == [None] * 5

    kamer, model = kamer_met(tmp_path / "op", 1.0, 0.9 * hoogstens)
    assert kamer.knelpunt(vraag(1)) == "eenmalig"
    verslag = kamer.beantwoord(vraag(1))
    assert verslag["plafond"] == "eenmalig" and "het eenmalige plafond houdt haar tegen" in verslag["melding"]

    # Een vraag die het loket zelf tegenhoudt: hetzelfde verslag, met de reden van het loket.
    verslag = ruim.niet_gevraagd(vraag(2), "het naspelen staat stil", "eenmalig")
    assert verslag["melding"] == "het naspelen staat stil" and verslag["plafond"] == "eenmalig" and verslag["dollar"] == 0.0
    assert verslag["vraag"]["afdruk"] == vraag(2).afdruk() and len(verslag["antwoorden"]) == 5
    assert verslag["tijd"] == "2021-11-10T16:30:00Z" and verslag["hoogstens_dollar"] == pytest.approx(hoogstens)


def test_het_antwoordenboek_weet_of_het_een_vraag_kent_zonder_iets_te_vragen(tmp_path):
    kamer, model = kamer_met(tmp_path, 1.0, 1.0)
    boek = Antwoordenboek(tmp_path / "boek.jsonl", kamer)
    assert not boek.kent(vraag(1)) and model.gesteld == [] and boek.uit_het_boek == 0
    boek.beantwoord(vraag(1))
    assert boek.kent(vraag(1)) and not boek.kent(vraag(2)) and len(model.gesteld) == 1 and boek.uit_het_boek == 0
    # Een andere post of een ander maximum aan uitvoer is een andere vraag.
    anders, _ = kamer_met(tmp_path, 1.0, 1.0, max_uitvoer=400)
    assert not Antwoordenboek(tmp_path / "boek.jsonl", anders).kent(vraag(1))


# ------------------------------------------------------------------------ het loket


class Klok:
    """Staat in voor de wereld die aan de beurt is: het loket leest er alleen de tijd van."""

    def __init__(self, nu: datetime):
        self.nu = nu


def prijs(tmp_path, een_vraag: Vraag) -> tuple[float, float]:
    """Wat een vraag hoogstens kan kosten, en wat ze bij het nepmodel echt kost."""
    kamer, _ = kamer_met(tmp_path / "prijs" / een_vraag.dossier[:4], 100.0, 100.0)
    return kamer.hoogstens(een_vraag), kamer.beantwoord(een_vraag)["dollar"]


def loket_met(tmp_path, maand=1.0, eenmalig=1.0, model=None, **keuzes) -> naspelen.Loket:
    teller = twee_plafonds(tmp_path / "kasboek.jsonl", maand, eenmalig)
    model = model if model is not None else NepModel(A1.model, vast_antwoord)
    return naspelen.Loket(model, teller, POST, tmp_path / "boek.jsonl", max_uitvoer=300, **keuzes)


def test_het_loket_boekt_op_de_dag_van_de_markt_die_aan_de_beurt_is(tmp_path):
    loket = loket_met(tmp_path)
    with pytest.raises(RuntimeError, match="weet niet welke markt aan de beurt is"):
        loket.beantwoord(vraag(1))
    loket.aan_de_beurt("goud", Klok(datetime(2021, 11, 30, 16, 30, tzinfo=UTC)))
    assert loket.beantwoord(vraag(1))["tijd"] == "2021-11-30T16:29:59Z"
    # De dagkaars van 30 november sluit op 1 december om middernacht: het besluit hoort bij november.
    loket.aan_de_beurt("bitcoin", Klok(datetime(2021, 12, 1, tzinfo=UTC)))
    assert loket.beantwoord(vraag(2))["tijd"] == "2021-11-30T23:59:59Z"
    loket.aan_de_beurt("bitcoin", Klok(datetime(2021, 12, 2, tzinfo=UTC)))
    loket.beantwoord(vraag(3))
    assert loket.gesteld == {"goud": 1, "bitcoin": 2} and loket.uit_het_boek == {}
    posten = [json.loads(regel) for regel in (tmp_path / "kasboek.jsonl").read_text("utf-8").splitlines()]
    assert [post["tijd"][:7] for post in posten] == ["2021-11"] * 10 + ["2021-12"] * 5
    assert loket.kamer.teller.uitgegeven("A1", NOVEMBER) == pytest.approx(sum(post["dollar"] for post in posten[:10]))

    with pytest.raises(ValueError, match="minuten"):
        loket_met(tmp_path / "a", minuten=0)
    with pytest.raises(ValueError, match="max_vragen"):
        loket_met(tmp_path / "b", max_vragen=-1)


def test_het_eenmalige_plafond_zet_het_loket_stil_maar_alleen_als_de_maand_nog_open_is(tmp_path):
    lang, kort = vraag(0), vraag(99, lengte=10)
    (hoogstens, kosten), (hoogstens_kort, _) = prijs(tmp_path, lang), prijs(tmp_path, kort)
    assert hoogstens_kort < 0.95 * hoogstens < hoogstens

    # Na drie vragen past er onder geen van beide plafonds nog een lange vraag bij.
    plafonds = {"maand": 3 * kosten + 0.9 * hoogstens, "eenmalig": 3 * kosten + 0.95 * hoogstens}

    def loop(map_, **keuzes):
        loket = loket_met(map_, **plafonds, **keuzes)
        verslagen = []
        loket.aan_de_beurt("goud", Klok(NOVEMBER))
        verslagen += [loket.beantwoord(vraag(nummer)) for nummer in (1, 2, 3, 4)]
        loket.aan_de_beurt("zilver", Klok(NOVEMBER + timedelta(days=1)))
        verslagen.append(loket.beantwoord(vraag(5)))
        na_november = loket.gestopt
        loket.aan_de_beurt("goud", Klok(DECEMBER))
        verslagen.append(loket.beantwoord(vraag(6)))
        loket.aan_de_beurt("bitcoin", Klok(DECEMBER + timedelta(hours=8)))
        verslagen.append(loket.beantwoord(kort))  # zou onder het eenmalige plafond nog passen
        loket.aan_de_beurt("goud", Klok(DECEMBER + timedelta(days=40)))
        verslagen.append(loket.beantwoord(vraag(7)))  # een nieuwe maand maakt het niet anders
        return loket, verslagen, na_november

    loket, verslagen, na_november = loop(tmp_path)
    assert [verslag.get("plafond") for verslag in verslagen] == [None, None, None, "maand", "maand", "eenmalig", "eenmalig", "eenmalig"]
    # In november hielden beide plafonds de vraag tegen. Dan geldt het maandplafond en staat het naspelen nog niet stil.
    assert na_november is None
    assert loket.gestopt == {"dag": "2021-12-01", "markt": "goud"}
    for verslag in verslagen[5:]:
        assert "raakte op 2021-12-01 op (bij goud)" in verslag["melding"] and "de positie blijft staan" in verslag["melding"]
        assert verslag["dollar"] == 0.0 and all(antwoord["tekst"] is None for antwoord in verslag["antwoorden"])
    assert loket.gesteld == {"goud": 3} and len(loket.boek) == 3
    assert len((tmp_path / "kasboek.jsonl").read_text("utf-8").splitlines()) == 15

    # Een volgende run kent het hele kasboek al, en komt toch op dezelfde dag tot stilstand zonder iets te vragen.
    opnieuw, weer, na_november = loop(tmp_path)
    assert [verslag.get("plafond") for verslag in weer] == [verslag.get("plafond") for verslag in verslagen]
    assert na_november is None and opnieuw.gestopt == loket.gestopt
    assert opnieuw.gesteld == {} and opnieuw.uit_het_boek == {"goud": 3}
    assert len((tmp_path / "kasboek.jsonl").read_text("utf-8").splitlines()) == 15

    # Staat er een vraag in het boek van na de dag van stilstand, dan horen het kasboek en het boek niet bij elkaar.
    with pytest.raises(RuntimeError, match="horen niet bij elkaar"):
        opnieuw.beantwoord(vraag(1))


class Wankel:
    """Een model waarbij de API bij sommige vragen een deel van de herhalingen niet beantwoordt."""

    naam = A1.model

    def __init__(self, zonder=(), tekst=FORMULIER):
        self.zonder, self.tekst, self.gesteld = list(zonder), tekst, 0

    def prompt_tokens(self, een_vraag) -> int:
        return 100

    def stel(self, een_vraag, max_uitvoer):
        zonder = self.zonder[self.gesteld] if self.gesteld < len(self.zonder) else 0
        self.gesteld += 1
        goed = Antwoord(self.tekst, Verbruik(invoer=100, uitvoer=50))
        geen = Antwoord(None, Verbruik(), "geen antwoord: RateLimitError (429)")
        return [geen] * zonder + [goed] * (een_vraag.herhalingen - zonder)


def test_hapert_de_api_een_paar_vragen_achter_elkaar_dan_stopt_de_run_voor_de_volgende_vraag(tmp_path):
    # Twee haperende vragen, dan een die net lukt (drie antwoorden van de vijf), dan drie haperende op rij.
    model = Wankel(zonder=[0, 3, 5, 2, 3, 4, 5])
    loket = loket_met(tmp_path, model=model)
    loket.aan_de_beurt("goud", Klok(NOVEMBER))
    verslagen = [loket.beantwoord(vraag(nummer)) for nummer in range(7)]
    assert [naspelen.haperde(verslag) for verslag in verslagen] == [False, True, True, False, True, True, True]
    with pytest.raises(naspelen.Onderbroken, match="3 vragen achter elkaar kregen te weinig antwoorden van de API") as gestopt:
        loket.beantwoord(vraag(7))
    assert not gestopt.value.tijd_om and "geen antwoord: RateLimitError (429)" in str(gestopt.value)
    assert model.gesteld == 7 and len(loket.boek) == 7  # de achtste vraag is niet gesteld en dus niet kwijt

    # Later opnieuw draaien: wat gesteld is komt uit het boek, ook de vragen zonder antwoord. De run gaat verder.
    later = loket_met(tmp_path, model=model)
    later.aan_de_beurt("goud", Klok(NOVEMBER))
    assert [later.beantwoord(vraag(nummer))["antwoorden"][0]["tekst"] for nummer in range(8)] == [FORMULIER, None, None, None, None, None, None, FORMULIER]
    assert model.gesteld == 8 and later.uit_het_boek == {"goud": 7} and later.gesteld == {"goud": 1}


def test_een_model_dat_antwoordt_maar_het_formulier_niet_invult_is_geen_storing(tmp_path):
    model = Wankel(tekst="Ik weet het niet.")
    loket = loket_met(tmp_path, model=model)
    loket.aan_de_beurt("goud", Klok(NOVEMBER))
    for nummer in range(10):
        assert not naspelen.haperde(loket.beantwoord(vraag(nummer)))
    assert model.gesteld == 10
    # Een weigering van het model is een antwoord van de API zonder tekst, en ook geen storing.
    geweigerd = {"antwoorden": [{"tekst": None, "opmerking": "geweigerd"}] * 5}
    plat = {"antwoorden": [{"tekst": None, "opmerking": "geen antwoord: APIConnectionError; verbruik onbekend"}] * 3 + [{"tekst": "x", "opmerking": ""}] * 2}
    assert not naspelen.haperde(geweigerd) and naspelen.haperde(plat)


def test_is_de_tijd_om_dan_komt_er_geen_nieuwe_vraag_en_gaat_een_volgende_run_verder(tmp_path):
    seconden = [0.0]
    loket = loket_met(tmp_path, minuten=2, klok=lambda: seconden[0])
    loket.aan_de_beurt("goud", Klok(NOVEMBER))
    loket.beantwoord(vraag(1))
    seconden[0] = 119.0
    loket.beantwoord(vraag(2))
    seconden[0] = 120.0
    with pytest.raises(naspelen.Onderbroken, match="de tijd voor deze run is om \\(2 minuten\\)") as gestopt:
        loket.beantwoord(vraag(3))
    assert gestopt.value.tijd_om and str(gestopt.value).startswith(naspelen.TIJD_OM)
    assert loket.beantwoord(vraag(1))["uit_het_boek"]  # wat al in het boek staat, komt er nog gewoon uit
    assert loket.gesteld == {"goud": 2} and loket.uit_het_boek == {"goud": 1}

    verder = loket_met(tmp_path)
    verder.aan_de_beurt("goud", Klok(NOVEMBER))
    assert all(not verder.beantwoord(vraag(nummer))["melding"] for nummer in (1, 2, 3))
    assert verder.uit_het_boek == {"goud": 2} and verder.gesteld == {"goud": 1}


def test_een_run_kan_na_een_vast_aantal_vragen_stoppen_of_alleen_narekenen(tmp_path):
    loket = loket_met(tmp_path, max_vragen=2)
    loket.aan_de_beurt("zilver", Klok(NOVEMBER))
    loket.beantwoord(vraag(1))
    loket.beantwoord(vraag(2))
    with pytest.raises(naspelen.Onderbroken, match="gestopt na 2 nieuwe vragen") as gestopt:
        loket.beantwoord(vraag(3))
    assert not gestopt.value.tijd_om

    model = Wankel()
    rekent_na = loket_met(tmp_path, model=model, mag_vragen=False)
    rekent_na.aan_de_beurt("zilver", Klok(NOVEMBER))
    assert rekent_na.beantwoord(vraag(2))["uit_het_boek"]
    with pytest.raises(naspelen.Onderbroken, match="het antwoordenboek is niet af: de vraag van 2021-11-10 voor zilver"):
        rekent_na.beantwoord(vraag(3))
    assert model.gesteld == 0


class Stekker:
    """Een model waarbij de run bij een bepaalde vraag ophoudt: hard (de stroom valt uit) of met een gewone fout."""

    naam = A1.model

    def __init__(self, bij: int, fout: BaseException):
        self.bij, self.fout, self.gesteld = bij, fout, 0
        self._echt = NepModel(A1.model, vast_antwoord)

    def prompt_tokens(self, een_vraag) -> int:
        return self._echt.prompt_tokens(een_vraag)

    def stel(self, een_vraag, max_uitvoer):
        self.gesteld += 1
        if self.gesteld == self.bij:
            raise self.fout
        return self._echt.stel(een_vraag, max_uitvoer)


def regels_in(pad) -> int:
    return len(pad.read_text("utf-8").splitlines()) if pad.exists() else 0


def test_breekt_een_run_hard_af_tijdens_een_vraag_dan_is_ze_gesteld_en_kost_ze_het_hoogste_bedrag(tmp_path):
    merkteken, kasboek, boek = tmp_path / "boek.jsonl.onderweg", tmp_path / "kasboek.jsonl", tmp_path / "boek.jsonl"
    loket = loket_met(tmp_path, model=Stekker(3, KeyboardInterrupt()))
    loket.aan_de_beurt("goud", Klok(NOVEMBER))
    loket.beantwoord(vraag(1))
    loket.beantwoord(vraag(2))
    assert not merkteken.exists()  # een vraag die beantwoord is, laat niets achter
    loket.aan_de_beurt("zilver", Klok(NOVEMBER + timedelta(days=1)))
    with pytest.raises(KeyboardInterrupt):
        loket.beantwoord(vraag(3))
    achtergelaten = json.loads(merkteken.read_text("utf-8"))
    assert achtergelaten == {
        "afdruk": vraag(3).afdruk(),
        "markt": "zilver",
        "dag": "2021-11-11",
        "hoogstens_dollar": loket.kamer.hoogstens(vraag(3)),
    }
    assert regels_in(kasboek) == 10 and regels_in(boek) == 2  # van de afgebroken vraag is niets geboekt en niets bewaard

    # Wie alleen narekent, ziet dat het boek niet af is en raakt niets aan.
    rekent_na = loket_met(tmp_path, model=Wankel(), mag_vragen=False)
    rekent_na.aan_de_beurt("zilver", Klok(NOVEMBER + timedelta(days=1)))
    with pytest.raises(naspelen.Onderbroken, match="het antwoordenboek is niet af"):
        rekent_na.beantwoord(vraag(3))
    assert json.loads(merkteken.read_text("utf-8")) == achtergelaten and regels_in(kasboek) == 10 and regels_in(boek) == 2

    # De volgende run stelt de vraag niet opnieuw: geen antwoord, en het hoogste bedrag in het kasboek.
    model, gemeld = Stekker(0, KeyboardInterrupt()), []  # hetzelfde model, nu zonder uitval
    verder = loket_met(tmp_path, model=model, max_vragen=1, meld=gemeld.append)
    verder.aan_de_beurt("goud", Klok(NOVEMBER))
    assert verder.beantwoord(vraag(1))["uit_het_boek"] and verder.beantwoord(vraag(2))["uit_het_boek"]
    verder.aan_de_beurt("zilver", Klok(NOVEMBER + timedelta(days=1)))
    verslag = verder.beantwoord(vraag(3))
    assert model.gesteld == 0 and not verslag["melding"] and naspelen.haperde(verslag)
    assert [antwoord["tekst"] for antwoord in verslag["antwoorden"]] == [None] * 5
    assert {antwoord["opmerking"] for antwoord in verslag["antwoorden"]} == {naspelen.AFGEBROKEN}
    assert naspelen.AFGEBROKEN.startswith("geen antwoord") and "bovengrens geboekt" in naspelen.AFGEBROKEN
    assert verslag["dollar"] == pytest.approx(achtergelaten["hoogstens_dollar"], rel=1e-12)
    assert verslag["tijd"] == "2021-11-11T16:29:59Z"  # geboekt op de dag van het besluit, niet op de dag van de nieuwe run
    assert verder.afgehandeld == {"dag": "2021-11-11", "markt": "zilver", "dollar": verslag["dollar"]}
    assert gemeld == [
        "een eerdere run brak af tijdens de vraag van 2021-11-11 voor zilver: ze telt als geen antwoord en het "
        "hoogste bedrag is geboekt"
    ]
    assert not merkteken.exists() and regels_in(kasboek) == 15 and regels_in(boek) == 3
    assert verder.gesteld == {} and verder.uit_het_boek == {"goud": 2}
    # De afgebroken vraag kost geen nieuwe vraag: na haar mag de run er nog één stellen, en dan stopt hij.
    assert verder.beantwoord(vraag(4))["antwoorden"][0]["tekst"] == FORMULIER and model.gesteld == 1
    with pytest.raises(naspelen.Onderbroken, match="gestopt na 1 nieuwe vragen"):
        verder.beantwoord(vraag(5))

    # Daarna staat ze in het boek zoals elke andere vraag, en komt er bij een volgende run hetzelfde uit.
    later = loket_met(tmp_path, model=model)
    later.aan_de_beurt("zilver", Klok(NOVEMBER + timedelta(days=1)))
    weer = later.beantwoord(vraag(3))
    assert weer.pop("uit_het_boek") and weer == verslag and later.afgehandeld is None
    assert model.gesteld == 1 and regels_in(kasboek) == 20


def test_een_gewone_fout_tijdens_een_vraag_laat_geen_merkteken_achter(tmp_path):
    """Een verkeerde sleutel stopt de run. De API nam de vraag niet aan: na het herstel wordt ze alsnog gesteld."""
    merkteken = tmp_path / "boek.jsonl.onderweg"
    loket = loket_met(tmp_path, model=Stekker(2, PermissionError("verkeerde sleutel")))
    loket.aan_de_beurt("goud", Klok(NOVEMBER))
    loket.beantwoord(vraag(1))
    with pytest.raises(PermissionError, match="verkeerde sleutel"):
        loket.beantwoord(vraag(2))
    assert not merkteken.exists() and regels_in(tmp_path / "kasboek.jsonl") == 5

    hersteld = loket_met(tmp_path)
    hersteld.aan_de_beurt("goud", Klok(NOVEMBER))
    assert hersteld.beantwoord(vraag(1))["uit_het_boek"]
    assert hersteld.beantwoord(vraag(2))["antwoorden"][0]["tekst"] == FORMULIER
    assert hersteld.afgehandeld is None and hersteld.gesteld == {"goud": 1}


def test_een_merkteken_dat_niet_bij_de_run_past_valt_op(tmp_path):
    merkteken = tmp_path / "boek.jsonl.onderweg"
    loket = loket_met(tmp_path, model=Stekker(2, SystemExit()))
    loket.aan_de_beurt("goud", Klok(NOVEMBER))
    loket.beantwoord(vraag(1))
    with pytest.raises(SystemExit):
        loket.beantwoord(vraag(2))
    achtergelaten = merkteken.read_bytes()

    # Komt de volgende run eerst bij een andere nieuwe vraag, dan horen de bestanden niet bij elkaar.
    anders = loket_met(tmp_path)
    anders.aan_de_beurt("goud", Klok(NOVEMBER))
    with pytest.raises(RuntimeError, match="brak af tijdens de vraag van 2021-11-10 voor goud.*horen niet bij elkaar"):
        anders.beantwoord(vraag(7))
    assert merkteken.read_bytes() == achtergelaten and regels_in(tmp_path / "boek.jsonl") == 1

    # Haalde het antwoord het boek nog voordat de run afbrak, dan is er niets afgebroken en gaat het merkteken weg.
    gewoon = loket_met(tmp_path / "gewoon")
    gewoon.aan_de_beurt("goud", Klok(NOVEMBER))
    gewoon.beantwoord(vraag(1))
    (tmp_path / "gewoon" / "boek.jsonl.onderweg").write_bytes(
        vaste_json({"afdruk": vraag(1).afdruk(), "markt": "goud", "dag": "2021-11-10", "hoogstens_dollar": 1.0}) + b"\n"
    )
    rekent_na = loket_met(tmp_path / "gewoon", mag_vragen=False)
    rekent_na.aan_de_beurt("goud", Klok(NOVEMBER))
    assert rekent_na.beantwoord(vraag(1))["uit_het_boek"]
    assert (tmp_path / "gewoon" / "boek.jsonl.onderweg").exists()  # wie alleen narekent, ruimt niets op
    opnieuw = loket_met(tmp_path / "gewoon")
    opnieuw.aan_de_beurt("goud", Klok(NOVEMBER))
    assert opnieuw.beantwoord(vraag(1))["uit_het_boek"] and opnieuw.afgehandeld is None
    assert not (tmp_path / "gewoon" / "boek.jsonl.onderweg").exists()
    assert not opnieuw.beantwoord(vraag(2))["melding"] and regels_in(tmp_path / "gewoon" / "kasboek.jsonl") == 10

    # Een merkteken dat niet te lezen is, stopt de run voordat hij begint.
    merkteken.write_text("half geschr", "utf-8")
    with pytest.raises(ValueError, match="onleesbaar merkteken"):
        loket_met(tmp_path)


def test_de_voortgang_noemt_alleen_het_aantal_vragen_en_de_dag(tmp_path, monkeypatch):
    monkeypatch.setattr(naspelen, "VOORTGANG", 3)
    regels = []
    loket = loket_met(tmp_path, meld=regels.append)
    for nummer in range(7):
        loket.aan_de_beurt("goud", Klok(NOVEMBER + timedelta(days=nummer)))
        loket.beantwoord(vraag(nummer))
    loket.beantwoord(vraag(0))  # uit het boek: telt niet als nieuwe vraag
    assert regels == [
        "3 nieuwe vragen gesteld; het naspelen is bij 2021-11-12",
        "6 nieuwe vragen gesteld; het naspelen is bij 2021-11-15",
    ]


# ------------------------------------------------------------ vier markten naspelen


@pytest.fixture(scope="module")
def eerlijk(tmp_path_factory):
    """Eén eerlijke run van A1 over de vier markten, voor de tests die er daarna iets aan veranderen."""
    return speel(A1, tmp_path_factory.mktemp("eerlijk"))


def vragen_in_het_kasboek(nagespeeld) -> list[tuple[str, str]]:
    """Per vraag in de volgorde van het kasboek: het moment van de stap en de markt."""
    bij_afdruk = {
        stap["model"]["vraag"]["afdruk"][:16]: (stap["nu"], spel.markt.naam)
        for spel in nagespeeld.spellen
        for stap in spel.uitkomst.stappen
        if oefenen.is_gevraagd(stap)
    }
    posten = oefenen.posten_van(nagespeeld.kasboek, nagespeeld.post)
    return [bij_afdruk[post["waarvoor"].split()[1].rstrip(",")] for post in posten if ", herhaling 1 van" in post["waarvoor"]]


def test_de_vier_markten_lopen_door_elkaar_in_de_volgorde_van_de_klok(eerlijk):
    assert [spel.markt.naam for spel in eerlijk.spellen] == list(VOLGORDE)
    assert [len(spel.koersen) for spel in eerlijk.spellen] == [33, 33, 45, 45]
    for spel in eerlijk.spellen:
        assert spel.gesteld == len(spel.koersen) == len(spel.uitkomst.stappen) and spel.uit_het_boek == 0
        assert spel.uitkomst.startkapitaal == POT == 250.0 and len(spel.uitkomst.uitvoeringen) >= 5
    volgorde = vragen_in_het_kasboek(eerlijk)
    assert len(volgorde) == 156
    assert volgorde == sorted(volgorde, key=lambda rij: (rij[0], VOLGORDE.index(rij[1])))
    # Maandag 1 november: eerst de metalen aan hun slot, dan de dagkaarsen van de munten, die om middernacht sluiten.
    assert volgorde[:6] == [
        ("2021-11-01T16:30:00Z", "goud"),
        ("2021-11-01T16:30:00Z", "zilver"),
        ("2021-11-02T00:00:00Z", "bitcoin"),
        ("2021-11-02T00:00:00Z", "ether"),
        ("2021-11-02T16:30:00Z", "goud"),
        ("2021-11-02T16:30:00Z", "zilver"),
    ]
    # In het weekend lopen alleen de munten.
    zaterdag = [markt for nu, markt in volgorde if nu == "2021-11-07T00:00:00Z"]
    assert zaterdag == ["bitcoin", "ether"] and not any(nu.startswith("2021-11-06T16") for nu, _ in volgorde)


def test_een_kasboek_en_een_antwoordenboek_voor_de_vier_markten_samen(eerlijk):
    uit = eerlijk.kasboek.parent
    assert sorted(pad.name for pad in uit.iterdir()) == [
        "boek-naspelen-A1.jsonl",
        "kasboek-naspelen-A1.jsonl",
        "run-naspelen-A1-bitcoin.jsonl",
        "run-naspelen-A1-ether.jsonl",
        "run-naspelen-A1-goud.jsonl",
        "run-naspelen-A1-zilver.jsonl",
    ]
    assert naspelen.paden(uit, "naspelen", "A1") == {
        "kasboek": eerlijk.kasboek,
        "boek": eerlijk.boek,
        "verslag": uit / "naspelen-A1.json",
    }
    assert (eerlijk.post, eerlijk.arena, eerlijk.gestopt) == ("A1-naspelen", "naspelen", None)
    posten = [json.loads(regel) for regel in eerlijk.kasboek.read_text("utf-8").splitlines()]
    assert len(posten) == 5 * 156 and {post["speler"] for post in posten} == {"A1-naspelen"}
    # De kosten vallen in de nagespeelde maanden. De dagkaars van 30 november hoort bij november, die van 15 december bij december.
    assert {post["tijd"][:7] for post in posten} == {"2021-11", "2021-12"}
    assert posten[0]["tijd"] == "2021-11-01T16:29:59Z" and posten[-1]["tijd"] == "2021-12-15T23:59:59Z"
    assert sum(post["tijd"] == "2021-11-30T23:59:59Z" for post in posten) == 10
    assert len(eerlijk.boek.read_text("utf-8").splitlines()) == 156
    # Het logbestand van een markt: één kop, en per handelsdag de vraag, het besluit en het oordeel.
    soorten = [json.loads(regel)["soort"] for regel in (uit / "run-naspelen-A1-goud.jsonl").read_text("utf-8").splitlines()]
    assert soorten == ["kop"] + ["model", "besluit", "oordeel"] * 33


def test_de_eerlijke_run_komt_door_elke_controle(eerlijk):
    controles, kosten = naspelen.controles(eerlijk)
    assert list(controles) == [
        "elke_handelsdag_een_vraag_of_een_plafond",
        "dossier_is_wat_op_die_dag_bekend_was",
        "besluit_volgt_uit_de_vijf_antwoorden",
        "bewakers_en_uitvoering",
        "plafonds_houden_tegen_wat_ze_moeten_tegenhouden",
        "kasboek_klopt_en_blijft_onder_beide_plafonds",
        "tegenstanders_op_dezelfde_dagen_en_dezelfde_voorstellen_geven_dezelfde_orders",
    ]
    assert all(controle == {"klopt": True, "aantal_problemen": 0, "problemen": []} for controle in controles.values())
    assert kosten["posten"] == 780 and kosten["eenmalig_plafond_op"] is None
    assert kosten["maandplafond_dollar"] == A1.maandplafond and kosten["eenmalig_plafond_dollar"] == A1.eenmalig[NASPELEN]
    assert 0 < kosten["duurste_maand_dollar"] < kosten["dollar"] < 0.25
    assert kosten["euro"] == pytest.approx(kosten["dollar"] / 1.10)  # de verzonnen wisselkoers is 1,10 dollar per euro


def test_het_verslag_noemt_aantallen_kosten_controles_en_alleen_verschillen(eerlijk):
    verslag = naspelen.verslag_van(eerlijk)
    assert set(verslag) == {
        "arena", "deelnemer", "model", "eerste", "laatste", "markten", "kosten", "controles", "klopt",
        "willekeurige_handelaren", "lat", "afdruk", "samenvatting",
    }  # fmt: skip
    assert verslag["klopt"] and (verslag["arena"], verslag["deelnemer"], verslag["model"]) == ("naspelen", "A1", A1.model)
    assert verslag["eerste"] == "2021-11-01" and verslag["laatste"] == {markt: "2021-12-15" for markt in VOLGORDE}
    assert verslag["afdruk"] == naspelen.afdruk(eerlijk.spellen) and verslag["willekeurige_handelaren"] == WEINIG
    goud, munt = verslag["markten"]["goud"], verslag["markten"]["bitcoin"]
    assert goud["handelsdagen"] == goud["vragen"] == 33 and munt["handelsdagen"] == munt["vragen"] == 45
    for cijfers in verslag["markten"].values():
        assert cijfers["niet_gevraagd_door_het_maandplafond"] == cijfers["niet_gevraagd_na_het_eenmalige_plafond"] == 0
        assert cijfers["antwoorden"] == 5 * cijfers["vragen"] and 0 < cijfers["orders"] <= cijfers["voorstellen"]
    uitslag = verslag["lat"]
    assert uitslag["stukken"] == ["naspelen"] and uitslag["dagen"] == 45 and uitslag["oordeel"] == lat.GEEN_OORDEEL
    assert uitslag["punten"]["6_honderd_besluiten_per_markt"]["besluiten_per_markt"] == {"goud": 33, "zilver": 33, "bitcoin": 45, "ether": 45}
    assert uitslag["erbij"]["modelkosten_euro"] == pytest.approx(verslag["kosten"]["euro"])
    assert uitslag["erbij"]["orders"] == sum(cijfers["orders"] for cijfers in verslag["markten"].values())
    assert json.loads(json.dumps(verslag, allow_nan=False)) == json.loads(vaste_json(verslag))  # geen getal dat geen getal is

    # Geen eindbedrag van wie dan ook: niet per markt en niet samen. Die zouden laten zien hoe de koersen liepen.
    eindbedragen = []
    for spel, tegen in zip(eerlijk.spellen, eerlijk.tegen):
        for uitkomst in (spel.uitkomst, tegen.vasthouden, tegen.spoor_b, tegen.speler_dubbel, tegen.vasthouden_dubbel):
            eindbedragen += [uitkomst.eindwaarde, lat.resultaat(uitkomst)]
    per_speler = [sum(eindbedragen[plek::10]) for plek in range(10)]
    # Een regel van spoor B die in zo'n korte periode niet instapt, houdt precies zijn potje: dat getal zegt niets.
    veelzeggend = [bedrag for bedrag in eindbedragen + per_speler if abs(bedrag) > 0.01 and abs(bedrag - POT) > 0.01]
    assert len(veelzeggend) >= 40
    aanwezig = getallen(verslag)
    for bedrag in veelzeggend:
        assert not any(abs(getal - bedrag) < 1e-6 for getal in aanwezig), bedrag
    assert not sleutels(verslag) & {"waarde", "eindwaarde", "rendement", "verloop", "kas", "stuks", "belegd", "prijs", "sloten", "stappen"}
    for regel in eerlijk.spellen[0].koersen[:3]:
        assert f"{regel.slot:.3f}".replace(".", ",") not in verslag["samenvatting"]

    tekst = verslag["samenvatting"]
    assert tekst.startswith("Naspelen van A1 (claude-haiku-5-5), 2021-11-01 tot en met 2021-12-15:")
    assert "    goud: 33 handelsdagen, 33 vragen, 165 antwoorden" in tekst and "KLOPT NIET" not in tekst
    assert "het eenmalige plafond is 4,00" in tekst and "(maandplafond 2,16)" in tekst
    assert f"LET OP: gespeeld met {WEINIG} willekeurige handelaren per markt en niet met 200" in tekst
    for begin in ("1. A1 min vasthouden:", "2. A1 min spoor B:", "3. voorsprong op spoor B per dag:", "4. bij dubbele handelskosten", "5. de vijf herhalingen eens bij", "6. besluiten per markt: goud 33, zilver 33, bitcoin 45, ether 45"):
        assert f"    {begin}" in tekst
    assert "Oordeel op dit meetmoment: geen oordeel (nog geen 100 besluiten per markt)" in tekst
    assert "procent kans op een hoger slot" in tekst


def test_afbreken_en_verdergaan_geeft_precies_wat_een_run_in_een_keer_geeft(eerlijk, tmp_path):
    uit = tmp_path / "uit"
    for keer in (1, 2):
        with pytest.raises(naspelen.Onderbroken, match="gestopt na 40 nieuwe vragen"):
            speel(A1, uit, max_vragen=40)
        assert len(oefenen.posten_van(uit / "kasboek-naspelen-A1.jsonl", "A1-naspelen")) == 5 * 40 * keer
        assert len((uit / "boek-naspelen-A1.jsonl").read_text("utf-8").splitlines()) == 40 * keer

    # Narekenen kan pas als het boek af is, en vraagt dan ook niets.
    with pytest.raises(naspelen.Onderbroken, match="het antwoordenboek is niet af") as niet_af:
        speel(A1, uit, mag_vragen=False)
    assert not niet_af.value.tijd_om
    assert len((uit / "boek-naspelen-A1.jsonl").read_text("utf-8").splitlines()) == 80

    klaar = speel(A1, uit)
    assert sum(spel.uit_het_boek for spel in klaar.spellen) == 80 and sum(spel.gesteld for spel in klaar.spellen) == 76
    assert naspelen.afdruk(klaar.spellen) == naspelen.afdruk(eerlijk.spellen)
    assert (uit / "kasboek-naspelen-A1.jsonl").read_bytes() == eerlijk.kasboek.read_bytes()
    assert (uit / "boek-naspelen-A1.jsonl").read_bytes() == eerlijk.boek.read_bytes()
    assert lat.lat([klaar.stuk]) == lat.lat([eerlijk.stuk])
    for hier, daar in zip(klaar.spellen, eerlijk.spellen):
        assert hier.uitkomst.uitvoeringen == daar.uitkomst.uitvoeringen and hier.uitkomst.verloop == daar.uitkomst.verloop
    assert all(controle["klopt"] for controle in naspelen.controles(klaar)[0].values())
    # Elke run begint bij de eerste dag en schrijft zijn logbestanden opnieuw: er staat één run in, niet drie.
    regels = (uit / "run-naspelen-A1-ether.jsonl").read_text("utf-8").splitlines()
    assert [json.loads(regel)["soort"] for regel in regels].count("kop") == 1 and len(regels) == 1 + 3 * 45


class StroomValtUit(BaseException):
    """Staat in voor een run die hard afbreekt: geen gewone fout, niets ruimt nog op."""


class ValtUitNa:
    """Het nepmodel van het oefenen, tot bij vraag ``na`` + 1 de stroom uitvalt."""

    def __init__(self, deelnemer, na: int):
        self._echt, self.naam, self.na = nep(deelnemer), deelnemer.model, na

    def prompt_tokens(self, een_vraag) -> int:
        return self._echt.prompt_tokens(een_vraag)

    def stel(self, een_vraag, max_uitvoer):
        if len(self._echt.gesteld) == self.na:
            raise StroomValtUit()
        return self._echt.stel(een_vraag, max_uitvoer)


def test_een_run_die_hard_afbreekt_gaat_verder_zonder_de_vraag_opnieuw_te_stellen(eerlijk, tmp_path):
    uit = tmp_path / "uit"
    merkteken = uit / "boek-naspelen-A1.jsonl.onderweg"
    with pytest.raises(StroomValtUit):
        speel(A1, uit, maak_model=lambda deelnemer: ValtUitNa(deelnemer, 50))
    assert merkteken.exists()
    assert regels_in(uit / "kasboek-naspelen-A1.jsonl") == 250 and regels_in(uit / "boek-naspelen-A1.jsonl") == 50

    klaar = speel(A1, uit)
    assert not merkteken.exists() and klaar.afgehandeld is not None
    afgebroken = [
        (spel.markt.naam, stap) for spel in klaar.spellen for stap in spel.uitkomst.stappen if naspelen.is_afgebroken(stap)
    ]
    assert len(afgebroken) == 1
    markt, stap = afgebroken[0]
    assert klaar.afgehandeld == {
        "dag": (datetime.fromisoformat(stap["nu"].replace("Z", "+00:00")) - timedelta(seconds=1)).date().isoformat(),
        "markt": markt,
        "dollar": stap["model"]["dollar"],
    }
    # De afgebroken vraag is de 51e in klokvolgorde: gesteld, zonder antwoord, zonder voorstel, tegen het hoogste bedrag.
    assert vragen_in_het_kasboek(klaar)[50] == (stap["nu"], markt)
    assert stap["besluit"]["doel"] is None and stap["oordeel"]["akkoord"]
    assert stap["model"]["dollar"] == pytest.approx(stap["model"]["hoogstens_dollar"], rel=1e-12)
    assert sum(spel.gesteld for spel in klaar.spellen) == 156 - 51 and sum(spel.uit_het_boek for spel in klaar.spellen) == 50
    assert regels_in(uit / "boek-naspelen-A1.jsonl") == 156 and regels_in(uit / "kasboek-naspelen-A1.jsonl") == 5 * 156

    verslag = naspelen.verslag_van(klaar)
    assert verslag["klopt"] and all(controle["klopt"] for controle in verslag["controles"].values())
    assert sorted(cijfers["afgebroken_tijdens_de_vraag"] for cijfers in verslag["markten"].values()) == [0, 0, 0, 1]
    assert "1 keer brak een run af terwijl de vraag bij het model lag" in verslag["samenvatting"]
    assert "brak een run af" not in naspelen.verslag_van(eerlijk)["samenvatting"]
    # Het was dezelfde vraag als in de eerlijke run; alleen kwam er nu geen besluit uit.
    eerlijke_stap = next(
        zelfde for spel in eerlijk.spellen if spel.markt.naam == markt for zelfde in spel.uitkomst.stappen if zelfde["nu"] == stap["nu"]
    )
    assert eerlijke_stap["model"]["vraag"] == stap["model"]["vraag"]

    # Een volgende run en narekenen geven hetzelfde, zonder iets te vragen of te boeken.
    voor = {pad.name: pad.read_bytes() for pad in uit.iterdir() if not pad.name.startswith("run-")}
    for keuzes in ({}, {"mag_vragen": False}):
        weer = speel(A1, uit, maak_model=lambda deelnemer: MagNietGevraagd(deelnemer.model), **keuzes)
        assert naspelen.afdruk(weer.spellen) == naspelen.afdruk(klaar.spellen) and weer.afgehandeld is None
        assert lat.lat([weer.stuk]) == lat.lat([klaar.stuk])
        assert {pad.name: pad.read_bytes() for pad in uit.iterdir() if not pad.name.startswith("run-")} == voor


def test_stonden_de_kosten_al_in_het_kasboek_toen_de_run_afbrak_dan_valt_dat_op(eerlijk, tmp_path):
    """Het smalle geval: de run breekt af nadat de antwoorden geboekt zijn, maar vóór ze in het boek staan."""
    uit = tmp_path / "uit"
    uit.mkdir()
    for pad in eerlijk.kasboek.parent.iterdir():
        (uit / pad.name).write_bytes(pad.read_bytes())
    boek = uit / "boek-naspelen-A1.jsonl"
    regels = boek.read_text("utf-8").splitlines()
    laatste = json.loads(regels[-1])
    boek.write_text("\n".join(regels[:-1]) + "\n", "utf-8")
    (uit / "boek-naspelen-A1.jsonl.onderweg").write_bytes(
        vaste_json({"afdruk": laatste["vraag"]["afdruk"], "markt": "ether", "dag": "2021-12-15", "hoogstens_dollar": 1.0}) + b"\n"
    )
    klaar = speel(A1, uit)
    assert klaar.afgehandeld is not None and not (uit / "boek-naspelen-A1.jsonl.onderweg").exists()
    controles, _ = naspelen.controles(klaar)
    kasboek = controles["kasboek_klopt_en_blijft_onder_beide_plafonds"]
    assert not kasboek["klopt"] and "785 posten in het kasboek op 780 aanroepen" in kasboek["problemen"]
    assert not naspelen.verslag_van(klaar)["klopt"]


class MagNietGevraagd:
    """Een model dat omvalt zodra het iets gevraagd wordt."""

    def __init__(self, naam):
        self.naam = naam

    def prompt_tokens(self, een_vraag) -> int:
        return NepModel(self.naam, vast_antwoord).prompt_tokens(een_vraag)

    def stel(self, een_vraag, max_uitvoer):
        raise AssertionError("narekenen stelt geen enkele vraag")


def test_narekenen_uit_het_antwoordenboek_geeft_hetzelfde_en_raakt_niets_aan(eerlijk):
    uit = eerlijk.kasboek.parent
    voor = {pad.name: pad.read_bytes() for pad in uit.iterdir()}
    opnieuw = speel(A1, uit, mag_vragen=False, maak_model=lambda deelnemer: MagNietGevraagd(deelnemer.model))
    assert {pad.name: pad.read_bytes() for pad in uit.iterdir()} == voor  # ook de logbestanden van de run blijven staan
    assert naspelen.afdruk(opnieuw.spellen) == naspelen.afdruk(eerlijk.spellen) and opnieuw.gestopt is None
    assert lat.lat([opnieuw.stuk]) == lat.lat([eerlijk.stuk])
    for eerst, weer in zip(eerlijk.spellen, opnieuw.spellen):
        assert oefenen.controleer_herhaling(eerst, weer) == []
        assert weer.gesteld == 0 and weer.uit_het_boek == len(weer.koersen)
    assert all(controle["klopt"] for controle in naspelen.controles(opnieuw)[0].values())


def kosten_per_vraag(nagespeeld) -> tuple[float, float]:
    """Het hoogste bedrag waar het plafond bij een vraag mee rekende, en wat een vraag gemiddeld echt kostte."""
    gevraagd = [stap["model"] for spel in nagespeeld.spellen for stap in spel.uitkomst.stappen if oefenen.is_gevraagd(stap)]
    return max(verslag["hoogstens_dollar"] for verslag in gevraagd), sum(verslag["dollar"] for verslag in gevraagd) / len(gevraagd)


def tegengehouden(nagespeeld) -> list[tuple[str, str, str]]:
    """Per vraag die niet gesteld is, in klokvolgorde: het moment, de markt en het plafond."""
    rijen = [
        (stap["nu"], VOLGORDE.index(spel.markt.naam), spel.markt.naam, stap["model"]["plafond"])
        for spel in nagespeeld.spellen
        for stap in spel.uitkomst.stappen
        if stap["model"]["melding"]
    ]
    return [(nu, markt, plafond) for nu, _, markt, plafond in sorted(rijen)]


def test_het_maandplafond_houdt_per_nagespeelde_maand_tegen_en_gaat_de_volgende_maand_weer_open(eerlijk, tmp_path):
    hoogstens, gemiddeld = kosten_per_vraag(eerlijk)
    krap = met_plafond(A1, maand=10 * gemiddeld + hoogstens)  # ruimte voor een stuk of tien vragen per maand
    periode = {"eerste": date(2021, 11, 22), "laatste": date(2021, 12, 8)}
    run = speel(krap, tmp_path, **periode)

    per_maand = {"2021-11": [0, 0], "2021-12": [0, 0]}
    for spel in run.spellen:
        for stap in spel.uitkomst.stappen:
            verslag = stap["model"]
            per_maand[verslag["tijd"][:7]][bool(verslag["melding"])] += 1
            if verslag["melding"]:
                assert verslag["plafond"] == "maand" and "het maandplafond houdt haar tegen" in verslag["melding"]
                assert verslag["dollar"] == 0.0 and stap["besluit"]["doel"] is None
                assert "er verandert niets" in stap["besluit"]["reden"]
    # In elke maand een stuk of tien vragen, en daarna niets meer tot de maand om is.
    assert per_maand["2021-11"][0] + per_maand["2021-11"][1] == 32 and per_maand["2021-12"][0] + per_maand["2021-12"][1] == 28
    assert 8 <= per_maand["2021-11"][0] <= 13 and 8 <= per_maand["2021-12"][0] <= 13
    assert run.gestopt is None  # het eenmalige plafond is nooit geraakt
    for spel in run.spellen:
        eerste_van_december = next(stap for stap in spel.uitkomst.stappen if stap["model"]["tijd"].startswith("2021-12"))
        assert not eerste_van_december["model"]["melding"]
    geboekt = {"2021-11": 0.0, "2021-12": 0.0}
    for post in oefenen.posten_van(run.kasboek, run.post):
        geboekt[post["tijd"][:7]] += post["dollar"]
    assert all(0 < bedrag <= krap.maandplafond for bedrag in geboekt.values())
    assert max(geboekt.values()) > krap.maandplafond - hoogstens  # het plafond is echt bereikt

    controles, kosten = naspelen.controles(run)
    assert all(controle["klopt"] for controle in controles.values()) and kosten["maandplafond_dollar"] == krap.maandplafond
    cijfers = [naspelen.tel(spel) for spel in run.spellen]
    assert sum(deel["niet_gevraagd_door_het_maandplafond"] for deel in cijfers) == per_maand["2021-11"][1] + per_maand["2021-12"][1]
    assert sum(deel["niet_gevraagd_na_het_eenmalige_plafond"] for deel in cijfers) == 0
    assert "niet gevraagd:" in naspelen.verslag_van(run)["samenvatting"]

    # Een volgende run kent het hele kasboek al. Wat toen is tegengehouden, wordt weer tegengehouden: er komt geen vraag bij.
    kasboek = run.kasboek.read_bytes()
    weer = speel(krap, tmp_path, **periode)
    assert sum(spel.gesteld for spel in weer.spellen) == 0 and run.kasboek.read_bytes() == kasboek
    assert naspelen.afdruk(weer.spellen) == naspelen.afdruk(run.spellen) and tegengehouden(weer) == tegengehouden(run)


@pytest.fixture(scope="module")
def stilgezet(eerlijk, tmp_path_factory):
    """Een run waarin het eenmalige plafond van de arena na een week op raakt."""
    hoogstens, gemiddeld = kosten_per_vraag(eerlijk)
    krap = met_plafond(A1, eenmalig=25 * gemiddeld + hoogstens)
    periode = {"eerste": date(2021, 11, 1), "laatste": date(2021, 11, 19)}
    uit = tmp_path_factory.mktemp("stilgezet")
    return {"deelnemer": krap, "periode": periode, "uit": uit, "run": speel(krap, uit, **periode), "hoogstens": hoogstens}


def test_het_eenmalige_plafond_zet_het_naspelen_op_alle_markten_stil(stilgezet):
    run, krap = stilgezet["run"], stilgezet["deelnemer"]
    geweigerd = tegengehouden(run)
    assert run.gestopt is not None and geweigerd and {plafond for _, _, plafond in geweigerd} == {"eenmalig"}
    eerste_nu, eerste_markt, _ = geweigerd[0]
    stopdag = (datetime.fromisoformat(eerste_nu.replace("Z", "+00:00")) - timedelta(seconds=1)).date().isoformat()
    assert run.gestopt == {"dag": stopdag, "markt": eerste_markt} and "2021-11-05" <= stopdag <= "2021-11-10"
    # Vanaf die vraag komt er op geen enkele markt nog een besluit, tot en met de laatste dag.
    for spel in run.spellen:
        assert len(spel.uitkomst.stappen) == len(spel.koersen)  # de markt loopt door, de positie blijft staan
        na = [stap for stap in spel.uitkomst.stappen if (stap["nu"], VOLGORDE.index(spel.markt.naam)) >= (eerste_nu, VOLGORDE.index(eerste_markt))]
        assert len(na) >= 5 and all(stap["model"]["plafond"] == "eenmalig" and stap["besluit"]["doel"] is None for stap in na)
        assert all(f"raakte op {stopdag} op (bij {eerste_markt})" in stap["model"]["melding"] for stap in na)
        assert all(order.besloten_op.strftime("%Y-%m-%dT%H:%M:%SZ") < eerste_nu or spel.markt.naam != eerste_markt for order in spel.uitkomst.uitvoeringen)
        assert all(order.besloten_op.strftime("%Y-%m-%dT%H:%M:%SZ") <= eerste_nu for order in spel.uitkomst.uitvoeringen)
    posten = oefenen.posten_van(run.kasboek, run.post)
    geboekt = sum(post["dollar"] for post in posten)
    assert krap.eenmalig[NASPELEN] - stilgezet["hoogstens"] < geboekt <= krap.eenmalig[NASPELEN]
    assert max(post["tijd"] for post in posten)[:10] <= stopdag
    gevraagd = sum(naspelen.tel(spel)["vragen"] for spel in run.spellen)
    assert 20 <= gevraagd <= 30 and len(posten) == 5 * gevraagd
    assert sum(naspelen.tel(spel)["niet_gevraagd_na_het_eenmalige_plafond"] for spel in run.spellen) == 68 - gevraagd

    verslag = naspelen.verslag_van(run)
    assert verslag["klopt"] and verslag["kosten"]["eenmalig_plafond_op"] == run.gestopt
    assert f"het eenmalige plafond raakte op {stopdag} op (bij {eerste_markt}): daarna kwam er geen besluit meer" in verslag["samenvatting"]
    assert verslag["lat"]["oordeel"] == lat.GEEN_OORDEEL  # de lat is ook dan uit te rekenen


def test_een_volgende_run_staat_op_dezelfde_dag_stil_en_vraagt_niets_meer(stilgezet):
    run, uit = stilgezet["run"], stilgezet["uit"]
    voor = (run.kasboek.read_bytes(), run.boek.read_bytes())
    weer = speel(stilgezet["deelnemer"], uit, **stilgezet["periode"])
    rekent_na = speel(stilgezet["deelnemer"], uit, mag_vragen=False, maak_model=lambda wie: MagNietGevraagd(wie.model), **stilgezet["periode"])
    for opnieuw in (weer, rekent_na):
        assert opnieuw.gestopt == run.gestopt and tegengehouden(opnieuw) == tegengehouden(run)
        assert sum(spel.gesteld for spel in opnieuw.spellen) == 0
        assert naspelen.afdruk(opnieuw.spellen) == naspelen.afdruk(run.spellen)
        assert lat.lat([opnieuw.stuk]) == lat.lat([run.stuk])
    assert (run.kasboek.read_bytes(), run.boek.read_bytes()) == voor


def test_wie_niets_mag_vragen_handelt_niet_en_dan_valt_er_niets_te_timen(tmp_path):
    niets = met_plafond(A1, eenmalig=0.0)
    run = speel(niets, tmp_path, eerste=date(2021, 11, 1), laatste=date(2021, 11, 10))
    assert run.gestopt == {"dag": "2021-11-01", "markt": "goud"} and not run.kasboek.exists() and not run.boek.exists()
    assert all(not spel.uitkomst.uitvoeringen and spel.gesteld == 0 for spel in run.spellen)
    assert all(tegen.willekeurig is None for tegen in run.tegen)
    verslag = naspelen.verslag_van(run)
    assert verslag["klopt"] and verslag["kosten"]["posten"] == 0 and verslag["kosten"]["dollar"] == 0.0
    twee = verslag["lat"]["punten"]["2_spoor_b_en_de_willekeurige_instapper_verslaan"]
    assert twee["niets_te_timen"] == {"naspelen": list(VOLGORDE)} and twee["speler_min_willekeurige_instapper_euro"] == 0.0
    assert not twee["gehaald"] and verslag["lat"]["punten"]["5_de_vijf_herhalingen_zijn_het_eens"]["deel_van_de_besluiten"] == 0.0
    assert verslag["lat"]["erbij"]["zekerheid"]["besluiten"] == 0
    assert "niets te timen in naspelen op: goud, zilver, bitcoin, ether" in verslag["samenvatting"]
    assert "kwadratische fout min die van altijd 50 procent zeggen niet te berekenen" in verslag["samenvatting"]


# ------------------------------------------------------------------ de tegenstanders


def test_de_tegenstanders_spelen_op_dezelfde_dagen_met_hetzelfde_potje_en_dezelfde_kosten(eerlijk):
    for spel, tegen in zip(eerlijk.spellen, eerlijk.tegen):
        markt, tijden = spel.markt, [stand.tijd for stand in spel.uitkomst.verloop]
        for naam in ("vasthouden", "spoor_b", "vasthouden_dubbel", "speler_dubbel", "speler_opnieuw"):
            ander = getattr(tegen, naam)
            assert [stand.tijd for stand in ander.verloop] == tijden and ander.startkapitaal == POT
        # Vasthouden koopt één keer en blijft zitten.
        (koop,) = tegen.vasthouden.uitvoeringen
        assert koop.stuks > 0 and tegen.vasthouden.verloop[-1].belegd > 0.99
        assert koop.kosten == pytest.approx(abs(koop.waarde) * markt.kosten_per_kant)
        # Spoor B is de regel van de toets op die markt, in haar hoofdvariant.
        regel = {**markt.veld.instellingen, "instrument": markt.naam, markt.plan.knop: markt.plan.hoofdvariant}
        verwacht = speel_run(markt.wereld(EERSTE, LAATSTE), markt.plan.regel, regel, apart_proces=False)
        assert tegen.spoor_b.verloop == verwacht.verloop and tegen.spoor_b.uitvoeringen == verwacht.uitvoeringen
        # Dezelfde voorstellen bij dezelfde kosten geven de speler zelf terug.
        assert tegen.speler_opnieuw.uitvoeringen == spel.uitkomst.uitvoeringen and tegen.speler_opnieuw.verloop == spel.uitkomst.verloop
        # Bij dubbele handelskosten: dezelfde voorstellen, en elke order kost twee keer zoveel. Ook vasthouden betaalt dubbel.
        voorstellen = [stap["besluit"]["doel"] for stap in spel.uitkomst.stappen]
        assert [stap["besluit"]["doel"] for stap in tegen.speler_dubbel.stappen] == voorstellen
        assert len(tegen.speler_dubbel.uitvoeringen) == len(spel.uitkomst.uitvoeringen) > 0
        for order in tegen.speler_dubbel.uitvoeringen + tegen.vasthouden_dubbel.uitvoeringen:
            assert order.kosten == pytest.approx(abs(order.waarde) * 2 * markt.kosten_per_kant)
        assert tegen.speler_dubbel.kosten > 1.9 * spel.uitkomst.kosten and tegen.speler_dubbel.eindwaarde < spel.uitkomst.eindwaarde
        assert tegen.vasthouden_dubbel.eindwaarde < tegen.vasthouden.eindwaarde
        assert naspelen.controleer_tegenstanders(spel, tegen) == []
    assert {eerlijk.spellen[0].markt.plan.regel, eerlijk.spellen[2].markt.plan.regel} == {
        "halal_ebt.regels.h1_trend:TrendPerMaand",
        "halal_ebt.regels.c1_weekmomentum:WeekMomentum",
    }
    assert eerlijk.willekeurige_handelaren == WEINIG and all(tegen.willekeurig is not None for tegen in eerlijk.tegen)


def test_de_willekeurige_instapper_is_het_middelste_van_tweehonderd_handelaren_met_zaad_nul(tmp_path):
    run = speel(A1, tmp_path, eerste=date(2021, 11, 1), laatste=date(2021, 11, 14))
    spel = run.spellen[2]
    assert spel.markt.naam == "bitcoin" and len(spel.uitkomst.uitvoeringen) >= 2

    def wereld():
        return spel.markt.wereld(date(2021, 11, 1), date(2021, 11, 14))

    # Zonder opgave speelt het aantal uit de voorregistratie.
    tegen = naspelen.speel_tegenstanders(spel, date(2021, 11, 1), date(2021, 11, 14), apart_proces=False)
    toets = willekeurtoets(wereld, spel.uitkomst, "bitcoin", aantal=200, zaad=0)
    assert toets.aantal == 200 and tegen.willekeurig == pytest.approx(toets.mediaan * POT)
    weinig = willekeurtoets(wereld, spel.uitkomst, "bitcoin", aantal=WEINIG, zaad=0)
    assert run.tegen[2].willekeurig == pytest.approx(weinig.mediaan * POT) != pytest.approx(tegen.willekeurig)
    assert (lat.WILLEKEURIGE_HANDELAREN, lat.WILLEKEUR_ZAAD) == (200, 0)


def test_het_draaiboek_stelt_op_elk_moment_het_voorstel_van_toen_voor():
    stappen = [
        {"nu": "2021-11-01T16:30:00Z", "besluit": {"doel": {"goud": 0.5}}},
        {"nu": "2021-11-02T16:30:00Z", "besluit": {"doel": None}},
    ]
    draaiboek = naspelen.Draaiboek(stappen)
    assert draaiboek.beslis({"nu": "2021-11-01T16:30:00Z"}) == Besluit(doel={"goud": 0.5})
    assert draaiboek.beslis({"nu": "2021-11-02T16:30:00Z"}) == Besluit()
    assert draaiboek.beslis({"nu": "2021-11-03T16:30:00Z"}) == Besluit()  # een moment zonder besluit: niets veranderen


def test_in_een_apart_proces_komt_er_hetzelfde_uit(tmp_path):
    kort = {"eerste": date(2021, 11, 1), "laatste": date(2021, 11, 4)}
    hier = speel(A1, tmp_path / "hier", **kort)
    apart = speel(A1, tmp_path / "apart", apart_proces=True, **kort)
    assert naspelen.verslag_van(apart) == naspelen.verslag_van(hier)
    for naam in ("kasboek-naspelen-A1.jsonl", "boek-naspelen-A1.jsonl"):
        assert (tmp_path / "apart" / naam).read_bytes() == (tmp_path / "hier" / naam).read_bytes()
    for een, ander in zip(apart.tegen, hier.tegen):
        assert een.spoor_b.verloop == ander.spoor_b.verloop and een.willekeurig == ander.willekeurig
    kop = json.loads((tmp_path / "apart" / "run-naspelen-A1-goud.jsonl").read_text("utf-8").splitlines()[0])
    assert kop["apart_proces"] is True and kop["strategie"] == "halal_ebt.gevoel.handelaar:Gevoelshandelaar"


# -------------------------------------------------------------- de kosten in euro


def test_de_modelkosten_gaan_in_euro_tegen_de_koers_die_bij_het_besluit_bekend_was(tmp_path):
    def koers(dag: date, waarde: float) -> Waarneming:
        return Waarneming("eurusd", dag.isoformat(), waarde, datetime(dag.year, dag.month, dag.day, 16, tzinfo=UTC))

    reeks = [koers(date(2021, 11, 4), 1.00), koers(date(2021, 11, 5), 1.25), koers(date(2021, 11, 8), 2.00)]
    wisselkoers = naspelen.Wisselkoers(reeks[::-1])  # de volgorde van aanleveren doet er niet toe
    assert wisselkoers.op(datetime(2021, 11, 5, 15, 59, 59, tzinfo=UTC)) == 1.00  # die van vrijdag is er nog niet
    assert wisselkoers.op(datetime(2021, 11, 5, 16, 0, tzinfo=UTC)) == 1.25
    assert wisselkoers.op(datetime(2021, 11, 7, 23, 59, 59, tzinfo=UTC)) == 1.25  # in het weekend geldt die van vrijdag
    assert wisselkoers.op(datetime(2021, 11, 15, 16, 0, tzinfo=UTC)) == 2.00  # precies zeven dagen oud mag nog
    with pytest.raises(naspelen.DataNietBij, match="2021-11-15T16:00:01Z is geen recente referentiekoers"):
        wisselkoers.op(datetime(2021, 11, 15, 16, 0, 1, tzinfo=UTC))
    with pytest.raises(naspelen.DataNietBij, match="geen recente referentiekoers"):
        wisselkoers.op(datetime(2021, 11, 4, 15, 0, tzinfo=UTC))  # vóór de eerste koers

    pad = tmp_path / "kasboek.jsonl"
    teller = twee_plafonds(pad, 10.0, 10.0)
    halve_dollar = Verbruik(uitvoer=1_000_000)
    for moment in (datetime(2021, 11, 5, 16, 29, 59, tzinfo=UTC), datetime(2021, 11, 6, 23, 59, 59, tzinfo=UTC), datetime(2021, 11, 8, 16, 29, 59, tzinfo=UTC)):
        teller.boek(POST, A1.model, moment, halve_dollar, "naspelen")
    teller.boek("A1", A1.model, datetime(2021, 11, 8, 17, tzinfo=UTC), halve_dollar, "live")  # een andere post telt niet mee
    assert naspelen.modelkosten_in_euro(pad, POST, reeks) == [
        (date(2021, 11, 5), pytest.approx(0.5 / 1.25)),
        (date(2021, 11, 6), pytest.approx(0.5 / 1.25)),
        (date(2021, 11, 8), pytest.approx(0.5 / 2.00)),
    ]
    assert naspelen.modelkosten_in_euro(tmp_path / "bestaat-niet.jsonl", POST, reeks) == []


def test_loopt_de_wisselkoers_niet_tot_de_laatste_dag_dan_wordt_er_niets_gevraagd(tmp_path):
    uit = tmp_path / "uit"
    with pytest.raises(naspelen.DataNietBij, match="ververs de data"):
        speel(A1, uit, eurusd=eurusd(tot=date(2021, 11, 30)), maak_model=lambda wie: MagNietGevraagd(wie.model))
    assert not uit.exists()
    naspelen.controleer_ecb(vier_markten(), EERSTE, {markt: LAATSTE for markt in VOLGORDE}, eurusd())
    # Zeven dagen na de laatste koers kan nog: het naspelen eindigt dan op de dag waar de reeks nog voor geldt.
    naspelen.controleer_ecb(vier_markten(), EERSTE, {markt: date(2021, 12, 6) for markt in VOLGORDE}, eurusd(tot=date(2021, 11, 30)))


# ----------------------------------------------------------------- wat vastligt


def test_de_keuzes_die_voor_het_naspelen_in_het_logboek_komen():
    vast = naspelen.vast()
    assert list(vast) == [
        "volgorde", "uitvoering", "beide_plafonds", "storing_op_rij", "storing", "afgebroken_tijdens_een_vraag",
        "fout_in_de_opzet", "modelkosten_in_euro", "dag",
        "dubbele_kosten", "willekeurige_handelaren", "willekeur_zaad", "zekerheid", "terugval",
    ]  # fmt: skip
    assert (vast["storing_op_rij"], vast["willekeurige_handelaren"], vast["willekeur_zaad"]) == (3, 200, 0)
    assert vast["volgorde"].endswith("bij gelijke stand goud, zilver, bitcoin, ether")
    assert "minder dan 3 van de 5 herhalingen" in vast["storing"]
    assert "niet opnieuw gesteld" in vast["afgebroken_tijdens_een_vraag"] and "hoogste bedrag" in vast["afgebroken_tijdens_een_vraag"]
    assert "na het herstel alsnog gesteld" in vast["fout_in_de_opzet"]
    assert "dan geldt het maandplafond" in vast["beide_plafonds"] and vast["zekerheid"] == lat.ZEKERHEID
    # De uitvoering is die van de werelden van de toetsen: de metalen tegen het slot, de munten tegen de opening.
    assert "goud en zilver tegen het eerstvolgende slot" in vast["uitvoering"]
    assert "bitcoin en ether tegen de opening van de dagkaars die na het besluit begint" in vast["uitvoering"]
    goud, zilver, bitcoin, ether = vier_markten()
    assert (goud.veld.uitvoerprijs, zilver.veld.uitvoerprijs, bitcoin.veld.uitvoerprijs, ether.veld.uitvoerprijs) == ("slot", "slot", "open", "open")
    json.dumps(vast)  # het past zo in het logboek


# ----------------------------------------------------- elke controle kan ook falen


def test_een_vraag_die_niet_gesteld_is_zonder_dat_een_plafond_dat_verklaart_valt_op(eerlijk):
    spel = eerlijk.spellen[0]
    assert naspelen.controleer_vragen(spel) == []
    zonder_dag = gewijzigd(spel)
    del zonder_dag.uitkomst.stappen[7]
    assert naspelen.controleer_vragen(zonder_dag) == ["32 stappen op 33 handelsdagen"]

    def geen_vraag(stap):
        del stap["model"]

    def drie_keer(stap):
        stap["model"]["vraag"]["herhalingen"] = 3

    def een_antwoord_kwijt(stap):
        stap["model"]["antwoorden"].pop()

    def zomaar_niet_gesteld(stap):
        stap["model"]["melding"] = "geen zin"

    def tegengehouden_maar_betaald(stap):
        stap["model"].update(melding="plafond bereikt", plafond="maand")

    def tegengehouden_met_voorstel(stap):
        stap["model"].update(melding="plafond bereikt", plafond="eenmalig", dollar=0.0)
        stap["besluit"]["doel"] = {"goud": 0.5}

    def op_een_ander_moment(stap):
        stap["nu"] = "2021-11-05T16:30:01Z"

    for bewerking, woord in (
        (geen_vraag, "er is geen vraag opgesteld"),
        (drie_keer, "niet de vaste opdracht met 5 herhalingen"),
        (een_antwoord_kwijt, "4 antwoorden in plaats van 5"),
        (zomaar_niet_gesteld, "niet gesteld, en niet door een plafond (geen zin)"),
        (tegengehouden_maar_betaald, "kostte geld of gaf toch een voorstel"),
        (tegengehouden_met_voorstel, "kostte geld of gaf toch een voorstel"),
        (op_een_ander_moment, "niet op het slot van die dag"),
    ):
        (probleem,) = naspelen.controleer_vragen(gewijzigd(spel, stap=(4, bewerking)))
        assert woord in probleem and probleem.startswith(dag_van(spel.koersen[4]).isoformat())

    # Een vraag die een plafond tegenhield, zonder kosten en zonder voorstel, is in orde.
    def netjes_tegengehouden(stap):
        stap["model"].update(melding="plafond bereikt", plafond="maand", dollar=0.0)
        stap["besluit"]["doel"] = None

    assert naspelen.controleer_vragen(gewijzigd(spel, stap=(4, netjes_tegengehouden))) == []


def test_een_vraag_na_de_dag_van_stilstand_valt_op(eerlijk, stilgezet):
    run = stilgezet["run"]
    assert naspelen.controleer_plafonds(run.spellen, run.gestopt) == []
    assert naspelen.controleer_plafonds(eerlijk.spellen, None) == []

    # Het loket zegt iets anders dan de stappen laten zien.
    for spellen, gemeld in (
        (run.spellen, None),
        (run.spellen, {**run.gestopt, "dag": "2021-11-01"}),
        (run.spellen, {**run.gestopt, "markt": "platina"}),
        (eerlijk.spellen, {"dag": "2021-11-05", "markt": "goud"}),
    ):
        (probleem,) = naspelen.controleer_plafonds(spellen, gemeld)
        assert probleem.startswith(f"het loket meldt {gemeld} als einde door het eenmalige plafond")

    # Na de stilstand toch een vraag, of een weigering door het maandplafond: dat kan niet.
    laatste = len(run.spellen[3].uitkomst.stappen) - 1

    def toch_gesteld(stap):
        stap["model"].update(melding="", plafond=None)

    def door_de_maand(stap):
        stap["model"]["plafond"] = "maand"

    for bewerking in (toch_gesteld, door_de_maand):
        spellen = run.spellen[:3] + [gewijzigd(run.spellen[3], stap=(laatste, bewerking))]
        (probleem,) = naspelen.controleer_plafonds(spellen, run.gestopt)
        assert probleem.startswith("2021-11-20T00:00:00Z, ether: een vraag of een maandplafond na de dag")

    # Krijgt in de eerlijke run één stap van goud het stempel van het eenmalige plafond, dan is elke latere vraag er een te veel.
    def stempel(stap):
        stap["model"].update(melding="op", plafond="eenmalig", dollar=0.0)

    spellen = [gewijzigd(eerlijk.spellen[0], stap=(30, stempel))] + eerlijk.spellen[1:]
    moment = eerlijk.spellen[0].uitkomst.stappen[30]["nu"]
    later = sum(
        (stap["nu"], nummer) > (moment, 0) for nummer, spel in enumerate(eerlijk.spellen) for stap in spel.uitkomst.stappen
    )
    problemen = naspelen.controleer_plafonds(spellen, None)
    assert moment == "2021-12-13T16:30:00Z" and later == 11 and len(problemen) == later + 1
    assert problemen[0].startswith("2021-12-13T16:30:00Z, zilver:") and "de stappen zeggen {'dag': '2021-12-13', 'markt': 'goud'}" in problemen[-1]


def test_een_kasboek_dat_niet_klopt_valt_op(eerlijk, tmp_path):
    regels = eerlijk.kasboek.read_text("utf-8").splitlines()

    def problemen(regels, **velden):
        pad = tmp_path / "kasboek.jsonl"
        pad.write_text("\n".join(regels) + "\n", encoding="utf-8")
        return naspelen.controleer_kasboek(replace(eerlijk, kasboek=pad, **velden))[0]

    assert problemen(regels) == []
    assert any("posten in het kasboek op" in p for p in problemen(regels[:-1]))
    assert any("een ander bedrag" in p for p in problemen(regels[:-1] + [regels[-1].replace('"dollar":', '"dollar":1')]))
    # De munten van 1 november (om middernacht) vóór de metalen van die middag: niet de volgorde van de klok.
    assert problemen(regels[10:15] + regels[:10] + regels[15:]) == ["de posten staan niet in de volgorde van de nagespeelde klok"]
    verplaatst = json.loads(regels[0])
    verplaatst["tijd"] = "2021-10-31T16:29:59Z"
    assert any("kosten geboekt in 2021-10, een maand die niet is nagespeeld" in p for p in problemen([json.dumps(verplaatst)] + regels[1:]))
    assert any("boven het maandplafond van 0.01" in p for p in problemen(regels, deelnemer=met_plafond(A1, maand=0.01)))
    te_duur = problemen(regels, deelnemer=met_plafond(A1, eenmalig=0.05))
    assert len(te_duur) == 1 and "ligt boven het eenmalige plafond van 0.05" in te_duur[0]
    na_de_stop = problemen(regels, gestopt={"dag": "2021-11-05", "markt": "goud"})
    assert na_de_stop == ["er is geboekt na de dag waarop het eenmalige plafond op raakte"]


def test_tegenstanders_op_andere_dagen_of_met_andere_orders_vallen_op(eerlijk):
    spel, tegen = eerlijk.spellen[0], eerlijk.tegen[0]

    def met(naam, bewerk):
        ander = copy.deepcopy(getattr(tegen, naam))
        bewerk(ander)
        return naspelen.controleer_tegenstanders(spel, replace(tegen, **{naam: ander}))

    assert met("vasthouden", lambda ander: None) == []
    assert met("vasthouden", lambda ander: ander.verloop.pop()) == ["vasthouden speelde niet op dezelfde dagen"]
    assert met("speler_dubbel", lambda ander: ander.verloop.pop(0)) == ["speler_dubbel speelde niet op dezelfde dagen"]

    def geweigerd(ander):
        ander.stappen[3]["oordeel"] = {"akkoord": False, "reden": "hefboom is niet toegestaan"}

    assert met("spoor_b", geweigerd) == ["de bewakers weigerden een voorstel van spoor_b"]

    def andere_order(ander):
        ander.uitvoeringen[0] = replace(ander.uitvoeringen[0], stuks=ander.uitvoeringen[0].stuks * 1.01)

    def andere_waarde(ander):
        ander.verloop[-1] = replace(ander.verloop[-1], waarde=ander.verloop[-1].waarde + 0.01)

    for bewerking in (andere_order, andere_waarde, lambda ander: ander.uitvoeringen.pop()):
        assert met("speler_opnieuw", bewerking) == ["dezelfde voorstellen gaven bij dezelfde kosten andere orders of een andere waarde"]

    def twee_keer(ander):
        ander.uitvoeringen.append(ander.uitvoeringen[0])

    def verkocht(ander):
        ander.uitvoeringen[0] = replace(ander.uitvoeringen[0], stuks=-ander.uitvoeringen[0].stuks)

    for bewerking in (twee_keer, verkocht):
        assert met("vasthouden", bewerking) == ["vasthouden deed meer dan één keer kopen"]


def test_een_controle_die_niet_klopt_staat_in_het_verslag(eerlijk):
    vals = replace(eerlijk, gestopt={"dag": "2021-11-05", "markt": "goud"})
    verslag = naspelen.verslag_van(vals)
    controles = verslag["controles"]
    assert not verslag["klopt"]
    assert not controles["plafonds_houden_tegen_wat_ze_moeten_tegenhouden"]["klopt"]
    assert not controles["kasboek_klopt_en_blijft_onder_beide_plafonds"]["klopt"]
    assert controles["dossier_is_wat_op_die_dag_bekend_was"]["klopt"] and controles["bewakers_en_uitvoering"]["klopt"]
    assert "    KLOPT NIET: plafonds houden tegen wat ze moeten tegenhouden (1 problemen)" in verslag["samenvatting"]
    assert "      het loket meldt {'dag': '2021-11-05', 'markt': 'goud'}" in verslag["samenvatting"]
