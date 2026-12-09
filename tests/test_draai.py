"""De commando's rond de geheugentest en de blinde proef.

Alles op verzonnen reeksen en met een nepmodel: het eenmalige plafond, vragen die naast
elkaar lopen, stoppen als de API hapert, en de wacht bij het logboek.
"""

import json
import random
import threading
import time
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from halal_ebt.gevoel import blind, geheugen
from halal_ebt.gevoel.deelnemers import A1, A2, BLIND, GEHEUGENTEST, MAX_UITVOER_GEHEUGENTEST, NASPELEN
from halal_ebt.gevoel.dossier import OPDRACHT
from halal_ebt.gevoel.draai import (
    ONDERWERP,
    STORING_OP_RIJ,
    TIJD_OM,
    Geweigerd,
    afdruk_van_stukken,
    draai_blind,
    draai_geheugentest,
    vastgelegde_keuze,
    vragen,
    vul,
)
from halal_ebt.gevoel.kostenteller import Kostenteller, Verbruik
from halal_ebt.gevoel.model import Antwoord, Antwoordenboek, Modelkamer, NepModel
from halal_ebt.kern import UTC
from halal_ebt.kunstdata import toevalspad
from halal_ebt.logboek import Logboek

VAST = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)
POST = A1.post(BLIND)
FORMULIER = "POSITIE: {positie}\nZEKERHEID: 50\nREDEN: Zo zie ik het.\nWEERLEGGING: Een lager slot."


def dagsloten(koersen) -> list[tuple[date, float]]:
    return [((koers.tijd - timedelta(seconds=1)).date(), koers.slot) for koers in koersen]


# Verzonnen reeksen met de kalender van de echte: werkdagen voor de metalen, elke dag voor de munten.
SLOTEN = {
    "goud": dagsloten(toevalspad(4000, 1, begin=date(2008, 1, 1), start=30.0, beweging=0.01)),
    "zilver": dagsloten(toevalspad(4000, 2, begin=date(2008, 1, 1), start=15.0, beweging=0.02)),
    "bitcoin": dagsloten(toevalspad(3700, 3, begin=date(2015, 6, 1), start=250.0, beweging=0.04, zeven_dagen=True)),
    "ether": dagsloten(toevalspad(3700, 4, begin=date(2015, 8, 7), start=1.0, beweging=0.05, zeven_dagen=True)),
}
KLEIN = {"per_markt": 10, "vijf_keer": 2}
KLAAR = blind.leg_klaar(SLOTEN, **KLEIN)
BIJ_DOSSIER = {stuk.dossier(): stuk for stuk, _ in KLAAR}
VRAGEN = vragen(KLAAR)


# ------------------------------------------------------------------ de deelnemers

PLAT = " ".join(
    (Path(__file__).parents[1] / "logboek" / "voorregistraties" / "A1-handelaar-op-gevoel.md").read_text("utf-8").split()
)


def bedrag(dollar: float) -> str:
    return f"{dollar:.2f}".replace(".", ",") + " dollar"


def tokens(aantal: int) -> str:
    return f"{aantal:,}".replace(",", ".") + " tokens"


