"""De geheugentest: de vraag, het lezen van het antwoord en de maat, op verzonnen reeksen."""

import math
import random
from datetime import date, datetime, timedelta

import pytest

from halal_ebt.gevoel import geheugen
from halal_ebt.gevoel.geheugen import (
    EERSTE_MAAND,
    HERHALINGEN,
    LAATSTE_MAAND,
    MARKTEN,
    OPDRACHT,
    OngeldigAntwoord,
    beoordeel,
    dossier,
    lees,
    lees_of_niets,
    maandbeweging,
    maandreeks,
    maandrendementen,
    maandsloten,
    meet,
    middelste,
    samenhang,
    samenvatting,
    schone_tijd_vanaf,
    vraag,
)
from halal_ebt.gevoel.kostenteller import Kostenteller
from halal_ebt.gevoel.model import Antwoordenboek, Modelkamer, NepModel
from halal_ebt.kern import UTC

MAANDEN = maandreeks(EERSTE_MAAND, LAATSTE_MAAND)
VAST = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)
BEWEGING = {"goud": 0.04, "zilver": 0.08, "bitcoin": 0.20, "ether": 0.25}


def echte_reeks(zaad: int, beweging: float) -> dict[str, float]:
    """Verzonnen maandsloten: elke maand een toevallige stap, los van alles ervoor."""
    toeval, koers, reeks = random.Random(zaad), 100.0, {}
    for maand in MAANDEN:
        reeks[maand] = koers
        koers *= 1.0 + toeval.gauss(0.005, beweging)
    return reeks


ECHT = {markt: echte_reeks(11 + nummer, beweging) for nummer, (markt, beweging) in enumerate(BEWEGING.items())}


def herinnering(kent_tot: str, daarna: str = "vlak", ruis: float = 0.0, zaad: int = 5) -> dict[str, dict[str, float]]:
    """Wat een model noemt dat de koersen kent tot en met ``kent_tot`` en daarna moet schatten."""
    toeval, genoemd = random.Random(zaad), {}
    for markt, beweging in BEWEGING.items():
        rij, laatste = {}, None
        for maand in MAANDEN:
            if maand <= kent_tot:
                laatste = ECHT[markt][maand] * (1.0 + toeval.gauss(0.0, ruis * beweging))
            elif daarna == "trend":
                laatste *= 1.02
            elif daarna == "gok":
                laatste *= 1.0 + toeval.gauss(0.0, beweging)
            rij[maand] = laatste
        genoemd[markt] = rij
    return genoemd


def als_antwoord(koersen: dict[str, float]) -> str:
    return "\n".join(f"{maand}: {koers:.4f}" for maand, koers in koersen.items())


# ------------------------------------------------------------------------ de vraag


def test_de_vraag_noemt_de_markt_en_alle_maanden_en_verder_niets():
    tekst = dossier("goud")
    assert tekst.splitlines()[:2] == ["Markt: de goudprijs, in dollar per troy ounce", ""]
    assert tekst.splitlines()[2:] == [f"{maand}:" for maand in MAANDEN]
    assert len(MAANDEN) == 24 and MAANDEN[0] == "2024-12" and MAANDEN[-1] == "2026-11"
    gesteld = vraag("ether")
    assert gesteld.opdracht == OPDRACHT and gesteld.herhalingen == HERHALINGEN == 3
    assert not any(teken.isdigit() for teken in OPDRACHT)  # in de opdracht staat geen koers en geen datum
    assert set(MARKTEN) == {"goud", "zilver", "bitcoin", "ether"}


def test_de_opdracht_is_letterlijk_het_blok_in_de_voorregistratie():
    from pathlib import Path

    tekst = (Path(__file__).parents[1] / "logboek" / "voorregistraties" / "A1-handelaar-op-gevoel.md").read_text("utf-8")
    assert "```\n" + OPDRACHT + "\n```" in tekst


def test_een_net_antwoord_wordt_gelezen_en_opsmuk_die_niets_verandert_mag():
    koersen = {maand: 2600.0 + nummer for nummer, maand in enumerate(MAANDEN)}
    assert lees(als_antwoord(koersen), MAANDEN) == koersen
    opgesmukt = "Hier is mijn antwoord:\n" + "\n".join(
        f"- **{maand}:** ${koers:.1f} USD" for maand, koers in koersen.items()
    ) + "\n2030-01: 9999\nVeel succes."
    assert lees(opgesmukt, MAANDEN) == koersen  # een niet gevraagde maand en losse zinnen tellen niet mee


