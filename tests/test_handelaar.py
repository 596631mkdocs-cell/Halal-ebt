"""De handelaar op gevoel in de tijdmachine: de modelkamer, het plafond en de vijf antwoorden."""

import json
from datetime import date, datetime

import pytest

import hulp
from halal_ebt.gevoel.dossier import OPDRACHT, vijf_cijfers
from halal_ebt.gevoel.handelaar import Gevoelshandelaar
from halal_ebt.gevoel.kostenteller import Kostenteller, Verbruik
from halal_ebt.gevoel.model import Antwoord, Modelkamer, NepModel, bovengrens_tokens
from halal_ebt.kern import UTC, Besluit, Vraag
from halal_ebt.kunstdata import toevalspad
from halal_ebt.tijdmachine import StrategieFout, speel
from halal_ebt.wereld import Wereld

HANDELAAR = "halal_ebt.gevoel.handelaar:Gevoelshandelaar"
INSTELLINGEN = {"instrument": "KUNST", "markt": "kunstmarkt, in euro", "kosten_per_kant": 0.002}
HAIKU = "claude-haiku-5-5"
VAST = datetime(2026, 12, 7, 12, 0, tzinfo=UTC)
DERTIG_DAGEN = toevalspad(30, 1)


def formulier(positie, zekerheid=55) -> str:
    return f"POSITIE: {positie}\nZEKERHEID: {zekerheid}\nREDEN: Zo zie ik het.\nWEERLEGGING: Een lager slot."


def kamer(tmp_path, antwoord, plafond: float = 1.0, bestand: str = "kasboek.jsonl"):
    """Een modelkamer met een nepmodel, een eigen kasboek en een klok die stilstaat."""
    teller = Kostenteller(tmp_path / bestand, {"A1": plafond})
    model = NepModel(HAIKU, antwoord)
    return Modelkamer(model, teller, "A1", max_uitvoer=1000, klok=lambda: VAST), model, teller


def speel_hier(tmp_path, antwoord, koersen=DERTIG_DAGEN, instellingen=INSTELLINGEN, **opties):
    modelkamer, model, teller = kamer(tmp_path, antwoord, **opties)
    uitkomst = speel(Wereld(koersen), HANDELAAR, instellingen, apart_proces=False, model=modelkamer)
    return uitkomst, model, teller


# ------------------------------------------------------------------ de koppeling


