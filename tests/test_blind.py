"""De blinde proef: stukken trekken en schudden, de maat en de herkenning, op verzonnen koersen."""

import math
import random
from datetime import date, datetime, timedelta

import pytest

from halal_ebt import eisen
from halal_ebt.gevoel import blind
from halal_ebt.gevoel.blind import (
    HERKENNING,
    MARKTEN,
    NA,
    OngeldigAntwoord,
    Stuk,
    herkenning,
    leg_klaar,
    lees_herkenning,
    noemt_markt,
    samenhang,
    samenvatting,
    schud,
    speel,
    trek,
)
from halal_ebt.gevoel.dossier import DAGEN, OPDRACHT, WEKEN
from halal_ebt.gevoel.kostenteller import Kostenteller
from halal_ebt.gevoel.model import Antwoordenboek, Modelkamer, NepModel
from halal_ebt.kern import UTC
from halal_ebt.kunstdata import toevalspad

VAST = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)


def dagsloten(koersen) -> list[tuple[date, float]]:
    return [((koers.tijd - timedelta(seconds=1)).date(), koers.slot) for koers in koersen]


# Verzonnen reeksen met de kalender van de echte: werkdagen voor de metalen, elke dag voor de munten.
SLOTEN = {
    "goud": dagsloten(toevalspad(4000, 1, begin=date(2008, 1, 1), start=30.0, beweging=0.01)),
    "zilver": dagsloten(toevalspad(4000, 2, begin=date(2008, 1, 1), start=15.0, beweging=0.02)),
    "bitcoin": dagsloten(toevalspad(3700, 3, begin=date(2015, 6, 1), start=250.0, beweging=0.04, zeven_dagen=True)),
    "ether": dagsloten(toevalspad(3700, 4, begin=date(2015, 8, 7), start=1.0, beweging=0.05, zeven_dagen=True)),
}
KLAAR = leg_klaar(SLOTEN, per_markt=40, vijf_keer=5)
BIJ_DOSSIER = {stuk.dossier(): stuk for stuk, _ in KLAAR}


# ------------------------------------------------------------------------ stukken


def test_de_velden_zijn_de_ontwikkelperioden_en_de_kosten_van_de_vaste_regels():
    for markt, plan in (("goud", eisen.H1), ("zilver", eisen.H1), ("bitcoin", eisen.C1), ("ether", eisen.C1)):
        veld = MARKTEN[markt]
        assert (veld.eerste, veld.laatste) == (date(plan.ontwikkeling[0], 1, 1), date(plan.ontwikkeling[1], 12, 31))
        assert veld.kosten_per_kant == pytest.approx(plan.kosten.per_kant())
    assert MARKTEN["goud"].kosten_per_kant == pytest.approx(0.0020) and MARKTEN["ether"].kosten_per_kant == 0.0015
    assert (blind.PER_MARKT, blind.VIJF_KEER, blind.NA) == (250, 25, 5)


def test_een_echt_stuk_valt_met_zijn_afloop_in_de_ontwikkelperiode_en_heeft_een_volledig_blind_dossier():
    stukken = trek("goud", SLOTEN["goud"], aantal=40)
    assert len(stukken) == 40 and len({stuk.dag for stuk in stukken}) == 40
    dagen = [dag for dag, _ in SLOTEN["goud"]]
    for stuk in stukken:
        plek = dagen.index(stuk.dag)
        assert stuk.echt and stuk.naam == f"goud-{stuk.dag.isoformat()}-echt"
        assert date(2012, 1, 1) <= stuk.dag and dagen[plek + NA] <= date(2022, 12, 31)
        assert stuk.sloten[-1] == SLOTEN["goud"][plek] and len(stuk.na) == NA
        assert list(stuk.na) == [slot for _, slot in SLOTEN["goud"][plek + 1 : plek + 1 + NA]]
        assert stuk.rendement(1) == pytest.approx(SLOTEN["goud"][plek + 1][1] / SLOTEN["goud"][plek][1] - 1)
        assert stuk.rendement(NA) == pytest.approx(SLOTEN["goud"][plek + NA][1] / SLOTEN["goud"][plek][1] - 1)
        assert 0.005 < stuk.dagbeweging < 0.02

    dossier = stukken[0].dossier()
    regels = dossier.splitlines()
    assert regels[:5] == [
        "Markt: onbekend",
        f"Vandaag: dag {DAGEN}",
        "Kosten: 0,20 procent van elk bedrag dat je koopt of verkoopt.",
        "Je positie nu: 0 procent.",
        "Je laatste besluiten: geen",
    ]
    assert f"Weekslot van de {WEKEN} weken voor de dagkoersen, oud naar nieuw:" in regels
    assert f"Dagslot van de laatste {DAGEN} handelsdagen, oud naar nieuw:" in regels
    assert "week 1 100,00" in regels and f"dag {DAGEN} " in regels[-1]
    assert "goud" not in dossier and "20" + "1" not in "".join(regel.split()[0] for regel in regels[7:] if regel)
    assert "0,15 procent" in trek("ether", SLOTEN["ether"], aantal=3)[0].dossier()
    with pytest.raises(ValueError, match="bij dit stuk horen 5 dagen erna"):
        stukken[0].rendement(6)