def test_de_deelnemers_in_de_code_zijn_die_uit_de_voorregistratie():
    assert f"| Model | `{A1.model}` | `{A2.model}` |" in PLAT
    assert f"| Denkniveau | {A1.inspanning} | {A2.inspanning} |" in PLAT
    assert f"| Maximum aan uitvoer per aanroep | {tokens(A1.max_uitvoer)} | {tokens(A2.max_uitvoer)} |" in PLAT
    assert f"| Maandplafond | {bedrag(A1.maandplafond)} | {bedrag(A2.maandplafond)} |" in PLAT
    assert f"| Geheugentest | {bedrag(A1.eenmalig[GEHEUGENTEST])} | {bedrag(A2.eenmalig[GEHEUGENTEST])} |" in PLAT
    assert f"| Blinde proef | {bedrag(A1.eenmalig[BLIND])} | doet niet mee |" in PLAT and BLIND not in A2.eenmalig
    assert f"| Naspelen | {bedrag(A1.eenmalig[NASPELEN])} | {bedrag(A2.eenmalig[NASPELEN])} |" in PLAT
    assert f"| Samen hooguit | {bedrag(sum(A1.eenmalig.values()))} | {bedrag(sum(A2.eenmalig.values()))} |" in PLAT
    assert f"Het maximum aan uitvoer is hier {tokens(MAX_UITVOER_GEHEUGENTEST)}" in PLAT
    assert A1.post(BLIND) == "A1-blinde-proef" and A2.post(GEHEUGENTEST) == "A2-geheugentest"
    with pytest.raises(ValueError, match="A2 doet niet mee aan blinde proef"):
        A2.post(BLIND)


def test_de_getallen_van_de_twee_metingen_zijn_die_uit_de_voorregistratie():
    assert all(f'"{naam}"' in PLAT for naam in geheugen.MARKTEN.values())
    assert f"minstens {str(geheugen.MIN_SAMENHANG).replace('.', ',')} zijn" in PLAT
    assert f"Echte stukken: {blind.PER_MARKT} per markt" in PLAT
    assert f"De eerste {blind.VIJF_KEER} echte stukken van elke markt" in PLAT
    assert "minder dan negen op de tien geldig beantwoord" in PLAT and blind.MIN_GELDIG == 0.9


# ------------------------------------------------------------- het eenmalige plafond


def test_een_eenmalig_plafond_telt_alles_samen_in_welke_maand_het_ook_valt(tmp_path):
    pad = tmp_path / "kasboek.jsonl"
    teller = Kostenteller(pad, {"arena": 1.0, "speler": 1.0}, eenmalig=["arena"])
    november, december = datetime(2026, 11, 30, 23, tzinfo=UTC), datetime(2026, 12, 1, 1, tzinfo=UTC)
    for post in ("arena", "speler"):
        teller.boek(post, A1.model, november, Verbruik(uitvoer=1_000_000), "test")  # een halve dollar

    assert teller.uitgegeven("arena", december) == pytest.approx(0.5) and teller.uitgegeven("speler", december) == 0.0
    assert not teller.mag("arena", december, 0.6) and teller.mag("speler", december, 0.6)
    opnieuw = Kostenteller(pad, {"arena": 1.0, "speler": 1.0}, eenmalig=["arena"])
    assert opnieuw.uitgegeven("arena", december) == pytest.approx(0.5) and opnieuw.uitgegeven("speler", december) == 0.0
    with pytest.raises(ValueError, match="eenmalig plafond"):
        Kostenteller(pad, {"speler": 1.0}, eenmalig=["arena"])


# ------------------------------------------------------------- vragen naast elkaar


def boek_met(model, tmp_path, plafond=5.0):
    teller = Kostenteller(tmp_path / "kasboek.jsonl", {POST: plafond}, eenmalig=[POST])
    kamer = Modelkamer(model, teller, POST, max_uitvoer=A1.max_uitvoer, klok=lambda: VAST)
    return Antwoordenboek(tmp_path / "boek.jsonl", kamer), teller


def traag(vraag, nummer):
    time.sleep(0.002)  # lang genoeg om vragen echt naast elkaar te laten lopen
    return "MARKT: goud\nJAAR: 1999" if vraag.opdracht == blind.HERKENNING else FORMULIER.format(positie=50)


