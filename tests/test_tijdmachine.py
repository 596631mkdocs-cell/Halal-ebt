"""De tijdmachine: het aparte proces, het dossier, het logbestand en strategieën die zich misdragen."""

import json
import time

import pytest

import hulp
from halal_ebt.kern import Besluit, vaste_json, vingerafdruk
from halal_ebt.kunstdata import toevalspad
from halal_ebt.tijdmachine import StrategieFout, speel
from halal_ebt.wereld import Wereld
from hulp import Script, dagkoers

WILLEKEURIG = "halal_ebt.regels.tegenstanders:Willekeurig"
DRIE_DAGEN = [dagkoers(1, 100, 100), dagkoers(2, 110, 120), dagkoers(3, 130, 130)]
KOOP = Besluit(doel={"X": 1.0})


def test_een_apart_proces_geeft_letter_voor_letter_hetzelfde_als_dit_proces():
    koersen = toevalspad(300, 5)
    instellingen = {"instrument": "KUNST", "zaad": 3, "kans_in": 0.2, "kans_uit": 0.2}
    apart = speel(Wereld(koersen), WILLEKEURIG, instellingen)
    hier = speel(Wereld(koersen), WILLEKEURIG, instellingen, apart_proces=False)
    assert apart.stappen == hier.stappen
    assert apart.uitvoeringen == hier.uitvoeringen and len(apart.uitvoeringen) > 20
    assert apart.verloop == hier.verloop


def test_het_dossier_is_een_ketting_over_alles_wat_de_strategie_zag():
    script = Script([KOOP])
    uitkomst = speel(Wereld(DRIE_DAGEN), script, apart_proces=False)
    assert len(script.gezien) == len(uitkomst.stappen) == 3
    ketting = "0" * 64
    for zicht, stap in zip(script.gezien, uitkomst.stappen):
        ketting = vingerafdruk(ketting.encode("ascii"), vaste_json(zicht))
        assert stap["dossier"] == ketting


def test_een_andere_toekomst_verandert_het_dossier_pas_vanaf_dat_moment():
    anders = DRIE_DAGEN[:2] + [dagkoers(3, 90, 80)]
    eerste = speel(Wereld(DRIE_DAGEN), Script(), apart_proces=False)
    tweede = speel(Wereld(anders), Script(), apart_proces=False)
    assert [stap["dossier"] for stap in eerste.stappen[:2]] == [stap["dossier"] for stap in tweede.stappen[:2]]
    assert eerste.stappen[2]["dossier"] != tweede.stappen[2]["dossier"]


def test_het_besluit_staat_op_schijf_voordat_de_wereld_verder_gaat(tmp_path):
    class WereldDieOmvalt(Wereld):
        def verwerk(self, besluit):
            raise OSError("stroomstoring")

    pad = tmp_path / "run.jsonl"
    with pytest.raises(OSError):
        speel(WereldDieOmvalt(DRIE_DAGEN), Script([KOOP]), apart_proces=False, logpad=pad)
    kop, besluit = [json.loads(regel) for regel in pad.read_text(encoding="utf-8").splitlines()]
    assert kop["soort"] == "kop"
    assert besluit["soort"] == "besluit" and besluit["besluit"]["doel"] == {"X": 1.0}


def test_het_logbestand_bevat_de_kop_en_per_stap_het_besluit_en_het_oordeel(tmp_path):
    pad = tmp_path / "run.jsonl"
    uitkomst = speel(Wereld(DRIE_DAGEN), Script([KOOP]), apart_proces=False, logpad=pad)
    regels = [json.loads(regel) for regel in pad.read_text(encoding="utf-8").splitlines()]
    assert [regel["soort"] for regel in regels] == ["kop"] + ["besluit", "oordeel"] * 3
    assert regels[0]["strategie"] == "Script" and regels[0]["apart_proces"] is False
    assert regels[0]["kosten"] == "geen kosten" and regels[0]["uitvoerprijs"] == "open"
    assert regels[1]["dossier"] == uitkomst.stappen[0]["dossier"] and regels[1]["nu"] == "2024-01-01T16:30:00Z"
    assert regels[2] == {"soort": "oordeel", "stap": 0, "oordeel": {"akkoord": True, "reden": ""}}


