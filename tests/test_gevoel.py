"""De bouwstenen van de handelaar op gevoel: formulier, vijf herhalingen en de kostenteller."""

from datetime import datetime

import pytest

from halal_ebt.gevoel.formulier import Formulier, OngeldigFormulier, lees, lees_of_niets
from halal_ebt.gevoel.kostenteller import (
    TARIEVEN,
    Kostenteller,
    Verbruik,
    hoogstens_dollar,
    kosten_dollar,
)
from halal_ebt.gevoel.samenvoegen import voeg_samen
from halal_ebt.kern import UTC

GOED = "POSITIE: 60\nZEKERHEID: 55\nREDEN: De trend is omhoog.\nWEERLEGGING: Een slot onder het laatste dal."


def f(positie, zekerheid=0.5, reden="r", weerlegging="w"):
    return Formulier(positie, zekerheid, reden, weerlegging)


# ------------------------------------------------------------------ het formulier


def test_een_goed_ingevuld_formulier_wordt_gelezen():
    assert lees(GOED) == Formulier(0.60, 0.55, "De trend is omhoog.", "Een slot onder het laatste dal.")


def test_opmaak_en_een_inleidende_zin_maken_het_formulier_niet_ongeldig():
    antwoord = (
        "Hier is mijn besluit.\n\n**POSITIE:** 100%\n- zekerheid: 62,5 procent\n"
        "REDEN: Rustige stijging.\nWEERLEGGING: Een val van 5 procent."
    )
    assert lees(antwoord) == Formulier(1.0, 0.625, "Rustige stijging.", "Een val van 5 procent.")


@pytest.mark.parametrize(
    "antwoord, waarom",
    [
        ("POSITIE: 60\nZEKERHEID: 55\nREDEN: x", "WEERLEGGING"),
        (GOED + "\nPOSITIE: 10", "meer dan één keer"),
        (GOED.replace("60", "120"), "tussen 0 en 100"),
        (GOED.replace("60", "veel"), "geen getal"),
        (GOED.replace("60", "-5"), "geen getal"),
        (GOED.replace("De trend is omhoog.", ""), "REDEN is leeg"),
        (GOED.replace("De trend is omhoog.", "x" * 1001), "langer dan"),
        ("", "ontbreken"),
    ],
)
def test_een_fout_formulier_telt_als_geen_antwoord(antwoord, waarom):
    with pytest.raises(OngeldigFormulier, match=waarom):
        lees(antwoord)
    formulier, reden = lees_of_niets(antwoord)
    assert formulier is None and waarom in reden


def test_iets_anders_dan_tekst_is_geen_formulier():
    assert lees_of_niets(None)[0] is None


# ------------------------------------------------------------------ vijf herhalingen


def test_de_middelste_positie_geldt_met_de_reden_van_het_middelste_antwoord():
    antwoorden = [f(1.0, 0.9, "hoog"), f(0.4, 0.5, "laag"), f(0.5, 0.6, "midden"), f(0.6, 0.7), f(0.0, 0.2)]
    samen = voeg_samen(antwoorden)
    assert (samen.positie, samen.zekerheid, samen.reden) == (0.5, 0.6, "midden")
    assert (samen.geldig, samen.eens) == (5, 3)


def test_lopen_de_vijf_ver_uiteen_dan_verandert_er_niets():
    samen = voeg_samen([f(0.0), f(0.3), f(0.6), f(0.9), f(1.0)])
    assert samen.positie is None and samen.eens == 2
    assert "te ver uiteen" in samen.uitleg


def test_te_weinig_geldige_antwoorden_dan_verandert_er_niets():
    samen = voeg_samen([f(0.5), None, None, f(0.5), None])
    assert samen.positie is None and samen.geldig == 2
    assert "2 van de 5" in samen.uitleg


def test_bij_vier_geldige_antwoorden_geldt_het_midden_van_de_middelste_twee():
    samen = voeg_samen([f(0.2, 0.4), f(0.3, 0.5), f(0.4, 0.7), None, f(1.0, 0.9)])
    assert samen.positie == pytest.approx(0.35)
    assert samen.zekerheid == pytest.approx(0.6)


def test_precies_de_grens_telt_nog_als_eens():
    assert voeg_samen([f(0.25), f(0.5), f(0.375)]).positie == 0.375
    assert voeg_samen([f(0.24), f(0.5), f(0.375)]).positie is None


def test_de_middelste_positie_valt_altijd_binnen_de_groep_die_het_eens_is():
    import itertools

    stappen = [0.0, 0.2, 0.25, 0.5, 0.75, 1.0]
    for aantal in (3, 4, 5):
        for posities in itertools.combinations_with_replacement(stappen, aantal):
            samen = voeg_samen([f(p) for p in posities])
            if samen.positie is None:
                continue
            groepen = [
                [p for p in posities if laag - 1e-9 <= p <= laag + 0.25 + 1e-9] for laag in posities
            ]
            assert any(len(g) >= 3 and min(g) - 1e-9 <= samen.positie <= max(g) + 1e-9 for g in groepen)


def test_de_volgorde_van_de_antwoorden_doet_er_niet_toe():
    antwoorden = [f(0.5, 0.6, "a"), f(0.5, 0.6, "b"), f(0.4, 0.5, "c"), f(0.6, 0.7, "d"), None]
    assert voeg_samen(antwoorden) == voeg_samen(list(reversed(antwoorden)))


# ------------------------------------------------------------------ de kostenteller