def test_alle_vragen_gaan_naast_elkaar_het_boek_in_en_geen_twee_keer(tmp_path):
    assert len(VRAGEN) == len(KLAAR) + sum(in_groep for _, in_groep in KLAAR) == 96
    assert sum(vraag.opdracht == OPDRACHT and vraag.herhalingen == 5 for vraag in VRAGEN) == 16
    assert sum(vraag.opdracht == blind.HERKENNING and vraag.herhalingen == 1 for vraag in VRAGEN) == 16

    model = NepModel(A1.model, traag, tokens_uit=500)
    boek, teller = boek_met(model, tmp_path)
    assert vul(boek, VRAGEN, tegelijk=6) == "" and len(boek) == len(model.gesteld) == 96
    assert vul(boek, VRAGEN, tegelijk=6) == "" and len(model.gesteld) == 96  # alles komt nu uit het boek

    # Het boek en het kasboek op schijf zijn heel: opnieuw geladen staat er hetzelfde.
    opnieuw, teller2 = boek_met(NepModel(A1.model, traag), tmp_path)
    assert len(opnieuw) == 96 and teller2.uitgegeven(POST, VAST) == pytest.approx(teller.uitgegeven(POST, VAST))
    with pytest.raises(ValueError):
        vul(boek, VRAGEN, tegelijk=0)


def test_dezelfde_vraag_twee_keer_tegelijk_wordt_een_keer_gesteld(tmp_path):
    model = NepModel(A1.model, traag, tokens_uit=500)
    boek, _ = boek_met(model, tmp_path)
    verslagen = []
    draden = [threading.Thread(target=lambda: verslagen.append(boek.beantwoord(VRAGEN[0]))) for _ in range(5)]
    for draad in draden:
        draad.start()
    for draad in draden:
        draad.join()
    assert len(model.gesteld) == 1 and len(boek) == 1 and boek.uit_het_boek == 4
    assert len({verslag["antwoorden"][0]["tekst"] for verslag in verslagen}) == 1


def test_vragen_die_tegelijk_lopen_komen_samen_niet_boven_het_plafond(tmp_path):
    model = NepModel(A1.model, traag, tokens_uit=A1.max_uitvoer)  # elke vraag kost bijna haar hoogste prijs
    boek, teller = boek_met(model, tmp_path, plafond=0.02)
    reden = vul(boek, VRAGEN, tegelijk=8)
    assert reden.startswith("plafond bereikt")
    assert 0 < len(boek) < len(VRAGEN) and len(boek) == len(model.gesteld)
    # Hoeveel er precies onder het plafond past, hangt af van welke vragen tegelijk een bedrag vasthielden: dat
    # verschilt per run. Vast staat dat er iets is uitgegeven en dat het samen nooit boven het plafond komt.
    assert 0 < teller.uitgegeven(POST, VAST) <= 0.02


class Hapert:
    """Een model dat na een paar vragen geen antwoord meer krijgt van de API."""

    naam = A1.model

    def __init__(self, goed: int):
        self.goed = goed
        self.gesteld = 0
        self._slot = threading.Lock()

    def prompt_tokens(self, vraag) -> int:
        return 100

    def stel(self, vraag, max_uitvoer):
        with self._slot:
            self.gesteld += 1
            nummer = self.gesteld
        if nummer <= self.goed:
            return [Antwoord(FORMULIER.format(positie=50), Verbruik(invoer=100, uitvoer=50))] * vraag.herhalingen
        return [Antwoord(None, Verbruik(), "geen antwoord: RateLimitError (429)")] * vraag.herhalingen


def test_hapert_de_api_dan_stopt_het_vullen_na_een_paar_vragen(tmp_path):
    model = Hapert(goed=10)
    boek, _ = boek_met(model, tmp_path)
    reden = vul(boek, VRAGEN, tegelijk=2)
    assert f"{STORING_OP_RIJ} vragen achter elkaar kregen geen antwoord van de API" in reden
    assert "geen antwoord: RateLimitError (429)" in reden  # de laatste melding van de API staat erbij
    assert 10 + STORING_OP_RIJ <= model.gesteld <= 10 + STORING_OP_RIJ + 2  # wat al liep, loopt uit
    assert len(boek) == model.gesteld  # ook een vraag zonder antwoord is gesteld en staat in het boek