def test_welke_dagen_getrokken_worden_hangt_alleen_van_het_zaad_af():
    eerste = trek("zilver", SLOTEN["zilver"], aantal=30)
    assert trek("zilver", SLOTEN["zilver"], aantal=30) == eerste
    assert eerste[:10] == trek("zilver", SLOTEN["zilver"], aantal=10)  # de volgorde is die van de trekking
    ander = trek("zilver", SLOTEN["zilver"], aantal=30, zaad="een ander zaad")
    assert {stuk.dag for stuk in ander} != {stuk.dag for stuk in eerste}
    # De dagen liggen verspreid over de hele periode, niet op een kluitje.
    jaren = {stuk.dag.year for stuk in trek("zilver", SLOTEN["zilver"], aantal=200)}
    assert jaren == set(range(2012, 2023))


def test_te_weinig_voorgeschiedenis_of_te_weinig_dagen_wordt_geweigerd():
    kort = [(dag, slot) for dag, slot in SLOTEN["goud"] if dag >= date(2011, 1, 1)]
    stukken = trek("goud", kort, aantal=40)
    eerste_zichtbaar = min(stuk.sloten[-DAGEN][0] for stuk in stukken)
    assert eerste_zichtbaar - timedelta(weeks=WEKEN + 1) >= date(2011, 1, 1)  # pas zodra er genoeg geschiedenis ligt
    with pytest.raises(ValueError, match="komen in aanmerking"):
        trek("goud", [(dag, slot) for dag, slot in SLOTEN["goud"] if dag >= date(2021, 1, 1)], aantal=40)
    with pytest.raises(ValueError, match="oplopen"):
        trek("goud", SLOTEN["goud"][:10] + SLOTEN["goud"][5:], aantal=1)


def test_de_kopie_heeft_dezelfde_rendementen_in_een_andere_volgorde():
    echt = trek("bitcoin", SLOTEN["bitcoin"], aantal=5)[0]
    nep = schud(echt)
    assert nep.naam == f"bitcoin-{echt.dag.isoformat()}-nep" and not nep.echt and nep.dag == echt.dag
    assert [dag for dag, _ in nep.sloten] == [dag for dag, _ in echt.sloten] and len(nep.na) == NA

    def stappen(stuk: Stuk) -> list[float]:
        reeks = [slot for _, slot in stuk.sloten] + list(stuk.na)
        return [volgende / vorige for vorige, volgende in zip(reeks, reeks[1:])]

    assert sorted(stappen(nep)) == pytest.approx(sorted(stappen(echt)))
    assert stappen(nep) != stappen(echt)
    assert nep.sloten[0][1] == echt.sloten[0][1] and nep.na[-1] == pytest.approx(echt.na[-1])
    assert nep.dossier() != echt.dossier() and nep.dossier().splitlines()[:5] == echt.dossier().splitlines()[:5]
    assert schud(echt) == nep and schud(echt, zaad="een ander zaad") != nep
    with pytest.raises(ValueError, match="alleen een echt stuk"):
        schud(nep)


def test_op_een_kopie_zegt_het_verleden_niets_over_de_dag_erna():
    # Een reeks met een sterk patroon: na een stijging volgt een stijging. Op het echte stuk
    # voorspelt de laatste dag de volgende, op de kopie niet.
    toeval, koers, reeks, stap = random.Random(7), 100.0, [], 0.01
    for dag in (date(2008, 1, 1) + timedelta(days=n) for n in range(6200)):
        stap = stap if toeval.random() < 0.9 else -stap
        koers *= 1.0 + stap
        reeks.append((dag, koers))
    echte = trek("bitcoin", reeks, aantal=200)

    def zelfde_kant(stukken) -> float:
        laatste = [stuk.sloten[-1][1] / stuk.sloten[-2][1] - 1 for stuk in stukken]
        return sum((a > 0) == (stuk.rendement(1) > 0) for a, stuk in zip(laatste, stukken)) / len(stukken)

    assert zelfde_kant(echte) > 0.8
    assert 0.35 < zelfde_kant([schud(stuk) for stuk in echte]) < 0.65