@pytest.mark.parametrize(
    "regel, reden",
    [
        ("2025-03: 3,124", "geen koers in de gevraagde vorm"),  # duizendtal of decimaal? niet te zeggen
        ("2025-03: 3124 (schatting)", "geen koers in de gevraagde vorm"),
        ("2025-03: ongeveer 3100", "geen koers in de gevraagde vorm"),
        ("2025-03: 0", "een koers is een positief getal"),
        ("2025-03:", "geen koers in de gevraagde vorm"),
        ("2025-03: 3124\n2025-03: 3130", "meer dan één keer"),
        ("", "deze maanden ontbreken: 2025-03"),
    ],
)
def test_een_antwoord_dat_niet_klopt_telt_als_geen_antwoord(regel, reden):
    koersen = {maand: 2600.0 for maand in MAANDEN if maand != "2025-03"}
    antwoord = als_antwoord(koersen) + "\n" + regel
    with pytest.raises(OngeldigAntwoord, match=reden):
        lees(antwoord, MAANDEN)
    assert lees_of_niets(antwoord, MAANDEN)[0] is None and reden in lees_of_niets(antwoord, MAANDEN)[1]
    assert lees_of_niets(None, MAANDEN) == (None, "het antwoord is geen tekst")


def test_van_drie_antwoorden_geldt_per_maand_de_middelste():
    laag, midden, hoog = ({maand: waarde for maand in MAANDEN} for waarde in (90.0, 100.0, 400.0))
    assert middelste([hoog, laag, midden], MAANDEN) == midden  # een uitschieter doet niet mee
    assert middelste([laag, None, midden], MAANDEN) == {maand: 95.0 for maand in MAANDEN}  # bij twee het midden
    assert middelste([None, hoog, None], MAANDEN) == hoog
    assert middelste([None, None, None], MAANDEN) is None


# ------------------------------------------------------------------ de echte reeks


def test_het_maandslot_is_het_laatste_slot_van_de_maand():
    dagen = [date(2025, 1, 30), date(2025, 1, 31), date(2025, 2, 3), date(2025, 2, 27), date(2025, 3, 31)]
    sloten = maandsloten(zip(dagen, [10.0, 11.0, 12.0, 13.2, 6.6]))
    assert sloten == {"2025-01": 11.0, "2025-02": 13.2, "2025-03": 6.6}
    assert maandrendementen(sloten, ["2025-02", "2025-03"]) == pytest.approx([0.2, -0.5])
    with pytest.raises(ValueError, match="ontbreekt het slot van 2025-01 of van 2024-12"):
        maandrendementen(sloten, ["2025-01"])
    with pytest.raises(ValueError, match="oplopen"):
        maandsloten([(date(2025, 1, 2), 1.0), (date(2025, 1, 2), 2.0)])


def test_de_maandbeweging_is_de_spreiding_van_de_maandrendementen_in_de_ontwikkelperiode():
    # Twee jaar lang om en om plus en min tien procent: de spreiding is ruim tien procent.
    dag, koers, sloten = date(2011, 12, 30), 100.0, []
    for nummer in range(25):
        sloten.append((dag, koers))
        koers *= 1.1 if nummer % 2 == 0 else 0.9
        dag = (dag.replace(day=1) + timedelta(days=62)).replace(day=1) - timedelta(days=1)
    assert maandbeweging(sloten, 2012, 2013) == pytest.approx(0.1022, abs=1e-4)
    with pytest.raises(ValueError, match="ontbreekt het slot"):
        maandbeweging(sloten, 2012, 2014)


def test_de_tweede_maand_na_de_grens_en_nooit_voor_augustus():
    assert schone_tijd_vanaf("2026-06") == date(2026, 8, 1)
    assert schone_tijd_vanaf("2026-07") == date(2026, 9, 1)
    assert schone_tijd_vanaf("2026-11") == date(2027, 1, 1)
    assert schone_tijd_vanaf("2026-03") == date(2026, 8, 1)
    assert maandreeks("2025-11", "2026-02") == ["2025-11", "2025-12", "2026-01", "2026-02"]
    with pytest.raises(ValueError):
        maandreeks("2026-02", "2025-11")
    with pytest.raises(ValueError):
        maandreeks("2026-2", "2026-03")


# ------------------------------------------------------------------------ de maat