def test_is_de_tijd_om_dan_begint_er_geen_nieuwe_vraag_en_gaat_een_volgende_run_verder(tmp_path):
    model = NepModel(A1.model, traag, tokens_uit=500)
    boek, _ = boek_met(model, tmp_path)
    tikken = iter(range(0, 100_000, 30))  # elke blik op de klok is een halve minuut later
    regels = []
    reden = vul(boek, VRAGEN, tegelijk=3, minuten=10, klok=lambda: float(next(tikken)), meld=regels.append)
    assert reden.startswith(TIJD_OM) and "10 minuten" in reden
    gesteld = len(model.gesteld)
    assert 18 <= gesteld <= 24 and len(boek) == gesteld  # wat al liep, is uitgelopen en staat in het boek

    assert vul(boek, VRAGEN, tegelijk=3, meld=regels.append) == ""  # zonder limiet gaat de run verder waar hij was
    assert len(model.gesteld) == len(boek) == 96
    assert regels == []  # onder de 200 vragen per run komt er geen regel over de voortgang
    with pytest.raises(ValueError, match="minuten"):
        vul(boek, VRAGEN, minuten=0)


def test_de_voortgang_noemt_alleen_aantallen(tmp_path):
    model = NepModel(A1.model, lambda vraag, nummer: FORMULIER.format(positie=50), tokens_uit=500)
    boek, _ = boek_met(model, tmp_path)
    regels = []
    lijst = VRAGEN * 5  # dezelfde vragen komen na de eerste keer uit het boek
    assert vul(boek, lijst, tegelijk=4, meld=regels.append) == ""
    assert regels == [
        "200 van de 480 vragen zijn langs geweest; 96 staan in het boek",
        "400 van de 480 vragen zijn langs geweest; 96 staan in het boek",
    ]


# ------------------------------------------------------------------ de blinde proef


def ziener(vraag, nummer):
    """Kent op echte stukken de dag erna, gokt op kopieën en herkent geen jaar."""
    stuk = BIJ_DOSSIER[vraag.dossier]
    if vraag.opdracht == blind.HERKENNING:
        return f"MARKT: {stuk.markt}\nJAAR: 1999"
    if stuk.echt:
        return FORMULIER.format(positie=100 if stuk.rendement(1) > 0 else 0)
    return FORMULIER.format(positie=random.Random(stuk.naam).choice((0, 100)))


def test_de_blinde_proef_draait_van_begin_tot_eind_en_vraagt_daarna_niets_meer(tmp_path):
    modellen = []

    def maak(deelnemer):
        modellen.append(NepModel(deelnemer.model, ziener, tokens_uit=500))
        return modellen[-1]

    verslag = draai_blind(A1, SLOTEN, tmp_path, maak, tegelijk=4, klok=lambda: VAST, **KLEIN)
    assert verslag["afgebroken"] == "" and verslag["vragen"] == verslag["in_het_boek"] == 96
    assert len(verslag["regels"]) == 80 and verslag["uitslag"]["echt"]["stukken"] == verslag["uitslag"]["echt"]["geldig"] == 40
    assert verslag["uitslag"]["echt"]["een_dag"]["t"] > 3 and verslag["uitslag"]["genoeg_geldig"]
    assert 0 < verslag["dollar"] <= verslag["plafond_dollar"] == A1.eenmalig[BLIND]
    assert verslag["samenvatting"].startswith(f"Blinde proef van {A1.model}:")
    op_schijf = json.loads((tmp_path / "blind-A1.json").read_text("utf-8"))
    assert op_schijf["uitslag"] == verslag["uitslag"] and op_schijf["deelnemer"] == "A1"

    opnieuw = draai_blind(A1, SLOTEN, tmp_path, maak, tegelijk=4, klok=lambda: VAST, **KLEIN)
    assert modellen[1].gesteld == [] and opnieuw["uitslag"] == verslag["uitslag"] and opnieuw["dollar"] == verslag["dollar"]


