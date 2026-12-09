"""Arena 2, oefenen: de markten van het duel en het narekenen van de opstelling.

Alles op verzonnen koersen. Een controle die nooit kan falen bewijst niets, dus elke
controle krijgt hier ook een run voorgelegd waar met opzet iets aan veranderd is.
"""

import copy
import json
from dataclasses import replace
from datetime import date, datetime, timedelta

import pytest

from halal_ebt.bewakers import ShariaBewaker
from halal_ebt.eisen import C1, H1, Speelveld
from halal_ebt.gevoel import oefenen
from halal_ebt.gevoel.deelnemers import A1, A2
from halal_ebt.gevoel.draai import Geweigerd, vastgelegd_oefenen
from halal_ebt.gevoel.formulier import lees_of_niets
from halal_ebt.gevoel.kostenteller import Kostenteller
from halal_ebt.gevoel.markten import POT, VOLGORDE, dag_van, markten, van_veld, venster
from halal_ebt.kern import UTC, Besluit, Koers, Vraag
from halal_ebt.kunstdata import toevalspad
from halal_ebt.logboek import Logboek

GOUD = toevalspad(700, 1, instrument="goud", begin=date(2019, 6, 3), start=40.0, beweging=0.01)
ZILVER = toevalspad(700, 3, instrument="zilver", begin=date(2019, 6, 3), start=15.0, beweging=0.02)
MUNT = toevalspad(1000, 2, instrument="bitcoin", begin=date(2019, 6, 1), start=9000.0, beweging=0.03, zeven_dagen=True)
EERSTE, LAATSTE = date(2021, 11, 1), date(2021, 12, 15)


def twee_markten():
    """Een metaal en een munt, elk met het speelveld van de toets van spoor B, op verzonnen koersen."""
    bewaker = ShariaBewaker({"goud", "zilver"}, afwikkel_koersen=2)
    metalen = Speelveld(GOUD + ZILVER, kosten=H1.kosten, uitvoerprijs="slot", sharia=bewaker, verboden_paden=["/nergens"])
    munten = Speelveld(MUNT, kosten=C1.kosten)
    return [van_veld("goud", H1, metalen), van_veld("bitcoin", C1, munten)]


def speel(markt, tmp_path, deelnemer=A1, eerste=EERSTE, laatste=LAATSTE, plafond=None):
    """Eén markt in dit proces, met een eigen kasboek en een eigen antwoordenboek."""
    post = f"{deelnemer.naam}-oefenen"
    teller = Kostenteller(tmp_path / "kasboek.jsonl", {post: deelnemer.maandplafond if plafond is None else plafond})
    return oefenen.speel_markt(
        markt, deelnemer, teller, post, tmp_path / "boek.jsonl", eerste, laatste, apart_proces=False
    )


@pytest.fixture(scope="module")
def spellen(tmp_path_factory):
    """Eén eerlijke run per markt, voor de tests die er daarna iets aan veranderen."""
    map_ = tmp_path_factory.mktemp("eerlijk")
    goud, munt = twee_markten()
    return {"map": map_, "goud": speel(goud, map_), "bitcoin": speel(munt, map_)}


def gewijzigd(spel, stap=None, **velden):
    """Een kopie van een run, met andere velden of met één stap die een bewerking kreeg."""
    kopie = replace(spel, uitkomst=copy.deepcopy(spel.uitkomst), **velden)
    if stap is not None:
        nummer, bewerk = stap
        bewerk(kopie.uitkomst.stappen[nummer])
    return kopie


# ------------------------------------------------------------------------ de markten