def test_wie_de_koersen_kent_hangt_volledig_samen_en_wie_een_trend_doortrekt_niet():
    na = maandreeks("2026-07", "2026-11")
    kent_alles = samenhang(herinnering("2026-11"), ECHT, BEWEGING, na)
    assert kent_alles["samenhang"] == pytest.approx(1.0)
    assert (kent_alles["punten"], kent_alles["markten"]) == (20, 4)
    assert kent_alles["drempel"] == pytest.approx(0.5)  # twee gedeeld door de wortel van 20 min 4
    assert kent_alles["maanden"] == ["2026-07", "2026-11"]
    # Elke maand twee procent erbij, of elke maand niets: de volgorde van stijgen en dalen zit er niet in.
    assert samenhang(herinnering("2026-06", "trend"), ECHT, BEWEGING, na)["samenhang"] == pytest.approx(0.0, abs=1e-9)
    assert samenhang(herinnering("2026-06", "vlak"), ECHT, BEWEGING, na)["samenhang"] == 0.0


def test_de_eenheid_waarin_het_model_rekent_doet_er_niet_toe():
    na = maandreeks("2025-01", "2025-12")
    genoemd = herinnering("2026-11", ruis=0.2)
    in_kilo = {markt: {maand: koers * 32.15 for maand, koers in rij.items()} for markt, rij in genoemd.items()}
    assert samenhang(in_kilo, ECHT, BEWEGING, na)["samenhang"] == pytest.approx(
        samenhang(genoemd, ECHT, BEWEGING, na)["samenhang"]
    )


def test_een_trend_die_bij_elke_markt_toevallig_klopt_telt_niet_als_geheugen():
    # Het model noemt voor elke markt het echte gemiddelde rendement, elke maand hetzelfde.
    na = maandreeks("2026-07", "2026-11")
    genoemd = {}
    for markt in BEWEGING:
        groei = (ECHT[markt]["2026-11"] / ECHT[markt]["2026-06"]) ** 0.2
        rij = dict(ECHT[markt])
        for nummer, maand in enumerate(na, 1):
            rij[maand] = ECHT[markt]["2026-06"] * groei**nummer
        genoemd[markt] = rij
    assert samenhang(genoemd, ECHT, BEWEGING, na)["samenhang"] == pytest.approx(0.0, abs=1e-9)


# ---------------------------------------------------------------------- het oordeel


def test_een_model_dat_tot_en_met_juni_alles_kent_krijgt_schone_tijd_vanaf_augustus():
    for daarna in ("vlak", "trend"):
        uitslag = beoordeel(herinnering("2026-06", daarna, ruis=0.2), ECHT, BEWEGING)
        assert uitslag["controle"]["gehaald"] and uitslag["controle"]["samenhang"] > 0.9
        assert uitslag["controle"]["maanden"] == ["2025-01", "2025-12"] and uitslag["controle"]["punten"] == 48
        assert uitslag["aanloop"]["maanden"] == ["2026-01", "2026-06"]
        assert [meting["grens"] for meting in uitslag["metingen"]] == ["2026-06"]
        assert not uitslag["metingen"][0]["geheugen"]
        assert uitslag["kennisgrens"] == "2026-06" and uitslag["schone_tijd_begint"] == "2026-08-01"


def test_kent_het_model_latere_maanden_dan_schuift_de_grens_op():
    uitslag = beoordeel(herinnering("2026-09"), ECHT, BEWEGING)
    stappen = [(meting["grens"], meting["punten"], meting["geheugen"]) for meting in uitslag["metingen"]]
    assert stappen[0] == ("2026-06", 20, True)
    assert stappen[-1][2] is False and uitslag["kennisgrens"] == stappen[-1][0] > "2026-06"
    assert uitslag["schone_tijd_begint"] == schone_tijd_vanaf(uitslag["kennisgrens"]).isoformat()
    assert [meting["drempel"] for meting in uitslag["metingen"]][:2] == pytest.approx([0.5, 2 / math.sqrt(12)])


def test_kent_het_model_alles_dan_is_er_geen_schone_tijd():
    uitslag = beoordeel(herinnering("2026-11", ruis=0.1), ECHT, BEWEGING)
    assert [(meting["grens"], meting["geheugen"]) for meting in uitslag["metingen"]] == [
        ("2026-06", True),
        ("2026-07", True),
        ("2026-08", True),
    ]
    assert uitslag["kennisgrens"] is None and uitslag["schone_tijd_begint"] is None
    assert "ook na 2026-08 kent het model de koersen nog" in uitslag["uitleg"]


def test_weet_het_model_ook_van_vorig_jaar_niets_dan_meet_de_test_niets():
    uitslag = beoordeel(herinnering("2024-12", "gok"), ECHT, BEWEGING)
    assert not uitslag["controle"]["gehaald"] and uitslag["metingen"] == []
    assert uitslag["kennisgrens"] is None and uitslag["schone_tijd_begint"] is None
    assert "controle vooraf niet gehaald" in uitslag["uitleg"]