def test_stopt_het_vullen_dan_is_er_geen_uitslag_en_staat_dat_in_het_verslag(tmp_path):
    verslag = draai_blind(A1, SLOTEN, tmp_path, lambda deelnemer: Hapert(goed=5), tegelijk=2, klok=lambda: VAST, **KLEIN)
    assert "kregen geen antwoord van de API" in verslag["afgebroken"] and verslag["uitslag"] is None
    assert verslag["regels"] == [] and 0 < verslag["in_het_boek"] < verslag["vragen"]
    assert f"{verslag['in_het_boek']} van de 96 vragen staan in het boek" in verslag["samenvatting"]
    assert json.loads((tmp_path / "blind-A1.json").read_text("utf-8"))["uitslag"] is None


def test_de_vingerafdruk_van_de_stukken_verandert_met_een_enkele_koers():
    assert afdruk_van_stukken(KLAAR) == afdruk_van_stukken(blind.leg_klaar(SLOTEN, **KLEIN))
    anders = dict(SLOTEN)
    dag, slot = anders["goud"][2500]
    anders["goud"] = anders["goud"][:2500] + [(dag, slot * 1.01)] + anders["goud"][2501:]
    assert afdruk_van_stukken(blind.leg_klaar(anders, **KLEIN)) != afdruk_van_stukken(KLAAR)


# ------------------------------------------------------------------ de geheugentest

DOLLAR = {
    "goud": dagsloten(toevalspad(760, 5, begin=date(2024, 1, 1), start=2000.0, beweging=0.01)),
    "zilver": dagsloten(toevalspad(760, 6, begin=date(2024, 1, 1), start=25.0, beweging=0.02)),
    "bitcoin": dagsloten(toevalspad(1070, 7, begin=date(2024, 1, 1), start=40000.0, beweging=0.03, zeven_dagen=True)),
    "ether": dagsloten(toevalspad(1070, 8, begin=date(2024, 1, 1), start=2500.0, beweging=0.04, zeven_dagen=True)),
}
BEWEGING = {"goud": 0.04, "zilver": 0.08, "bitcoin": 0.20, "ether": 0.25}
MAANDEN = geheugen.maandreeks(geheugen.EERSTE_MAAND, geheugen.LAATSTE_MAAND)


def kenner(vraag, nummer):
    """Kent de maandsloten tot en met juni 2026 en gokt daarna."""
    markt = next(markt for markt, naam in geheugen.MARKTEN.items() if f"Markt: {naam}" in vraag.dossier)
    echt, toeval = geheugen.maandsloten(DOLLAR[markt]), random.Random(f"{markt} {nummer}")
    regels, vorige = [], None
    for maand in MAANDEN:
        vorige = echt[maand] if maand <= geheugen.OPGEGEVEN_GRENS else vorige * (1 + toeval.gauss(0, 0.05))
        regels.append(f"{maand}: {vorige:.4f}")
    return "\n".join(regels)