def test_een_markt_neemt_de_omstandigheden_over_van_de_toets_van_spoor_b():
    goud, munt = twee_markten()
    assert {koers.instrument for koers in goud.koersen} == {"goud"} and len(goud.koersen) == 700
    assert goud.instellingen() == {
        "instrument": "goud",
        "markt": "goud, in euro",
        "kosten_per_kant": pytest.approx(0.002),
        "wachtdagen": 2,
    }
    assert munt.instellingen() == {
        "instrument": "bitcoin",
        "markt": "bitcoin, in euro",
        "kosten_per_kant": pytest.approx(0.0015),
        "wachtdagen": 0,
    }
    wereld = goud.wereld(EERSTE, LAATSTE)
    assert wereld.startkapitaal == POT == 250.0 and wereld.uitvoerprijs == "slot" and wereld.kosten == H1.kosten
    assert wereld.sharia.afwikkel_koersen == 2 and wereld.instrumenten == ["goud"]
    assert munt.wereld(EERSTE, LAATSTE).uitvoerprijs == "open"
    assert VOLGORDE == ("goud", "zilver", "bitcoin", "ether")
    with pytest.raises(ValueError, match="hoort niet bij C1"):
        van_veld("goud", C1, munt.veld)
    with pytest.raises(ValueError, match="geen koersen van ether"):
        van_veld("ether", C1, munt.veld)
    with pytest.raises(ValueError, match="geen markt van het duel"):
        markten("/bestaat/niet", ["platina"])


def test_een_wereld_speelt_precies_de_dagen_van_eerste_tot_en_met_laatste():
    goud, munt = twee_markten()
    for markt in (goud, munt):
        wereld, dagen = markt.wereld(EERSTE, LAATSTE), []
        assert wereld.nu is None
        while (zicht := wereld.volgende()) is not None:
            assert wereld.nu.strftime("%Y-%m-%dT%H:%M:%SZ") == zicht["nu"]
            dagen.append(dag_van(Koers(markt.naam, wereld.nu, 1.0)))
            wereld.verwerk(Besluit())
        assert dagen == [dag_van(koers) for koers in markt.dagen(EERSTE, LAATSTE)]
        assert EERSTE <= dagen[0] and dagen[-1] <= LAATSTE
    # Een dagkaars die om middernacht sluit, is van de dag ervoor: de munt speelt ook de eerste en de laatste dag zelf.
    assert [dag_van(koers) for koers in munt.dagen(EERSTE, LAATSTE)] == [
        EERSTE + timedelta(days=nummer) for nummer in range((LAATSTE - EERSTE).days + 1)
    ]
    assert venster(EERSTE, EERSTE)[1] - venster(EERSTE, EERSTE)[0] < timedelta(days=1)
    with pytest.raises(ValueError, match="laatste dag"):
        venster(LAATSTE, EERSTE)


def test_zonder_kluis_houdt_alleen_koersen_van_voor_de_kluis_over():
    rond_de_grens = toevalspad(60, 5, instrument="goud", begin=date(2022, 12, 1), start=50.0)
    markt = van_veld("goud", H1, Speelveld(rond_de_grens, kosten=H1.kosten, uitvoerprijs="slot"))
    grens = datetime(2023, 1, 1, tzinfo=UTC)
    assert any(koers.tijd >= grens for koers in markt.koersen)
    binnen = markt.zonder_kluis()
    assert 0 < len(binnen.koersen) < len(markt.koersen) and all(koers.tijd < grens for koers in binnen.koersen)
    assert binnen.naam == "goud" and binnen.veld is markt.veld


# ------------------------------------------------------------------------ het nepmodel