def test_de_handelaar_vraagt_vanuit_zijn_eigen_proces_en_het_hoofdproces_antwoordt(tmp_path):
    modelkamer, model, teller = kamer(tmp_path, lambda vraag, nummer: formulier(60))
    logpad = tmp_path / "run.jsonl"
    uitkomst = speel(Wereld(DERTIG_DAGEN), HANDELAAR, INSTELLINGEN, model=modelkamer, logpad=logpad)

    assert len(uitkomst.stappen) == len(model.gesteld) == 30
    assert all(vraag.opdracht == OPDRACHT and vraag.herhalingen == 5 for vraag in model.gesteld)
    eerste = uitkomst.stappen[0]
    assert eerste["besluit"]["doel"] == {"KUNST": 0.6}
    assert eerste["besluit"]["zekerheid"] == 0.55
    assert eerste["besluit"]["weerlegging"] == "Een lager slot."
    assert [len(stap["model"]["antwoorden"]) for stap in uitkomst.stappen] == [5] * 30
    # Na de koop blijft de positie dicht bij 60 procent, dus er verandert niets meer.
    assert [stap["besluit"]["doel"] for stap in uitkomst.stappen[1:]] == [None] * 29
    assert len(uitkomst.uitvoeringen) == 1

    # Elke aanroep staat in het kasboek, en het verslag telt hetzelfde bedrag.
    posten = [json.loads(regel) for regel in (tmp_path / "kasboek.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(posten) == 150 and {post["speler"] for post in posten} == {"A1"}
    geboekt = sum(post["dollar"] for post in posten)
    assert geboekt == pytest.approx(sum(stap["model"]["dollar"] for stap in uitkomst.stappen))
    assert teller.uitgegeven("A1", VAST) == pytest.approx(geboekt) and geboekt > 0

    # In het logbestand staan vraag en antwoorden vóór het besluit.
    soorten = [json.loads(regel)["soort"] for regel in logpad.read_text(encoding="utf-8").splitlines()]
    assert soorten == ["kop"] + ["model", "besluit", "oordeel"] * 30


def test_een_apart_proces_geeft_hetzelfde_als_dit_proces(tmp_path):
    antwoord = lambda vraag, nummer: formulier(40 + 10 * nummer, zekerheid=50 + nummer)  # noqa: E731
    apart_kamer, _, _ = kamer(tmp_path, antwoord, bestand="apart.jsonl")
    apart = speel(Wereld(DERTIG_DAGEN), HANDELAAR, INSTELLINGEN, model=apart_kamer)
    hier, _, _ = speel_hier(tmp_path, antwoord, bestand="hier.jsonl")
    assert apart.stappen == hier.stappen
    assert apart.uitvoeringen == hier.uitvoeringen and len(apart.uitvoeringen) >= 1
    assert apart.verloop == hier.verloop


@pytest.mark.parametrize("apart_proces", [True, False])
def test_zonder_modelkamer_stopt_de_run(apart_proces):
    with pytest.raises(StrategieFout, match="geen modelkamer"):
        speel(Wereld(DERTIG_DAGEN), HANDELAAR, INSTELLINGEN, apart_proces=apart_proces)


def test_een_vraag_die_niet_klopt_stopt_de_run(tmp_path):
    class VraagtTeVeel:
        def beslis(self, zicht):
            vraag = Vraag("opdracht", "dossier", 1)
            object.__setattr__(vraag, "herhalingen", 500)
            return vraag

    modelkamer, model, _ = kamer(tmp_path, lambda vraag, nummer: formulier(60))
    with pytest.raises(StrategieFout, match="ongeldige vraag"):
        speel(Wereld(DERTIG_DAGEN), VraagtTeVeel(), apart_proces=False, model=modelkamer)
    assert model.gesteld == []


def test_een_strategie_ziet_alleen_de_tekst_van_de_antwoorden(tmp_path):
    class Luistert:
        def __init__(self):
            self.gekregen = []

        def beslis(self, zicht):
            return Vraag("opdracht", "dossier", 2)

        def verwerk_antwoorden(self, antwoorden):
            self.gekregen.append(antwoorden)
            return Besluit()

    modelkamer, _, _ = kamer(tmp_path, lambda vraag, nummer: f"antwoord {nummer}")
    luistert = Luistert()
    speel(Wereld(DERTIG_DAGEN[:2]), luistert, apart_proces=False, model=modelkamer)
    assert luistert.gekregen == [[{"tekst": "antwoord 0"}, {"tekst": "antwoord 1"}]] * 2


# ------------------------------------------------------------------ het dossier


def test_het_dossier_bevat_alleen_wat_op_dat_moment_bekend_is(tmp_path):
    _, model, _ = speel_hier(tmp_path, lambda vraag, nummer: formulier(60))
    for nummer, (vraag, koers) in enumerate(zip(model.gesteld, DERTIG_DAGEN), 1):
        regels = vraag.dossier.splitlines()
        assert regels[1] == f"Vandaag: {koers.tijd.date().isoformat()}"
        assert regels[-1] == f"{koers.tijd.date().isoformat()} {vijf_cijfers(koers.slot)}"
        assert f"Dagslot van de laatste {nummer} handelsdagen, oud naar nieuw:" in regels
    morgen = DERTIG_DAGEN[10].tijd.date().isoformat()
    assert morgen not in model.gesteld[9].dossier and morgen in model.gesteld[10].dossier


def test_de_vraag_verandert_pas_als_de_koersen_veranderen(tmp_path):
    anders = DERTIG_DAGEN[:10] + toevalspad(30, 2)[10:]
    antwoord = lambda vraag, nummer: formulier(60)  # noqa: E731
    eerste, _, _ = speel_hier(tmp_path, antwoord, bestand="een.jsonl")
    tweede, _, _ = speel_hier(tmp_path, antwoord, koersen=anders, bestand="twee.jsonl")
    afdrukken = lambda uitkomst: [stap["model"]["vraag"]["afdruk"] for stap in uitkomst.stappen]  # noqa: E731
    assert afdrukken(eerste)[:10] == afdrukken(tweede)[:10]
    assert afdrukken(eerste)[10] != afdrukken(tweede)[10]
    assert len(set(afdrukken(eerste))) == 30


def test_de_positie_en_de_laatste_besluiten_staan_in_het_volgende_dossier(tmp_path):
    def antwoord(vraag, nummer):
        if "Vandaag: 2000-01-04" in vraag.dossier:
            return formulier([0, 30, 60, 90, 100][nummer])  # op dag twee is het model het oneens met zichzelf
        return formulier(60)

    _, model, _ = speel_hier(tmp_path, antwoord)
    eerste, tweede, derde = (vraag.dossier.splitlines() for vraag in model.gesteld[:3])
    assert "Je positie nu: 0 procent." in eerste and "Je laatste besluiten: geen" in eerste
    assert "Je positie nu: 60 procent." in tweede
    assert "Je laatste besluiten, nieuw naar oud: 2000-01-03 60" in tweede
    assert "Je laatste besluiten, nieuw naar oud: 2000-01-04 geen besluit, 2000-01-03 60" in derde
    assert (
        "Je laatste besluiten, nieuw naar oud: 2000-01-13 60, 2000-01-12 60, 2000-01-11 60, 2000-01-10 60, 2000-01-07 60"
        in model.gesteld[9].dossier.splitlines()
    )  # op de tiende dag: nooit meer dan vijf besluiten terug


def test_een_kaars_die_om_middernacht_sluit_hoort_bij_de_dag_ervoor(tmp_path):
    kaarsen = hulp.dagkaarsen([100.0, 101.0, 102.0], begin=date(2024, 3, 1), instrument="KUNST")
    _, model, _ = speel_hier(tmp_path, lambda vraag, nummer: formulier(0), koersen=kaarsen)
    assert [vraag.dossier.splitlines()[1] for vraag in model.gesteld] == [
        "Vandaag: 2024-03-01",
        "Vandaag: 2024-03-02",
        "Vandaag: 2024-03-03",
    ]


def test_een_blinde_handelaar_krijgt_geen_naam_en_geen_datum(tmp_path):
    instellingen = {**INSTELLINGEN, "markt": None}
    _, model, _ = speel_hier(tmp_path, lambda vraag, nummer: formulier(60), instellingen=instellingen)
    dossier = model.gesteld[-1].dossier
    assert dossier.startswith("Markt: onbekend\nVandaag: dag 30\n")
    assert "2000" not in dossier and "KUNST" not in dossier and "kunstmarkt" not in dossier


def test_een_dag_zonder_koers_van_deze_markt_is_geen_handelsdag(tmp_path):
    andere = toevalspad(30, 4, instrument="ANDERS", zeven_dagen=True)
    uitkomst, model, _ = speel_hier(tmp_path, lambda vraag, nummer: formulier(60), koersen=DERTIG_DAGEN + andere)
    assert len(uitkomst.stappen) > 30 and len(model.gesteld) == 30
    assert all("ANDERS" not in vraag.dossier for vraag in model.gesteld)


# ------------------------------------------------------------------ van vijf antwoorden naar één besluit


def test_lopen_de_antwoorden_uiteen_dan_verandert_er_niets(tmp_path):
    uitkomst, _, _ = speel_hier(tmp_path, lambda vraag, nummer: formulier([0, 30, 60, 90, 100][nummer]))
    assert [stap["besluit"]["doel"] for stap in uitkomst.stappen] == [None] * 30
    assert "te ver uiteen" in uitkomst.stappen[0]["besluit"]["reden"]
    assert uitkomst.uitvoeringen == []


def test_ongeldige_antwoorden_tellen_niet_mee(tmp_path):
    drie_goed = [formulier(60), "geen idee", formulier(70), None, formulier(60)]
    uitkomst, _, _ = speel_hier(tmp_path, lambda vraag, nummer: drie_goed[nummer], bestand="drie.jsonl")
    assert uitkomst.stappen[0]["besluit"]["doel"] == {"KUNST": 0.6}

    twee_goed = [formulier(60), "geen idee", "POSITIE: 140", None, formulier(60)]
    uitkomst, _, _ = speel_hier(tmp_path, lambda vraag, nummer: twee_goed[nummer], bestand="twee.jsonl")
    assert [stap["besluit"]["doel"] for stap in uitkomst.stappen] == [None] * 30
    assert uitkomst.stappen[0]["besluit"]["reden"].startswith("2 van de 5 antwoorden geldig")


@pytest.mark.parametrize("gevraagd, uitgevoerd", [(5, None), (9, None), (10, {"KUNST": 0.1}), (100, {"KUNST": 1.0})])
def test_een_wijziging_onder_de_drempel_wordt_niet_uitgevoerd(tmp_path, gevraagd, uitgevoerd):
    uitkomst, _, _ = speel_hier(tmp_path, lambda vraag, nummer: formulier(gevraagd))
    besluit = uitkomst.stappen[0]["besluit"]
    assert besluit["doel"] == uitgevoerd
    if uitgevoerd is None:
        assert "wordt niet uitgevoerd" in besluit["reden"] and besluit["zekerheid"] == 0.55


def test_de_handelaar_weigert_instellingen_die_niet_kunnen():
    with pytest.raises(ValueError):
        Gevoelshandelaar("X", "x", kosten_per_kant=1.5)
    with pytest.raises(ValueError):
        Gevoelshandelaar("X", "x", 0.002, herhalingen=0)
    with pytest.raises(ValueError):
        Gevoelshandelaar("X", "x", 0.002, drempel=2.0)
    with pytest.raises(ValueError):
        Gevoelshandelaar("X", "x", 0.002, wachtdagen=-1)
    with pytest.raises(RuntimeError, match="geen vraag"):
        Gevoelshandelaar("X", "x", 0.002).verwerk_antwoorden([])


# ------------------------------------------------------------------ het plafond


def test_is_het_plafond_te_laag_dan_wordt_er_niets_gevraagd_en_niets_uitgegeven(tmp_path):
    uitkomst, model, teller = speel_hier(tmp_path, lambda vraag, nummer: formulier(60), plafond=0.0005)
    assert model.gesteld == [] and teller.uitgegeven("A1", VAST) == 0.0
    assert not (tmp_path / "kasboek.jsonl").exists()
    assert [stap["besluit"]["doel"] for stap in uitkomst.stappen] == [None] * 30
    verslag = uitkomst.stappen[0]["model"]
    assert verslag["melding"].startswith("plafond bereikt") and verslag["dollar"] == 0.0
    assert [antwoord["tekst"] for antwoord in verslag["antwoorden"]] == [None] * 5
    assert uitkomst.stappen[0]["besluit"]["reden"].startswith("0 van de 5 antwoorden geldig")


def test_raakt_het_plafond_onderweg_op_dan_blijft_de_positie_staan(tmp_path):
    plafond = 0.012
    uitkomst, model, teller = speel_hier(tmp_path, lambda vraag, nummer: formulier(60), plafond=plafond)
    gevraagd = len(model.gesteld)
    assert 1 <= gevraagd < 30
    assert teller.uitgegeven("A1", VAST) <= plafond
    meldingen = [stap["model"]["melding"] for stap in uitkomst.stappen]
    assert all(melding == "" for melding in meldingen[:gevraagd])
    assert all(melding.startswith("plafond bereikt") for melding in meldingen[gevraagd:])
    assert len(uitkomst.uitvoeringen) == 1  # de koop van dag één; daarna komt er niets meer bij
    assert uitkomst.verloop[-1].belegd > 0.5


def test_een_bovengrens_die_net_past_mag_nog(tmp_path):
    vraag = Vraag(OPDRACHT, "dossier", 5)
    teller = Kostenteller(tmp_path / "kasboek.jsonl", {"A1": 1.0})
    modelkamer = Modelkamer(NepModel(HAIKU, lambda vraag, nummer: "x"), teller, "A1", max_uitvoer=1000, klok=lambda: VAST)
    hoogstens = modelkamer.beantwoord(vraag)["hoogstens_dollar"]
    assert hoogstens == pytest.approx(5 * (bovengrens_tokens(vraag) * 0.125 + 1000 * 0.50) / 1e6)
    assert bovengrens_tokens(Vraag("é", "12", 1)) == 2 + 2 + 100  # bytes, niet tekens

    krap = Kostenteller(tmp_path / "krap.jsonl", {"A1": hoogstens})
    modelkamer = Modelkamer(NepModel(HAIKU, lambda vraag, nummer: "x"), krap, "A1", max_uitvoer=1000, klok=lambda: VAST)
    assert modelkamer.beantwoord(vraag)["melding"] == ""
    assert modelkamer.beantwoord(vraag)["melding"].startswith("plafond bereikt")


# ------------------------------------------------------------------ de modelkamer zelf


def test_de_modelkamer_boekt_elk_antwoord_tegen_de_lijstprijs(tmp_path):
    class Vast:
        naam = "claude-fable-5-2"

        def prompt_tokens(self, vraag):
            return 3000

        def stel(self, vraag, max_uitvoer):
            return [
                Antwoord("eerste", Verbruik(cache_geschreven=3000, uitvoer=1000)),
                Antwoord(None, Verbruik(cache_gelezen=3000, uitvoer=2000), opmerking="afgekapt"),
            ]

    teller = Kostenteller(tmp_path / "kasboek.jsonl", {"A2": 50.0})
    verslag = Modelkamer(Vast(), teller, "A2", max_uitvoer=2000, klok=lambda: VAST).beantwoord(Vraag("o", "d", 2))
    assert [antwoord["dollar"] for antwoord in verslag["antwoorden"]] == pytest.approx([0.03 + 0.04, 0.0006 + 0.08])
    assert verslag["dollar"] == pytest.approx(0.1506) == pytest.approx(teller.uitgegeven("A2", VAST))
    assert verslag["antwoorden"][1] == {
        "tekst": None,
        "verbruik": {"invoer": 0, "cache_geschreven": 0, "cache_gelezen": 3000, "uitvoer": 2000, "batch": False},
        "dollar": pytest.approx(0.0806),
        "opmerking": "afgekapt",
        "kenmerk": "",
    }
    assert verslag["vraag"]["dossier"] == "d" and verslag["vraag"]["afdruk"] == Vraag("o", "d", 7).afdruk()
    assert verslag["tijd"] == "2026-12-07T12:00:00Z" and verslag["post"] == "A2"


def test_de_modelkamer_weigert_wat_niet_klopt(tmp_path):
    teller = Kostenteller(tmp_path / "kasboek.jsonl", {"A1": 1.0})
    goed = NepModel(HAIKU, lambda vraag, nummer: "x")
    with pytest.raises(ValueError, match="geen tarief"):
        Modelkamer(NepModel("onbekend-model", lambda vraag, nummer: "x"), teller, "A1", max_uitvoer=100)
    with pytest.raises(ValueError, match="geen plafond"):
        Modelkamer(goed, teller, "B9", max_uitvoer=100)
    with pytest.raises(ValueError, match="max_uitvoer"):
        Modelkamer(goed, teller, "A1", max_uitvoer=0)

    class TeWeinig(NepModel):
        def stel(self, vraag, max_uitvoer):
            return super().stel(vraag, max_uitvoer)[:1]

    with pytest.raises(RuntimeError, match="1 antwoorden"):
        Modelkamer(TeWeinig(HAIKU, lambda vraag, nummer: "x"), teller, "A1", max_uitvoer=100).beantwoord(Vraag("o", "d", 3))