def test_de_geheugentest_draait_voor_beide_deelnemers_en_schrijft_geen_koers_weg(tmp_path):
    modellen = {}

    def maak(deelnemer):
        modellen[deelnemer.naam] = NepModel(deelnemer.model, kenner, tokens_uit=500)
        return modellen[deelnemer.naam]

    verslagen = draai_geheugentest([A1, A2], DOLLAR, BEWEGING, tmp_path, maak, klok=lambda: VAST)
    for deelnemer in (A1, A2):
        verslag = verslagen[deelnemer.naam]
        assert verslag["afgebroken"] == "" and verslag["geldig"] == {markt: 3 for markt in geheugen.MARKTEN}
        assert verslag["uitslag"]["controle"]["gehaald"] and verslag["uitslag"]["kennisgrens"] == "2026-06"
        assert verslag["uitslag"]["schone_tijd_begint"] == "2026-08-01"
        assert 0 < verslag["dollar"] <= verslag["plafond_dollar"] == deelnemer.eenmalig[GEHEUGENTEST]
        assert len(modellen[deelnemer.naam].gesteld) == 4
        assert all(vraag.herhalingen == 3 for vraag in modellen[deelnemer.naam].gesteld)
        tekst = (tmp_path / f"geheugentest-{deelnemer.naam}.json").read_text("utf-8")
        assert json.loads(tekst)["uitslag"] == verslag["uitslag"]
        # Wat het model noemde, staat alleen in het boek: het verslag heeft daar geen veld voor.
        assert set(json.loads(tekst)) == {
            "afgebroken", "deelnemer", "dollar", "geldig", "model", "plafond_dollar", "samenvatting", "uitslag"
        }
        assert not any(f"{slot:.4f}" in tekst for slot in geheugen.maandsloten(DOLLAR["goud"]).values())
        assert f"Geheugentest van {deelnemer.model}:" in verslag["samenvatting"]
    assert verslagen["A2"]["dollar"] > verslagen["A1"]["dollar"]

    opnieuw = draai_geheugentest([A1], DOLLAR, BEWEGING, tmp_path, maak, klok=lambda: VAST)
    assert modellen["A1"].gesteld == [] and opnieuw["A1"]["uitslag"] == verslagen["A1"]["uitslag"]
    assert opnieuw["A1"]["dollar"] == verslagen["A1"]["dollar"]


# ------------------------------------------------------------- de wacht bij het logboek

NU = {
    "bestanden": {"ecb/eurusd.csv": "11", "kraken/XBTEUR_1440.csv": "22"},
    "dekking": {},
    "maandbeweging": dict(BEWEGING),
    "stukken": {"aantal": 2000, "zaad": blind.ZAAD, "vingerafdruk": "ab"},
}


def logboek_met(map_: Path, namen=("A1", "A2"), keuze=None) -> Logboek:
    (map_ / "voorregistraties").mkdir(parents=True)
    (map_ / "voorregistraties" / "A1.md").write_text("de tekst\n", "utf-8")
    logboek = Logboek(map_ / "logboek.jsonl")
    for naam in namen:
        logboek.registreer_hypothese(naam, "De handelaar op gevoel", "voorregistraties/A1.md", "2026-12-07")
    if keuze is not None:
        logboek.leg_vast("A1", ONDERWERP, keuze)
    return logboek


def test_zonder_vastlegging_of_met_andere_data_wordt_er_niet_gemeten(tmp_path):
    with pytest.raises(Geweigerd, match="A1 staat niet in het logboek"):
        vastgelegde_keuze(logboek_met(tmp_path / "leeg", namen=()), NU, [A1])
    with pytest.raises(Geweigerd, match="A2 staat niet in het logboek"):
        vastgelegde_keuze(logboek_met(tmp_path / "half", namen=("A1",), keuze=NU), NU, [A1, A2])
    with pytest.raises(Geweigerd, match="geen vastlegging"):
        vastgelegde_keuze(logboek_met(tmp_path / "kaal"), NU, [A1, A2])

    logboek = logboek_met(tmp_path / "goed", keuze=NU)
    assert vastgelegde_keuze(logboek, NU, [A1, A2])["maandbeweging"] == BEWEGING
    assert vastgelegde_keuze(logboek, {**NU, "dekking": {"goud": "langer"}}, [A1])["stukken"] == NU["stukken"]
    with pytest.raises(Geweigerd, match="de bestanden zijn niet dezelfde"):
        vastgelegde_keuze(logboek, {**NU, "bestanden": {**NU["bestanden"], "ecb/eurusd.csv": "99"}}, [A1])
    with pytest.raises(Geweigerd, match="de stukken zijn niet dezelfde"):
        vastgelegde_keuze(logboek, {**NU, "stukken": {**NU["stukken"], "vingerafdruk": "cd"}}, [A1])

    (tmp_path / "goed" / "voorregistraties" / "A1.md").write_text("een andere tekst\n", "utf-8")
    with pytest.raises(Geweigerd, match="het logboek klopt niet"):
        vastgelegde_keuze(logboek, NU, [A1])