def test_het_nepmodel_antwoordt_willekeurig_maar_bij_dezelfde_vraag_altijd_hetzelfde():
    vragen = [Vraag("opdracht", f"dossier {nummer}", 5) for nummer in range(400)]
    antwoorden = [oefenen.willekeurig_antwoord(vraag, nummer) for vraag in vragen for nummer in range(5)]
    assert antwoorden == [oefenen.willekeurig_antwoord(vraag, nummer) for vraag in vragen for nummer in range(5)]
    geen = sum(antwoord is None for antwoord in antwoorden)
    formulieren = [lees_of_niets(antwoord)[0] for antwoord in antwoorden if antwoord is not None]
    ongeldig = sum(formulier is None for formulier in formulieren)
    assert 0.02 < geen / 2000 < 0.09 and 0.06 < ongeldig / (2000 - geen) < 0.15
    posities = sorted(formulier.positie for formulier in formulieren if formulier is not None)
    assert posities[0] < 0.05 and posities[-1] > 0.95 and 0.4 < posities[len(posities) // 2] < 0.6
    assert oefenen.vast() == {"jaar": 2022, "zaad": oefenen.ZAAD, "een_op_geen_antwoord": 20, "een_op_ongeldig": 10}


# ------------------------------------------------------------------------- de arena


def sleutels(inhoud) -> set[str]:
    """Alle veldnamen in een verslag, hoe diep ze ook staan."""
    if isinstance(inhoud, dict):
        return set(inhoud).union(*(sleutels(waarde) for waarde in inhoud.values()))
    if isinstance(inhoud, list):
        return set().union(*(sleutels(deel) for deel in inhoud))
    return set()


def test_oefenen_rekent_de_hele_opstelling_na_en_schrijft_geen_rendement_weg(tmp_path):
    uit = tmp_path / "uit"
    verslag = oefenen.oefen(twee_markten(), uit, eerste=EERSTE, laatste=LAATSTE, apart_proces=False)

    assert verslag["werkt"] and verslag["gelijke_antwoorden_geven_gelijke_besluiten"]["klopt"]
    assert verslag["samenvatting"].endswith("De opstelling werkt: ja") and "KLOPT NIET" not in verslag["samenvatting"]
    assert list(verslag["deelnemers"]) == ["A1", "A2"]
    for naam, deel in verslag["deelnemers"].items():
        assert deel["werkt"] and all(controle == {"klopt": True, "aantal_problemen": 0, "problemen": []} for controle in deel["controles"].values())
        assert len(deel["controles"]) == 6 and deel["post"] == f"{naam}-oefenen"
        goud, munt = deel["markten"]["goud"], deel["markten"]["bitcoin"]
        assert goud["handelsdagen"] == goud["vragen"] == 33 and munt["handelsdagen"] == munt["vragen"] == 45
        for cijfers in (goud, munt):
            assert cijfers["antwoorden"] == 5 * cijfers["vragen"]
            assert cijfers["groep_van_drie"] + cijfers["geen_groep"] == cijfers["vragen"]
            # Beide paden zijn gelopen: dagen met en zonder besluit, en orders die echt zijn uitgevoerd.
            assert cijfers["groep_van_drie"] > 0 and cijfers["geen_groep"] > 0 and cijfers["geen_antwoord"] > 0
            assert 0 < cijfers["orders"] <= cijfers["voorstellen"] <= cijfers["groep_van_drie"]
            assert cijfers["geldige_formulieren"] < cijfers["antwoorden"] - cijfers["geen_antwoord"]
        # Bij de munt wordt elk voorstel uitgevoerd, op dat van de laatste dag na. Bij het metaal houdt de wachttijd er meer tegen.
        assert munt["voorstellen"] - munt["orders"] <= 1 < goud["voorstellen"] - goud["orders"]
        assert deel["kosten"]["posten"] == 5 * (33 + 45) and 0 < deel["kosten"]["duurste_maand_dollar"]
    a1, a2 = verslag["deelnemers"]["A1"], verslag["deelnemers"]["A2"]
    assert a1["markten"] == a2["markten"] and a2["kosten"]["verzonnen_dollar"] > 10 * a1["kosten"]["verzonnen_dollar"]
    assert a1["kosten"]["maandplafond_dollar"] == A1.maandplafond and a2["kosten"]["maandplafond_dollar"] == A2.maandplafond

    # Het verslag op schijf is hetzelfde, en er staat geen waarde van de rekening en geen rendement in.
    tekst = (uit / "oefenen.json").read_text(encoding="utf-8")
    assert json.loads(tekst) == verslag
    assert not sleutels(verslag) & {"waarde", "eindwaarde", "rendement", "verloop", "kas", "stuks", "belegd", "prijs"}
    assert "euro" not in tekst  # geen bedrag van de rekening; de modelkosten zijn verzonnen en staan in dollar
    assert sorted(pad.name for pad in uit.iterdir()) == [
        "boek-oefenen-A1.jsonl",
        "boek-oefenen-A2.jsonl",
        "kasboek-oefenen.jsonl",
        "oefenen.json",
        "run-oefenen-A1-bitcoin.jsonl",
        "run-oefenen-A1-goud.jsonl",
        "run-oefenen-A2-bitcoin.jsonl",
        "run-oefenen-A2-goud.jsonl",
    ]
    # De kosten vallen in de nagespeelde maanden, niet in de maand waarin er geoefend wordt.
    posten = [json.loads(regel) for regel in (uit / "kasboek-oefenen.jsonl").read_text(encoding="utf-8").splitlines()]
    assert {post["tijd"][:7] for post in posten} == {"2021-11", "2021-12"}
    assert {post["speler"] for post in posten} == {"A1-oefenen", "A2-oefenen"}

    with pytest.raises(oefenen.AlGeoefend, match="niet leeg"):
        oefenen.oefen(twee_markten(), uit, eerste=EERSTE, laatste=LAATSTE, apart_proces=False)


def test_in_een_apart_proces_komt_er_hetzelfde_uit(tmp_path):
    kort = {"eerste": date(2021, 11, 1), "laatste": date(2021, 11, 12), "deelnemers": [A1]}
    apart = oefenen.oefen(twee_markten(), tmp_path / "apart", **kort)
    hier = oefenen.oefen(twee_markten(), tmp_path / "hier", apart_proces=False, **kort)
    assert apart["werkt"] and apart["apart_proces"] and not hier["apart_proces"]
    assert apart["deelnemers"] == hier["deelnemers"]
    assert (tmp_path / "apart" / "boek-oefenen-A1.jsonl").read_bytes() == (tmp_path / "hier" / "boek-oefenen-A1.jsonl").read_bytes()


def test_de_kosten_van_een_besluit_vallen_in_de_maand_van_zijn_handelsdag(tmp_path):
    _, munt = twee_markten()
    spel = speel(munt, tmp_path, eerste=date(2021, 11, 29), laatste=date(2021, 12, 2))
    tijden = [stap["model"]["tijd"] for stap in spel.uitkomst.stappen]
    # De kaars van 30 november sluit op 1 december om middernacht; het besluit hoort bij 30 november.
    assert tijden == ["2021-11-29T23:59:59Z", "2021-11-30T23:59:59Z", "2021-12-01T23:59:59Z", "2021-12-02T23:59:59Z"]
    problemen, cijfers = oefenen.controleer_kasboek(tmp_path / "kasboek.jsonl", "A1-oefenen", [spel], A1.maandplafond)
    assert problemen == [] and cijfers["posten"] == 20


# ----------------------------------------------------- elke controle kan ook falen


def test_de_eerlijke_run_komt_door_elke_controle(spellen):
    for naam in ("goud", "bitcoin"):
        spel = spellen[naam]
        assert spel.gesteld == len(spel.koersen) and spel.uit_het_boek == 0
        assert oefenen.controleer_vragen(spel) == []
        assert oefenen.controleer_dossiers(spel) == []
        assert oefenen.controleer_besluiten(spel) == []
        assert oefenen.controleer_uitvoering(spel) == []
        assert len(spel.uitkomst.uitvoeringen) >= 5
    alles = [spellen["goud"], spellen["bitcoin"]]
    assert oefenen.controleer_kasboek(spellen["map"] / "kasboek.jsonl", "A1-oefenen", alles, A1.maandplafond)[0] == []


def test_een_gemiste_of_verkeerde_vraag_valt_op(spellen):
    spel = spellen["goud"]
    zonder_dag = gewijzigd(spel)
    del zonder_dag.uitkomst.stappen[7]
    assert oefenen.controleer_vragen(zonder_dag) == ["32 stappen op 33 handelsdagen"]

    def geen_vraag(stap):
        del stap["model"]

    def drie_keer(stap):
        stap["model"]["vraag"]["herhalingen"] = 3

    def tegengehouden(stap):
        stap["model"]["melding"] = "plafond bereikt"

    def een_antwoord_kwijt(stap):
        stap["model"]["antwoorden"].pop()

    for bewerking, woord in (
        (geen_vraag, "geen vraag gesteld"),
        (drie_keer, "niet de vaste opdracht"),
        (tegengehouden, "tegengehouden"),
        (een_antwoord_kwijt, "4 antwoorden in plaats van 5"),
    ):
        (probleem,) = oefenen.controleer_vragen(gewijzigd(spel, stap=(4, bewerking)))
        assert woord in probleem and probleem.startswith(dag_van(spel.koersen[4]).isoformat())


def test_een_dossier_met_iets_anders_dan_wat_toen_bekend_was_valt_op(spellen):
    spel = spellen["goud"]
    morgen = spel.koersen[11]

    def met_de_koers_van_morgen(stap):
        stap["model"]["vraag"]["dossier"] += f"\n{dag_van(morgen).isoformat()} 41,000"

    def andere_positie(stap):
        dossier = stap["model"]["vraag"]["dossier"]
        regel = next(regel for regel in dossier.split("\n") if regel.startswith("Je positie nu:"))
        stap["model"]["vraag"]["dossier"] = dossier.replace(regel, "Je positie nu: 77 procent.")

    for bewerking in (met_de_koers_van_morgen, andere_positie):
        (probleem,) = oefenen.controleer_dossiers(gewijzigd(spel, stap=(10, bewerking)))
        assert probleem.startswith(dag_van(spel.koersen[10]).isoformat()) and "niet wat uit de koersen" in probleem

    # Eén andere koers in het verleden van de markt: elk dossier waar die dag in staat, klopt niet meer.
    plek = spel.markt.koersen.index(spel.koersen[0]) - 3
    anders = list(spel.markt.koersen)
    anders[plek] = replace(anders[plek], slot=anders[plek].slot * 1.01)
    assert len(oefenen.controleer_dossiers(replace(spel, markt=replace(spel.markt, koersen=tuple(anders))))) == 33

    # Een besluit dat de handelaar vergat: de dag erna mist het in "Je laatste besluiten".
    def ander_antwoord(stap):
        for antwoord in stap["model"]["antwoorden"]:
            antwoord["tekst"] = "POSITIE: 100\nZEKERHEID: 50\nREDEN: Anders.\nWEERLEGGING: Anders."

    assert len(oefenen.controleer_dossiers(gewijzigd(spel, stap=(10, ander_antwoord)))) >= 1


def test_een_besluit_dat_niet_uit_de_antwoorden_volgt_valt_op(spellen):
    spel = spellen["bitcoin"]
    stappen = spel.uitkomst.stappen
    met_doel = next(nummer for nummer, stap in enumerate(stappen) if stap["besluit"]["doel"] is not None)
    zonder_groep = next(nummer for nummer, stap in enumerate(stappen) if "er verandert niets" in stap["besluit"]["reden"])

    def ander_doel(stap):
        stap["besluit"]["doel"] = {"bitcoin": (stap["besluit"]["doel"]["bitcoin"] + 0.5) % 1.0}

    def geen_doel(stap):
        stap["besluit"]["doel"] = None

    def toch_een_doel(stap):
        stap["besluit"]["doel"] = {"bitcoin": 0.5}

    def andere_zekerheid(stap):
        stap["besluit"]["zekerheid"] = 0.123

    for nummer, bewerking, woord in (
        (met_doel, ander_doel, "niet de middelste positie"),
        (met_doel, geen_doel, "geen voorstel"),
        (zonder_groep, toch_een_doel, "zonder groep van 3"),
        (met_doel, andere_zekerheid, "de zekerheid of de weerlegging"),
    ):
        (probleem,) = oefenen.controleer_besluiten(gewijzigd(spel, stap=(nummer, bewerking)))
        assert woord in probleem


def test_een_order_die_de_spelregels_breekt_valt_op(spellen):
    goud, munt = spellen["goud"], spellen["bitcoin"]

    def met_orders(spel, bewerk):
        kopie = gewijzigd(spel)
        kopie.uitkomst.uitvoeringen[:] = bewerk(list(kopie.uitkomst.uitvoeringen))
        return oefenen.controleer_uitvoering(kopie)

    eerste = goud.uitkomst.uitvoeringen[0]
    assert any("niet de eerstvolgende koers" in p for p in met_orders(goud, lambda o: [replace(o[0], prijs=o[0].prijs * 1.01)] + o[1:]))
    assert any("bij het besluit al was" in p for p in met_orders(goud, lambda o: [replace(o[0], besloten_op=o[0].tijd)] + o[1:]))
    assert any("niet die van deze markt" in p for p in met_orders(goud, lambda o: [replace(o[0], kosten=0.0)] + o[1:]))
    assert any("meer verkocht dan er was" in p for p in met_orders(goud, lambda o: [replace(o[0], stuks=-abs(o[0].stuks))] + o[1:]))
    assert any("zonder koers" in p for p in met_orders(goud, lambda o: [replace(o[0], tijd=o[0].tijd + timedelta(hours=1))] + o[1:]))

    # Een tweede order op de handelsdag na de eerste: bij het metaal mag dat niet, bij de munt wel.
    volgende_dag = next(koers for koers in goud.markt.koersen if koers.tijd > eerste.tijd)
    te_vroeg = replace(eerste, tijd=volgende_dag.tijd, prijs=volgende_dag.slot)
    assert any("binnen 2 handelsdagen" in p for p in met_orders(goud, lambda o: [o[0], te_vroeg]))
    order = munt.uitkomst.uitvoeringen[0]
    kaars = next(koers for koers in munt.markt.koersen if koers.tijd > order.tijd)
    meteen = replace(order, tijd=kaars.tijd, prijs=kaars.open, besloten_op=kaars.opent)
    assert met_orders(munt, lambda o: [o[0], meteen]) == []
    # Bij de munt geldt de opening van de kaars die na het besluit begint, niet een kaars die al liep.
    assert any("niet de eerstvolgende koers" in p for p in met_orders(munt, lambda o: [replace(o[0], besloten_op=o[0].besloten_op + timedelta(hours=1))] + o[1:]))

    te_vol = gewijzigd(goud)
    te_vol.uitkomst.verloop[5] = replace(te_vol.uitkomst.verloop[5], belegd=1.2)
    assert any("buiten 0 tot 100 procent" in p for p in oefenen.controleer_uitvoering(te_vol))

    def geweigerd(stap):
        stap["oordeel"] = {"akkoord": False, "reden": "hefboom is niet toegestaan"}

    assert any("de bewakers weigerden" in p for p in oefenen.controleer_uitvoering(gewijzigd(goud, stap=(3, geweigerd))))


def test_een_kasboek_dat_niet_klopt_valt_op(spellen, tmp_path):
    alles = [spellen["goud"], spellen["bitcoin"]]
    regels = (spellen["map"] / "kasboek.jsonl").read_text(encoding="utf-8").splitlines()

    def problemen(regels, plafond=A1.maandplafond):
        pad = tmp_path / "kasboek.jsonl"
        pad.write_text("\n".join(regels) + "\n", encoding="utf-8")
        return oefenen.controleer_kasboek(pad, "A1-oefenen", alles, plafond)[0]

    assert problemen(regels) == []
    assert any("posten in het kasboek op" in p for p in problemen(regels[:-1]))
    assert any("een ander bedrag" in p for p in problemen(regels[:-1] + [regels[-1].replace('"dollar":', '"dollar":1')]))
    verplaatst = json.loads(regels[0])
    verplaatst["tijd"] = "2026-12-08T22:00:00Z"
    assert any("een maand die niet is nagespeeld" in p for p in problemen([json.dumps(verplaatst)] + regels[1:]))
    assert any("boven het maandplafond" in p for p in problemen(regels, plafond=0.001))


def test_een_tweede_keer_die_opnieuw_vraagt_of_anders_besluit_valt_op(spellen):
    goud, map_ = spellen["goud"], spellen["map"]
    opnieuw = speel(goud.markt, map_)  # hetzelfde boek: alles komt eruit
    assert opnieuw.gesteld == 0 and opnieuw.uit_het_boek == 33
    assert oefenen.controleer_herhaling(goud, opnieuw) == []

    assert any("opnieuw aan het model gesteld" in p for p in oefenen.controleer_herhaling(goud, replace(opnieuw, gesteld=2)))
    assert any("uit het boek" in p for p in oefenen.controleer_herhaling(goud, replace(opnieuw, uit_het_boek=31)))

    def ander_besluit(stap):
        stap["besluit"]["reden"] = "iets anders"

    assert any("andere besluiten" in p for p in oefenen.controleer_herhaling(goud, gewijzigd(opnieuw, stap=(2, ander_besluit))))
    zonder_order = gewijzigd(opnieuw)
    zonder_order.uitkomst.uitvoeringen.pop()
    assert any("andere orders" in p for p in oefenen.controleer_herhaling(goud, zonder_order))


def test_een_fout_komt_in_het_verslag_en_de_opstelling_werkt_dan_niet(tmp_path, monkeypatch):
    # Een handelaar die het dossier van de verkeerde markt krijgt: het label klopt niet met de koersen.
    goud, munt = twee_markten()
    echte = type(goud).instellingen
    monkeypatch.setattr(type(goud), "instellingen", lambda markt: {**echte(markt), "markt": "zilver, in euro"})
    kort = {"eerste": date(2021, 11, 1), "laatste": date(2021, 11, 12), "deelnemers": [A1], "apart_proces": False}
    verslag = oefenen.oefen([goud], tmp_path / "uit", **kort)
    controles = verslag["deelnemers"]["A1"]["controles"]
    assert not verslag["werkt"] and not controles["dossier_is_wat_op_die_dag_bekend_was"]["klopt"]
    assert controles["dossier_is_wat_op_die_dag_bekend_was"]["aantal_problemen"] == 10
    assert len(controles["dossier_is_wat_op_die_dag_bekend_was"]["problemen"]) == oefenen.MAX_GEMELD
    assert controles["elke_handelsdag_een_vraag_met_vijf_antwoorden"]["klopt"]
    assert "KLOPT NIET: dossier is wat op die dag bekend was (10 problemen)" in verslag["samenvatting"]
    assert verslag["samenvatting"].endswith("De opstelling werkt: NEE")


# ------------------------------------------------------------- de wacht bij het logboek


def test_zonder_vastgelegde_keuzes_wordt_er_niet_geoefend(tmp_path):
    (tmp_path / "voorregistraties").mkdir()
    (tmp_path / "voorregistraties" / "A1.md").write_text("de tekst\n", "utf-8")
    logboek = Logboek(tmp_path / "logboek.jsonl")
    logboek.registreer_hypothese("A1", "De handelaar op gevoel", "voorregistraties/A1.md", "2026-12-07")
    with pytest.raises(Geweigerd, match="eerst opschrijven, dan oefenen"):
        vastgelegd_oefenen(logboek)
    logboek.leg_vast("A1", oefenen.ONDERWERP, {"vast": {**oefenen.vast(), "jaar": 2021}})
    with pytest.raises(Geweigerd, match="anders dan in het logboek"):
        vastgelegd_oefenen(logboek)
    logboek.leg_vast("A1", oefenen.ONDERWERP, {"vast": oefenen.vast(), "uitleg": "het laatste jaar"})
    assert vastgelegd_oefenen(logboek)["uitleg"] == "het laatste jaar"