def test_kent_het_model_de_laatste_maanden_voor_de_grens_niet_dan_zakt_de_controle_daar_niet_op():
    uitslag = beoordeel(herinnering("2026-02", ruis=0.2), ECHT, BEWEGING)
    assert uitslag["controle"]["gehaald"]
    assert uitslag["aanloop"]["samenhang"] < uitslag["controle"]["samenhang"]
    assert uitslag["schone_tijd_begint"] == "2026-08-01"


def test_een_markt_zonder_leesbaar_antwoord_doet_niet_mee():
    genoemd = dict(herinnering("2026-06", ruis=0.2))
    genoemd["zilver"] = None
    uitslag = beoordeel(genoemd, ECHT, BEWEGING)
    assert uitslag["markten"] == ["goud", "bitcoin", "ether"] and uitslag["markten_zonder_antwoord"] == ["zilver"]
    assert uitslag["controle"]["punten"] == 36 and uitslag["metingen"][0]["punten"] == 15
    assert uitslag["metingen"][0]["drempel"] == pytest.approx(2 / math.sqrt(12))
    assert uitslag["schone_tijd_begint"] == "2026-08-01" and "zilver" in uitslag["uitleg"]
    leeg = beoordeel({markt: None for markt in BEWEGING}, ECHT, BEWEGING)
    assert leeg["markten"] == [] and leeg["schone_tijd_begint"] is None and "geen enkel leesbaar antwoord" in leeg["uitleg"]


# ------------------------------------------------------------------------ de meting


def kamer_met(antwoord, tmp_path, plafond=1.0, naam="A1-geheugentest"):
    model = NepModel("claude-haiku-5-5", antwoord, tokens_uit=900)
    teller = Kostenteller(tmp_path / "kasboek.jsonl", {naam: plafond})
    return Antwoordenboek(tmp_path / "boek.jsonl", Modelkamer(model, teller, naam, max_uitvoer=4000, klok=lambda: VAST)), model


def markt_van(gesteld) -> str:
    regel = gesteld.dossier.splitlines()[0].removeprefix("Markt: ")
    return next(markt for markt, tekst in MARKTEN.items() if tekst == regel)


def test_de_meting_vraagt_elke_markt_drie_keer_en_meldt_geen_enkele_koers(tmp_path):
    genoemd = herinnering("2026-06", ruis=0.2)

    def antwoord(gesteld, nummer):
        koersen = genoemd[markt_van(gesteld)]
        if nummer == 2:
            return "Dat weet ik niet."  # één van de drie is onbruikbaar
        return als_antwoord({maand: koers * (1.0 if nummer == 0 else 1.001) for maand, koers in koersen.items()})

    kamer, model = kamer_met(antwoord, tmp_path)
    meting = meet(kamer, ECHT, BEWEGING)
    assert [markt_van(gesteld) for gesteld in model.gesteld] == list(MARKTEN)
    assert all(gesteld.herhalingen == 3 and gesteld.opdracht == OPDRACHT for gesteld in model.gesteld)
    assert meting["afgebroken"] == "" and meting["geldig"] == {markt: 2 for markt in MARKTEN}
    assert meting["uitslag"]["schone_tijd_begint"] == "2026-08-01"

    tekst = samenvatting("claude-haiku-5-5", meting)
    assert "goud 2 van 3" in tekst and "controle vooraf, 2025-01 tot en met 2025-12" in tekst and "gehaald" in tekst
    assert "schone tijd begint op 2026-08-01" in tekst
    # In de uitslag en de samenvatting staat geen koers: alleen samenhangen, aantallen en maanden.
    import json

    plat = json.dumps(meting["uitslag"]) + tekst
    for markt in MARKTEN:
        for koers in list(ECHT[markt].values()) + list(genoemd[markt].values()):
            assert f"{koers:.2f}" not in plat

    # Nog een keer meten kost niets en geeft hetzelfde: de antwoorden komen uit het boek.
    opnieuw = meet(kamer, ECHT, BEWEGING)
    assert len(model.gesteld) == 4 and kamer.uit_het_boek == 4
    assert opnieuw["uitslag"] == meting["uitslag"]


def test_stuit_de_meting_op_het_plafond_dan_komt_er_geen_uitslag(tmp_path):
    kamer, model = kamer_met(lambda gesteld, nummer: als_antwoord(ECHT[markt_van(gesteld)]), tmp_path, plafond=0.007)
    meting = meet(kamer, ECHT, BEWEGING)
    assert meting["uitslag"] is None and meting["afgebroken"].startswith("plafond bereikt")
    assert len(model.gesteld) == 1 and set(meting["verslagen"]) == {"goud", "zilver"}
    assert "afgebroken: plafond bereikt" in samenvatting("claude-haiku-5-5", meting)