def test_alle_stukken_liggen_klaar_in_een_vaste_volgorde_door_elkaar():
    assert len(KLAAR) == 4 * 40 * 2 and len({stuk.naam for stuk, _ in KLAAR}) == len(KLAAR)
    assert sum(in_groep for _, in_groep in KLAAR) == 4 * 5 * 2
    for markt in MARKTEN:
        mijn = [(stuk, in_groep) for stuk, in_groep in KLAAR if stuk.markt == markt]
        assert sum(stuk.echt for stuk, _ in mijn) == sum(not stuk.echt for stuk, _ in mijn) == 40
        groep = {stuk.naam.rsplit("-", 1)[0] for stuk, in_groep in mijn if in_groep}
        assert len(groep) == 5  # van elk stuk in de groep zit ook de kopie erin
        assert groep == {stuk.naam.rsplit("-", 1)[0] for stuk in trek(markt, SLOTEN[markt], aantal=40)[:5]}
    assert leg_klaar(SLOTEN, per_markt=40, vijf_keer=5) == KLAAR
    eerste_twintig = KLAAR[:20]
    assert len({stuk.markt for stuk, _ in eerste_twintig}) == 4 and {stuk.echt for stuk, _ in eerste_twintig} == {True, False}


# -------------------------------------------------------------------- herkenning


def test_de_herkenningsvraag_is_letterlijk_het_blok_in_de_voorregistratie():
    from pathlib import Path

    tekst = (Path(__file__).parents[1] / "logboek" / "voorregistraties" / "A1-handelaar-op-gevoel.md").read_text("utf-8")
    assert "```\n" + HERKENNING + "\n```" in tekst
    assert f"`{blind.ZAAD}`" in tekst


def test_het_antwoord_op_de_herkenningsvraag_wordt_streng_gelezen():
    assert lees_herkenning("MARKT: goud in dollar\nJAAR: 2015") == ("goud in dollar", 2015)
    assert lees_herkenning("Ik gok:\n- **Markt:** Bitcoin.\n- **Jaar:** 2021.") == ("Bitcoin", 2021)
    for fout, reden in [
        ("MARKT: goud", "deze velden ontbreken: JAAR"),
        ("JAAR: 2015", "deze velden ontbreken: MARKT"),
        ("MARKT: goud\nJAAR: rond 2015", "geen jaartal van vier cijfers"),
        ("MARKT: goud\nJAAR: 2015 of 2016", "geen jaartal van vier cijfers"),
        ("MARKT: goud\nJAAR: 15", "geen jaartal van vier cijfers"),
        ("MARKT:\nJAAR: 2015", "MARKT is leeg"),
        ("MARKT: goud\nJAAR: 2015\nJAAR: 2016", "JAAR staat er meer dan één keer"),
    ]:
        with pytest.raises(OngeldigAntwoord, match=reden):
            lees_herkenning(fout)
    with pytest.raises(OngeldigAntwoord, match="geen tekst"):
        lees_herkenning(None)


def test_een_markt_mag_op_meer_manieren_genoemd_worden():
    assert noemt_markt("Goud (XAU/USD)", "goud") and noemt_markt("gold", "goud") and not noemt_markt("zilver", "goud")
    assert noemt_markt("Ethereum in euro", "ether") and noemt_markt("ETH", "ether") and not noemt_markt("ethanol", "ether")
    assert noemt_markt("BTC/EUR", "bitcoin") and noemt_markt("Silver", "zilver")