@pytest.mark.parametrize("apart_proces", [True, False])
def test_een_strategie_die_stukgaat_stopt_de_run(apart_proces):
    with pytest.raises(StrategieFout, match="deze strategie is stuk"):
        speel(Wereld(DRIE_DAGEN), "hulp:Kapot", apart_proces=apart_proces)


@pytest.mark.parametrize("apart_proces", [True, False])
def test_iets_anders_dan_een_besluit_stopt_de_run(apart_proces):
    with pytest.raises(StrategieFout):
        speel(Wereld(DRIE_DAGEN), "hulp:GeenBesluit", apart_proces=apart_proces)


def test_een_strategie_die_niet_antwoordt_wordt_afgebroken():
    begin = time.monotonic()
    with pytest.raises(StrategieFout, match="geen antwoord"):
        speel(Wereld(DRIE_DAGEN), "hulp:Traag", wachttijd=2.0)
    assert time.monotonic() - begin < 15  # de strategie zelf zou 30 seconden slapen


def test_een_strategie_die_niet_bestaat_geeft_een_duidelijke_fout():
    with pytest.raises(StrategieFout, match="BestaatNiet"):
        speel(Wereld(DRIE_DAGEN), "hulp:BestaatNiet")
    with pytest.raises(ValueError):
        speel(Wereld(DRIE_DAGEN), "zonder dubbele punt", apart_proces=False)
    with pytest.raises(ValueError):
        speel(Wereld(DRIE_DAGEN), Script())  # een object kan niet naar een ander proces


def test_stop_na_breekt_de_run_af():
    koersen = [dagkoers(dag, 100, 100) for dag in range(1, 11)]
    uitkomst = speel(Wereld(koersen), Script(), apart_proces=False, stop_na=koersen[4].tijd)
    assert len(uitkomst.stappen) == 5 and len(uitkomst.verloop) == 5


def test_een_apart_proces_begint_met_een_leeg_geheugen(monkeypatch):
    """Wat in het proces van de wereld in het geheugen staat, bestaat voor de strategie niet."""
    monkeypatch.setattr(hulp, "GEHEIM", "de koers van morgen")
    hier = speel(Wereld(DRIE_DAGEN), "hulp:KijktInHetGeheugen", apart_proces=False)
    apart = speel(Wereld(DRIE_DAGEN), "hulp:KijktInHetGeheugen")
    assert hier.stappen[0]["besluit"]["reden"] == "de koers van morgen"
    assert apart.stappen[0]["besluit"]["reden"] == "None"


def test_de_struikeldraad_staat_er_al_bij_het_opstarten(tmp_path):
    bestand = tmp_path / "koersen.csv"
    bestand.write_text("de toekomst\n", encoding="utf-8")
    instellingen = {"pad": str(bestand)}
    with pytest.raises(StrategieFout, match="verboden tijdens een replay"):
        speel(Wereld(DRIE_DAGEN), "hulp:LeestBijHetOpstarten", instellingen, verboden_paden=[str(tmp_path)])
    # De draad hangt aan de map met data: zonder verboden map mag hetzelfde bestand open.
    assert len(speel(Wereld(DRIE_DAGEN), "hulp:LeestBijHetOpstarten", instellingen).stappen) == 3


@pytest.mark.parametrize("strategie", ["halal_ebt.proeflekken:BeltNaarBuiten", "hulp:StartEenProgramma"])
def test_de_struikeldraad_houdt_het_netwerk_en_andere_programmas_tegen(strategie):
    with pytest.raises(StrategieFout, match="verboden tijdens een replay"):
        speel(Wereld(DRIE_DAGEN), strategie)