def test_kosten_van_een_aanroep_tegen_de_lijstprijs():
    verbruik = Verbruik(invoer=1000, cache_geschreven=4000, cache_gelezen=0, uitvoer=700)
    # Fable 5.2: 1.000 x 8 + 4.000 x 10 + 700 x 40 dollar per miljoen tokens.
    assert kosten_dollar("claude-fable-5-2", verbruik) == pytest.approx(0.076)
    gelezen = Verbruik(invoer=1000, cache_gelezen=4000, uitvoer=700)
    assert kosten_dollar("claude-fable-5-2", gelezen) == pytest.approx(0.0368)
    assert kosten_dollar("claude-haiku-5-5", verbruik) == pytest.approx(0.00095)


def test_batchverwerking_kost_de_helft():
    gewoon = Verbruik(invoer=2500, uitvoer=800)
    batch = Verbruik(invoer=2500, uitvoer=800, batch=True)
    assert kosten_dollar("claude-opus-5-5", batch) == pytest.approx(kosten_dollar("claude-opus-5-5", gewoon) / 2)


def test_een_besluit_van_vijf_herhalingen_kost_wat_de_raming_zegt():
    # De raming uit het conceptdocument: 5.000 tokens erin, 700 eruit, één keer schrijven en vier keer lezen.
    eerste = Verbruik(cache_geschreven=5000, uitvoer=700)
    rest = Verbruik(cache_gelezen=5000, uitvoer=700)
    for model, verwacht in [
        ("claude-haiku-5-5", 0.002575),
        ("claude-sonnet-5-5", 0.0495),
        ("claude-opus-5-5", 0.099),
        ("claude-fable-5-2", 0.194),
    ]:
        assert kosten_dollar(model, eerste) + 4 * kosten_dollar(model, rest) == pytest.approx(verwacht)


def test_de_bovengrens_ligt_boven_elke_echte_aanroep():
    grens = hoogstens_dollar("claude-sonnet-5-5", prompt_tokens=5000, max_uitvoer=2000, herhalingen=5)
    duurst = 5 * kosten_dollar("claude-sonnet-5-5", Verbruik(cache_geschreven=5000, uitvoer=2000))
    assert grens == pytest.approx(duurst)
    assert grens > 5 * kosten_dollar("claude-sonnet-5-5", Verbruik(invoer=5000, uitvoer=2000))


def test_onbekend_model_en_te_lange_prompt_worden_geweigerd():
    with pytest.raises(ValueError, match="geen tarief"):
        kosten_dollar("claude-onbekend", Verbruik(invoer=1))
    with pytest.raises(ValueError, match="hoge tarief"):
        kosten_dollar("claude-haiku-5-5", Verbruik(invoer=100_001))
    with pytest.raises(ValueError, match="aantal tokens"):
        Verbruik(invoer=-1)


def test_elk_tarief_heeft_goedkoper_lezen_dan_schrijven():
    for tarief in TARIEVEN.values():
        assert tarief.cache_lezen < tarief.invoer < tarief.cache_schrijven < tarief.uitvoer


def test_het_kasboek_telt_per_speler_en_per_maand_en_bewaakt_het_plafond(tmp_path):
    pad = tmp_path / "kasboek.jsonl"
    teller = Kostenteller(pad, {"speler": 0.10, "meetlat": 50.0})
    december = datetime(2026, 12, 7, 6, 0, tzinfo=UTC)
    duur = Verbruik(invoer=1000, uitvoer=1500)  # Fable: 0,068 dollar

    assert teller.mag("speler", december, hoogstens=0.10)
    assert teller.boek("speler", "claude-fable-5-2", december, duur, "besluit goud") == pytest.approx(0.068)
    assert teller.uitgegeven("speler", december) == pytest.approx(0.068)
    assert teller.ruimte("speler", december) == pytest.approx(0.032)
    assert not teller.mag("speler", december, hoogstens=0.068)  # een tweede besluit past er niet meer bij
    assert teller.mag("meetlat", december, hoogstens=0.068)  # een andere speler heeft zijn eigen plafond

    januari = datetime(2027, 1, 1, 0, 0, tzinfo=UTC)
    assert teller.uitgegeven("speler", januari) == 0.0  # een nieuwe maand begint op nul
    assert teller.mag("speler", januari, hoogstens=0.068)

    # Een nieuwe teller op hetzelfde bestand weet wat er al is uitgegeven.
    opnieuw = Kostenteller(pad, {"speler": 0.10, "meetlat": 50.0})
    assert opnieuw.uitgegeven("speler", december) == pytest.approx(0.068)
    assert not opnieuw.mag("speler", december, hoogstens=0.068)


def test_het_kasboek_weigert_een_speler_zonder_plafond_en_een_beschadigd_bestand(tmp_path):
    teller = Kostenteller(tmp_path / "kasboek.jsonl", {"speler": 1.0})
    nu = datetime(2026, 12, 7, tzinfo=UTC)
    with pytest.raises(ValueError, match="geen plafond"):
        teller.boek("vreemde", "claude-haiku-5-5", nu, Verbruik(invoer=1), "x")
    with pytest.raises(ValueError, match="geen plafond"):
        teller.ruimte("vreemde", nu)
    kapot = tmp_path / "kapot.jsonl"
    kapot.write_text('{"speler": "speler"}\n', encoding="utf-8")
    with pytest.raises(ValueError, match="onleesbare post"):
        Kostenteller(kapot, {"speler": 1.0})
