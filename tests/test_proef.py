"""De proefmeting, met een nepmodel: de ladder van denkniveaus en het eigen plafond van de meting."""

from datetime import datetime

import pytest

from halal_ebt.gevoel.dossier import DAGEN, WEKEN
from halal_ebt.gevoel.model import NepModel
from halal_ebt.gevoel.proef import DEELNEMERS, Deelnemer, meet, proefdossiers, samenvatting
from halal_ebt.kern import UTC

VAST = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)
GOED = "POSITIE: 60\nZEKERHEID: 55\nREDEN: Zo zie ik het.\nWEERLEGGING: Een lager slot."
FABLE = Deelnemer("A2", "claude-fable-5-2", maandplafond_euro=45.0, proefplafond_dollar=3.00, dossiers=1)


def maker(uitvoer_per_niveau: dict[str, int], gevraagd: list | None = None, tekst: str = GOED):
    def maak(model, inspanning):
        if gevraagd is not None:
            gevraagd.append((model, inspanning))
        return NepModel(model, lambda vraag, nummer: tekst, tokens_uit=uitvoer_per_niveau[inspanning])

    return maak


def test_de_proefdossiers_hebben_de_volle_lengte_en_bevatten_geen_echte_markt():
    metaal, munt = proefdossiers(2)
    for dossier in (metaal, munt):
        assert dossier.startswith("Markt: een verzonnen markt, in euro\n")
        assert f"Weekslot van de {WEKEN} weken voor de dagkoersen" in dossier
        assert f"Dagslot van de laatste {DAGEN} handelsdagen" in dossier
    assert "Wachttijd: na een koop of verkoop kan de volgende pas 2 handelsdagen later." in metaal
    assert "Je positie nu: 60 procent." in munt and "geen besluit" in munt
    assert proefdossiers(2) == [metaal, munt]  # elke keer letter voor letter hetzelfde


def test_het_standaardniveau_blijft_als_het_onder_het_plafond_past(tmp_path):
    gevraagd = []
    haiku = DEELNEMERS[0]
    uitslag = meet(haiku, maker({"medium": 900}, gevraagd), tmp_path / "kasboek.jsonl", klok=lambda: VAST)
    assert gevraagd == [("claude-haiku-5-5", "medium")]
    assert uitslag["gekozen"] == "medium" and uitslag["afgebroken"] == ""
    (niveau,) = uitslag["niveaus"]
    assert niveau["aanroepen"] == niveau["geldig"] == 10 and niveau["uit_de_cache"] == 8
    assert niveau["uitvoer_hoogste"] == 900 and niveau["max_uitvoer_voorstel"] == 2000
    assert niveau["past"] and niveau["dollar_per_maand"] <= 0.7 * uitslag["maandplafond_dollar"]
    assert niveau["prompt_tokens_hoogste"] <= niveau["bovengrens_tokens_laagste"] and niveau["bovengrens_houdt"]
    assert "gekozen denkniveau: medium" in samenvatting(uitslag)


def test_past_het_niet_dan_gaat_het_telkens_een_niveau_omlaag(tmp_path):
    gevraagd = []
    uitslag = meet(
        FABLE, maker({"high": 3000, "medium": 2000, "low": 600}, gevraagd), tmp_path / "kasboek.jsonl", klok=lambda: VAST
    )
    assert [inspanning for _, inspanning in gevraagd] == ["high", "medium", "low"]
    assert [niveau["past"] for niveau in uitslag["niveaus"]] == [False, False, True]
    assert uitslag["gekozen"] == "low"
    # 5 keer 600 tokens uit tegen 40 dollar per miljoen is 0,12 dollar; de prompt komt daar nog bij.
    laag = uitslag["niveaus"][-1]
    assert 0.12 < laag["dollar_per_besluit"] < 0.20
    assert laag["dollar_per_maand"] == pytest.approx(103 * laag["dollar_per_besluit"])
    assert uitslag["uitgegeven_dollar"] == pytest.approx(sum(niveau["dollar_per_besluit"] for niveau in uitslag["niveaus"]))


def test_past_geen_enkel_niveau_dan_wordt_er_niets_gekozen(tmp_path):
    uitslag = meet(FABLE, maker({"high": 4000, "medium": 4000, "low": 4000}), tmp_path / "kasboek.jsonl", klok=lambda: VAST)
    assert uitslag["gekozen"] is None and len(uitslag["niveaus"]) == 3
    assert all(niveau["afgekapt"] == 5 for niveau in uitslag["niveaus"])
    assert "gekozen denkniveau: geen" in samenvatting(uitslag)


def test_de_meting_stopt_op_haar_eigen_plafond(tmp_path):
    krap = Deelnemer("A2", "claude-fable-5-2", maandplafond_euro=45.0, proefplafond_dollar=1.20, dossiers=1)
    uitslag = meet(krap, maker({"high": 3000, "medium": 2000, "low": 600}), tmp_path / "kasboek.jsonl", klok=lambda: VAST)
    # Eén besluit kan hoogstens ruim een dollar kosten. Na het eerste niveau is er te weinig over voor een tweede.
    assert [niveau["inspanning"] for niveau in uitslag["niveaus"]] == ["high"]
    assert uitslag["gekozen"] is None and uitslag["afgebroken"].startswith("plafond bereikt")
    assert uitslag["uitgegeven_dollar"] <= 1.20


def test_een_niveau_zonder_geldige_formulieren_past_niet_ook_al_is_het_betaalbaar(tmp_path):
    gevraagd = []
    uitslag = meet(
        DEELNEMERS[0],
        maker({"medium": 900, "low": 300}, gevraagd, tekst="Ik denk 60 procent."),
        tmp_path / "kasboek.jsonl",
        klok=lambda: VAST,
    )
    assert [inspanning for _, inspanning in gevraagd] == ["medium", "low"]
    assert [(n["geldig"], n["aanroepen"], n["betaalbaar"], n["bruikbaar"], n["past"]) for n in uitslag["niveaus"]] == [
        (0, 10, True, False, False)
    ] * 2
    assert uitslag["gekozen"] is None


def test_zonder_sleutel_begint_de_meting_niet(tmp_path, monkeypatch, capsys):
    pytest.importorskip("anthropic")
    from halal_ebt.gevoel.claude import SLEUTELNAAM
    from halal_ebt.gevoel.proef import main

    monkeypatch.delenv(SLEUTELNAAM, raising=False)
    assert main(["--uit", str(tmp_path / "proef")]) == 2
    assert SLEUTELNAAM in capsys.readouterr().out
    assert not (tmp_path / "proef" / "kasboek-proef.jsonl").exists()