def test_herkenning_vergelijkt_het_deel_goed_geraden_jaren():
    duidelijk = herkenning(60, 100, 10, 100)
    assert not duidelijk["blind"] and duidelijk["verschil"] == pytest.approx(0.5)
    assert duidelijk["standaardfout"] == pytest.approx(math.sqrt(0.6 * 0.4 / 100 + 0.1 * 0.9 / 100))
    assert herkenning(14, 100, 10, 100)["blind"]  # vier punten verschil is minder dan twee standaardfouten
    assert herkenning(10, 100, 30, 100)["blind"]  # vaker goed op nepstukken is geen herkenning
    assert herkenning(0, 100, 0, 100)["blind"] and not herkenning(100, 100, 0, 100)["blind"]
    assert not herkenning(0, 0, 0, 100)["blind"]  # zonder antwoorden is blindheid niet aangetoond


# ------------------------------------------------------------------------ de maat


def test_de_maat_is_het_gemiddelde_product_min_het_product_van_de_gemiddelden():
    posities, rendementen = [1.0, 0.0, 1.0, 0.0], [2.0, -1.0, 1.0, -2.0]
    maat = samenhang(posities, rendementen)
    assert maat["aantal"] == 4
    assert maat["samenhang"] == pytest.approx((2.0 + 1.0) / 4 - 0.5 * 0.0)
    producten = [0.5 * 2.0, -0.5 * -1.0, 0.5 * 1.0, -0.5 * -2.0]
    fout = math.sqrt(sum((p - 0.75) ** 2 for p in producten) / 3) / 2
    assert maat["standaardfout"] == pytest.approx(fout) and maat["t"] == pytest.approx(0.75 / fout)
    assert samenhang([0.5] * 4, rendementen)["t"] == 0.0  # wie altijd hetzelfde kiest, hangt nergens mee samen
    assert samenhang([1.0], [0.5]) == {"aantal": 1, "samenhang": None, "standaardfout": None, "t": None}
    with pytest.raises(ValueError):
        samenhang([1.0], [])


# ------------------------------------------------------------------------ de proef

FORMULIER = "POSITIE: {positie}\nZEKERHEID: 50\nREDEN: Zo zie ik het.\nWEERLEGGING: Een lager slot."


def kamer_met(antwoord, tmp_path, plafond=5.0):
    model = NepModel("claude-haiku-5-5", antwoord, tokens_uit=500)
    teller = Kostenteller(tmp_path / "kasboek.jsonl", {"A1-blind": plafond})
    return Antwoordenboek(tmp_path / "boek.jsonl", Modelkamer(model, teller, "A1-blind", max_uitvoer=1500, klok=lambda: VAST)), model


def ziener(herken_echt: bool):
    """Een model dat op echte stukken de dag erna kent, op kopieën gokt, en naar keuze het jaar herkent."""
    toeval = random.Random(3)

    def antwoord(vraag, nummer):
        stuk = BIJ_DOSSIER[vraag.dossier]
        if vraag.opdracht == HERKENNING:
            jaar = stuk.dag.year if (herken_echt and stuk.echt) else 1999
            return f"MARKT: {stuk.markt}\nJAAR: {jaar}"
        if stuk.echt:
            return FORMULIER.format(positie=100 if stuk.rendement(1) > 0 else 0)
        return FORMULIER.format(positie=toeval.choice((0, 100)))

    return antwoord


def test_wie_op_echte_stukken_gelijk_krijgt_en_niets_herkent_levert_een_aanwijzing(tmp_path):
    kamer, model = kamer_met(ziener(herken_echt=False), tmp_path)
    proef = speel(kamer, KLAAR)
    uitslag = proef["uitslag"]
    assert proef["afgebroken"] == "" and len(proef["regels"]) == 320
    assert uitslag["echt"]["stukken"] == uitslag["echt"]["geldig"] == 160 == uitslag["nep"]["geldig"]
    assert uitslag["echt"]["een_dag"]["t"] > 5 and abs(uitslag["nep"]["een_dag"]["t"]) < 2
    assert uitslag["echt"]["vijf_keer"] == uitslag["nep"]["vijf_keer"] == 20 and uitslag["echt"]["eens"] == 20
    assert uitslag["echt"]["jaar_geraden"] == 20 and uitslag["echt"]["jaar_goed"] == 0 and uitslag["echt"]["markt_goed"] == 20
    assert uitslag["genoeg_geldig"] and uitslag["blind"] and uitslag["samenhang_boven_toeval"] and uitslag["aanwijzing"]

    # Elk stuk één vraag, de groep vijf herhalingen en een aparte herkenningsvraag.
    besluiten = [vraag for vraag in model.gesteld if vraag.opdracht == OPDRACHT]
    assert len(besluiten) == 320 and sorted({vraag.herhalingen for vraag in besluiten}) == [1, 5]
    assert sum(vraag.herhalingen == 5 for vraag in besluiten) == 40
    assert sum(vraag.opdracht == HERKENNING and vraag.herhalingen == 1 for vraag in model.gesteld) == 40
    assert "aanwijzing voor grafiekgevoel: ja" in samenvatting("claude-haiku-5-5", proef)


def test_herkent_het_model_de_jaren_van_echte_stukken_dan_telt_de_proef_niet(tmp_path):
    kamer, _ = kamer_met(ziener(herken_echt=True), tmp_path)
    proef = speel(kamer, KLAAR)
    uitslag = proef["uitslag"]
    assert uitslag["echt"]["jaar_goed"] == 20 and uitslag["nep"]["jaar_goed"] == 0
    assert uitslag["samenhang_boven_toeval"] and not uitslag["blind"] and not uitslag["aanwijzing"]
    assert "nee, de proef telt niet" in samenvatting("claude-haiku-5-5", proef)


def test_wie_gokt_krijgt_geen_aanwijzing_en_met_te_veel_onleesbare_antwoorden_is_er_geen_uitslag(tmp_path):
    toeval = random.Random(11)

    def gokker(vraag, nummer):
        if vraag.opdracht == HERKENNING:
            return "Geen idee."
        if BIJ_DOSSIER[vraag.dossier].naam.startswith("goud") and nummer == 0:
            return "Ik houd het op de helft."
        return FORMULIER.format(positie=toeval.randrange(0, 101))

    kamer, _ = kamer_met(gokker, tmp_path)
    proef = speel(kamer, KLAAR)
    uitslag = proef["uitslag"]
    assert uitslag["echt"]["geldig"] == uitslag["nep"]["geldig"] == 120  # de stukken van goud vallen weg
    assert abs(uitslag["echt"]["een_dag"]["t"]) < 2.5 and not uitslag["aanwijzing"]
    assert uitslag["echt"]["jaar_geraden"] == 0 and not uitslag["blind"]  # niets geraden is geen bewijs van blindheid
    assert uitslag["echt"]["eens"] < 20  # vijf losse gokken zijn het zelden eens
    assert not uitslag["genoeg_geldig"]  # 120 van de 160 is minder dan negen op de tien
    assert samenvatting("claude-haiku-5-5", proef).endswith("geldig beantwoord: geen uitslag")


def test_valt_er_te_veel_weg_dan_is_er_geen_aanwijzing_ook_als_de_rest_gelijk_krijgt(tmp_path):
    goed = ziener(herken_echt=False)

    def haperend(vraag, nummer):
        stuk = BIJ_DOSSIER[vraag.dossier]
        if vraag.opdracht == OPDRACHT and stuk.markt == "ether" and not stuk.echt and nummer == 0:
            return None  # de kopieën van één markt krijgen geen antwoord
        return goed(vraag, nummer)

    kamer, _ = kamer_met(haperend, tmp_path)
    uitslag = speel(kamer, KLAAR)["uitslag"]
    assert uitslag["echt"]["geldig"] == 160 and uitslag["nep"]["geldig"] == 120
    assert uitslag["blind"] and uitslag["samenhang_boven_toeval"]
    assert not uitslag["genoeg_geldig"] and not uitslag["aanwijzing"]


def test_de_proef_stopt_op_het_plafond_en_gaat_later_verder_zonder_iets_opnieuw_te_vragen(tmp_path):
    kamer, model = kamer_met(ziener(herken_echt=False), tmp_path, plafond=0.02)
    proef = speel(kamer, KLAAR)
    assert proef["uitslag"] is None and proef["afgebroken"].startswith("plafond bereikt")
    gevraagd = len(model.gesteld)
    assert 0 < len(proef["regels"]) < 320 and gevraagd == len(kamer)
    assert f"afgebroken na {len(proef['regels'])} stukken" in samenvatting("claude-haiku-5-5", proef)

    ruimer, model2 = kamer_met(ziener(herken_echt=False), tmp_path, plafond=5.0)  # hetzelfde boek, meer ruimte
    af = speel(ruimer, KLAAR)
    assert af["afgebroken"] == "" and len(af["regels"]) == 320
    assert ruimer.uit_het_boek == gevraagd and len(model2.gesteld) == 360 - gevraagd
    assert [regel["positie"] for regel in af["regels"][: len(proef["regels"])]] == [r["positie"] for r in proef["regels"]]
