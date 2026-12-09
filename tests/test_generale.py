"""De generale repetitie van het naspelen, en de wacht bij het logboek vóór de repetitie en vóór het naspelen.

Alles op verzonnen koersen en met een nepmodel. De commando's lezen hier geen echte
koersbestanden: de vier markten en de wisselkoers komen uit ``duelhulp``.
"""

import json
from dataclasses import replace
from datetime import date
from types import MappingProxyType

import pytest

from duelhulp import WEINIG, eurusd, nep, vier_markten
from halal_ebt.gevoel import draai, generale, lat, naspelen, oefenen
from halal_ebt.gevoel.deelnemers import A1, A2, NASPELEN
from halal_ebt.gevoel.draai import Geweigerd, vastgelegd_generale, vastgelegd_naspelen
from halal_ebt.gevoel.markten import VOLGORDE
from halal_ebt.logboek import Logboek

KORT = {"eerste": date(2021, 11, 1), "laatste": date(2021, 11, 19)}  # 15 werkdagen en 19 dagen: 68 vragen
EXTRA = (
    "afgebroken_en_verdergegaan_zonder_iets_opnieuw_te_vragen",
    "hard_afgebroken_tijdens_een_vraag_telt_als_geen_antwoord_met_het_hoogste_bedrag",
    "narekenen_uit_het_antwoordenboek_geeft_hetzelfde",
    "de_lat_is_uit_te_rekenen",
)


def repeteer(uit, **keuzes) -> dict:
    """Een korte repetitie in dit proces, die na twintig vragen met opzet stopt."""
    keuzes = {**KORT, "onderbreek_na": 20, "willekeurige_handelaren": WEINIG, **keuzes}
    return generale.repeteer(vier_markten(), uit, eurusd=eurusd(), apart_proces=False, **keuzes)


def sleutels(inhoud) -> set[str]:
    if isinstance(inhoud, dict):
        return set(inhoud).union(*(sleutels(waarde) for waarde in inhoud.values()))
    if isinstance(inhoud, list):
        return set().union(*(sleutels(deel) for deel in inhoud))
    return set()


# ------------------------------------------------------------------- de repetitie


def test_de_generale_speelt_elke_deelnemer_vier_keer_en_rekent_alles_na(tmp_path):
    uit = tmp_path / "uit"
    verslag = repeteer(uit)

    assert verslag["werkt"] and verslag["de_deelnemers_zijn_onderling_te_vergelijken"]["klopt"]
    assert verslag["samenvatting"].endswith("De opstelling werkt: ja") and "KLOPT NIET" not in verslag["samenvatting"]
    assert (verslag["arena"], verslag["eerste"], verslag["laatste"]) == ("generale", "2021-11-01", "2021-11-19")
    assert verslag["vast"] is None  # een proef met andere keuzes dan in het logboek
    assert list(verslag["deelnemers"]) == ["A1", "A2"]
    for naam, deel in verslag["deelnemers"].items():
        assert deel["werkt"] and deel["post"] == f"{naam}-generale" and deel["eerste_run_gestopt_na_vragen"] == 20
        assert len(deel["controles"]) == 11 and tuple(deel["controles"])[-4:] == EXTRA
        # De tweede run brak hard af tijdens vraag 21: die telt als gesteld, zonder antwoord.
        assert deel["tweede_run_brak_hard_af"] is True
        assert sorted(cijfers["afgebroken_tijdens_de_vraag"] for cijfers in deel["markten"].values()) == [0, 0, 0, 1]
        assert all(controle == {"klopt": True, "aantal_problemen": 0, "problemen": []} for controle in deel["controles"].values())
        assert {markt: cijfers["vragen"] for markt, cijfers in deel["markten"].items()} == {"goud": 15, "zilver": 15, "bitcoin": 19, "ether": 19}
        # Elke vraag is over de runs samen precies één keer gesteld en geboekt, ook de vraag waarin een run afbrak.
        assert deel["kosten"]["posten"] == 5 * 68
        posten = oefenen.posten_van(uit / f"kasboek-generale-{naam}.jsonl", f"{naam}-generale")
        assert len(posten) == 5 * 68 and len((uit / f"boek-generale-{naam}.jsonl").read_text("utf-8").splitlines()) == 68
        assert set(deel["kosten"]) == {
            "posten", "verzonnen_dollar", "verzonnen_euro", "duurste_maand_dollar", "maandplafond_dollar",
            "eenmalig_plafond_dollar", "eenmalig_plafond_op",
        }  # fmt: skip
    a1, a2 = verslag["deelnemers"]["A1"], verslag["deelnemers"]["A2"]
    assert a1["markten"] == a2["markten"] and a2["kosten"]["verzonnen_dollar"] > 10 * a1["kosten"]["verzonnen_dollar"]
    assert a1["kosten"]["eenmalig_plafond_dollar"] == 4.00 and a2["kosten"]["eenmalig_plafond_dollar"] == 88.00
    assert "A1 (met het tarief en de plafonds van claude-haiku-5-5; de kosten zijn verzonnen):" in verslag["samenvatting"]
    assert verslag["samenvatting"].count("de eerste run stopte met opzet na 20 vragen") == 2
    assert verslag["samenvatting"].count("de tweede run brak met opzet hard af terwijl de volgende vraag bij het model lag") == 2
    assert verslag["samenvatting"].count("1 keer brak een run af terwijl de vraag bij het model lag") == 2

    # Het verslag op schijf is hetzelfde. Van de lat staat er alleen in dát ze uit te rekenen is: geen enkel bedrag.
    tekst = (uit / "generale.json").read_text(encoding="utf-8")
    assert json.loads(tekst) == verslag
    namen = sleutels(verslag)
    assert not namen & {"lat", "punten", "oordeel", "erbij", "waarde", "eindwaarde", "rendement", "verloop", "kas", "stuks", "belegd", "prijs"}
    assert not any("_min_" in naam or naam.endswith("_euro") and naam != "verzonnen_euro" for naam in namen)
    assert "standaardfouten" not in tekst and "min vasthouden" not in tekst
    assert sorted(pad.name for pad in uit.iterdir()) == sorted(
        ["generale.json"]
        + [f"{soort}-generale-{naam}.jsonl" for soort in ("boek", "kasboek") for naam in ("A1", "A2")]
        + [f"run-generale-{naam}-{markt}.jsonl" for naam in ("A1", "A2") for markt in VOLGORDE]
    )

    with pytest.raises(oefenen.AlGeoefend, match="niet leeg"):
        repeteer(uit)


def test_met_de_vastgelegde_keuzes_staat_dat_in_het_verslag(tmp_path):
    kort = {"eerste": date(2021, 11, 1), "laatste": date(2021, 11, 3)}
    verslag = repeteer(tmp_path / "uit", deelnemers=[A1], onderbreek_na=generale.ONDERBREEK_NA, willekeurige_handelaren=lat.WILLEKEURIGE_HANDELAREN, **kort)
    assert verslag["vast"] == generale.vast() and verslag["werkt"]
    # Twaalf vragen is minder dan de 300 waarna de eerste run stopt: dan is er niets af te breken.
    deel = verslag["deelnemers"]["A1"]
    assert deel["eerste_run_gestopt_na_vragen"] is None and deel["controles"][EXTRA[0]]["klopt"]
    assert deel["tweede_run_brak_hard_af"] is False and deel["controles"][EXTRA[1]]["klopt"]
    assert "de eerste run stopte met opzet" not in verslag["samenvatting"] and "brak" not in verslag["samenvatting"]
    assert "de deelnemers zijn onderling te vergelijken" not in verslag["samenvatting"]  # er is er maar één


def test_de_keuzes_van_de_generale_zijn_die_van_het_oefenen_en_het_naspelen():
    vast = generale.vast()
    assert list(vast) == [*oefenen.vast(), "onderbreek_na", "harde_afbreking", "naspelen"]
    assert {sleutel: vast[sleutel] for sleutel in oefenen.vast()} == oefenen.vast()
    assert vast["onderbreek_na"] == 300 and vast["naspelen"] == naspelen.vast()
    assert "breekt een run met opzet hard af terwijl de eerstvolgende vraag bij het model ligt" in vast["harde_afbreking"]
    assert generale.ONDERWERP == "generale repetitie van het naspelen"
    assert generale.ONDERWERP_UITSLAG == "uitslag van de generale repetitie"
    json.dumps(generale.vast())  # het past zo in het logboek


def test_raakt_het_eenmalige_plafond_op_dan_loopt_de_generale_ook_dat_pad(tmp_path):
    krap = replace(A1, eenmalig=MappingProxyType({**A1.eenmalig, NASPELEN: 0.035}))
    verslag = repeteer(tmp_path / "uit", deelnemers=[krap])
    deel = verslag["deelnemers"]["A1"]
    assert verslag["werkt"] and deel["eerste_run_gestopt_na_vragen"] == 20
    op = deel["kosten"]["eenmalig_plafond_op"]
    assert op is not None and "2021-11-04" <= op["dag"] <= "2021-11-12" and op["markt"] in VOLGORDE
    gevraagd = sum(cijfers["vragen"] for cijfers in deel["markten"].values())
    niet_meer = sum(cijfers["niet_gevraagd_na_het_eenmalige_plafond"] for cijfers in deel["markten"].values())
    assert 20 < gevraagd < 68 and gevraagd + niet_meer == 68 and deel["kosten"]["verzonnen_dollar"] <= 0.035
    assert f"het eenmalige plafond raakte op {op['dag']} op (bij {op['markt']})" in verslag["samenvatting"]


def test_een_fout_in_de_opstelling_komt_in_het_verslag(tmp_path, monkeypatch):
    # Een handelaar die het dossier van de verkeerde markt krijgt: het label klopt niet met de koersen.
    markt = type(vier_markten()[0])
    echte = markt.instellingen
    monkeypatch.setattr(markt, "instellingen", lambda zelf: {**echte(zelf), "markt": "platina, in euro"})
    kort = {"eerste": date(2021, 11, 1), "laatste": date(2021, 11, 5), "deelnemers": [A1], "onderbreek_na": 5}
    verslag = repeteer(tmp_path / "uit", **kort)
    controles = verslag["deelnemers"]["A1"]["controles"]
    assert not verslag["werkt"] and not controles["dossier_is_wat_op_die_dag_bekend_was"]["klopt"]
    assert controles["dossier_is_wat_op_die_dag_bekend_was"]["aantal_problemen"] == 20
    assert controles["elke_handelsdag_een_vraag_of_een_plafond"]["klopt"] and controles[EXTRA[2]]["klopt"]
    assert "KLOPT NIET: dossier is wat op die dag bekend was (20 problemen)" in verslag["samenvatting"]
    assert verslag["samenvatting"].endswith("De opstelling werkt: NEE")
    assert json.loads((tmp_path / "uit" / "generale.json").read_text("utf-8")) == verslag


# ------------------------------------------------------------- de wacht bij het logboek


def logboek_met(map_, namen=("A1", "A2")) -> Logboek:
    (map_ / "voorregistraties").mkdir(parents=True)
    (map_ / "voorregistraties" / "A1.md").write_text("de tekst\n", "utf-8")
    logboek = Logboek(map_ / "logboek.jsonl")
    for naam in namen:
        logboek.registreer_hypothese(naam, "De handelaar op gevoel", "voorregistraties/A1.md", "2026-12-07")
    return logboek


def datamap(map_):
    """Een map met de bestanden waar de vier reeksen uit komen. De inhoud doet er hier niet toe, de vingerafdruk wel."""
    for naam in draai.bestanden(map_):
        (map_ / naam).parent.mkdir(parents=True, exist_ok=True)
        (map_ / naam).write_text(f"verzonnen inhoud van {naam}\n", encoding="utf-8")
    return map_


def test_zonder_vastgelegde_keuzes_wordt_er_niet_gerepeteerd(tmp_path):
    logboek = logboek_met(tmp_path)
    with pytest.raises(Geweigerd, match="eerst opschrijven, dan repeteren"):
        vastgelegd_generale(logboek)
    logboek.leg_vast("A1", generale.ONDERWERP, {"vast": {**generale.vast(), "onderbreek_na": 100}})
    with pytest.raises(Geweigerd, match="anders dan in het logboek"):
        vastgelegd_generale(logboek)
    anders = {**generale.vast(), "naspelen": {**naspelen.vast(), "storing_op_rij": 5}}
    logboek.leg_vast("A1", generale.ONDERWERP, {"vast": anders})
    with pytest.raises(Geweigerd, match="anders dan in het logboek"):
        vastgelegd_generale(logboek)
    logboek.leg_vast("A1", generale.ONDERWERP, {"vast": generale.vast(), "uitleg": "het jaar van het oefenen"})
    assert vastgelegd_generale(logboek)["uitleg"] == "het jaar van het oefenen"


def inrichting(data, **anders) -> dict:
    keuze = {
        "vast": naspelen.vast(),
        "eerste": "2021-11-01",
        "laatste": {"goud": "2021-11-09", "zilver": "2021-11-09", "bitcoin": "2021-11-10", "ether": "2021-11-10"},
        "bestanden": draai.vingerafdrukken(data),
    }
    return {**keuze, **anders}


def test_het_naspelen_begint_pas_als_alles_in_het_logboek_staat(tmp_path):
    data = datamap(tmp_path / "data")
    with pytest.raises(Geweigerd, match="A1 staat niet in het logboek"):
        vastgelegd_naspelen(logboek_met(tmp_path / "leeg", namen=("A2",)), A1, data)

    logboek = logboek_met(tmp_path / "goed")
    with pytest.raises(Geweigerd, match="geen vastlegging van: uitslag van de geheugentest"):
        vastgelegd_naspelen(logboek, A1, data)
    logboek.leg_vast("A1", draai.ONDERWERP_GEHEUGENTEST, {"kennisgrens": None, "schone_tijd_begint": None})
    with pytest.raises(Geweigerd, match="A1 heeft geen schone tijd: hij speelt niet na"):
        vastgelegd_naspelen(logboek, A1, data)
    logboek.leg_vast("A1", draai.ONDERWERP_GEHEUGENTEST, {"kennisgrens": "2021-09", "schone_tijd_begint": "2021-11-01"})

    # Eerst de generale repetitie: met de keuzes van de code, en met een uitslag waarin de opstelling werkte.
    with pytest.raises(Geweigerd, match="geen generale repetitie met de keuzes van de code.*eerst repeteren, dan naspelen"):
        vastgelegd_naspelen(logboek, A1, data)
    logboek.leg_vast("A1", generale.ONDERWERP, {"vast": {**generale.vast(), "naspelen": {**naspelen.vast(), "storing_op_rij": 5}}})
    with pytest.raises(Geweigerd, match="geen generale repetitie met de keuzes van de code"):
        vastgelegd_naspelen(logboek, A1, data)
    logboek.leg_vast("A1", generale.ONDERWERP, {"vast": generale.vast()})
    with pytest.raises(Geweigerd, match="geen generale repetitie waarin de opstelling werkte"):
        vastgelegd_naspelen(logboek, A1, data)
    logboek.leg_vast("A1", generale.ONDERWERP_UITSLAG, {"werkt": False})
    with pytest.raises(Geweigerd, match="geen generale repetitie waarin de opstelling werkte"):
        vastgelegd_naspelen(logboek, A1, data)
    logboek.leg_vast("A1", generale.ONDERWERP_UITSLAG, {"werkt": True})

    with pytest.raises(Geweigerd, match="geen vastlegging van: inrichting van het naspelen"):
        vastgelegd_naspelen(logboek, A1, data)

    for keuze, woord in (
        (inrichting(data, vast={**naspelen.vast(), "willekeurige_handelaren": 100}), "de keuzes in de code zijn anders"),
        (inrichting(data, eerste="2021-11-02"), "niet op de eerste dag van zijn schone tijd"),
        (inrichting(data, laatste={"goud": "2021-11-09", "zilver": "2021-11-09", "bitcoin": "2021-11-10"}), "niet voor elke markt de laatste dag"),
        (inrichting(data, laatste="2021-11-10"), "niet voor elke markt de laatste dag"),
        (inrichting(data, bestanden={**draai.vingerafdrukken(data), "ecb/eurusd.csv": "99"}), "de bestanden zijn niet dezelfde"),
    ):
        logboek.leg_vast("A1", draai.ONDERWERP_NASPELEN, keuze)
        with pytest.raises(Geweigerd, match=woord):
            vastgelegd_naspelen(logboek, A1, data)

    logboek.leg_vast("A1", draai.ONDERWERP_NASPELEN, inrichting(data))
    with pytest.raises(Geweigerd, match="nog niet aangemeld als kluistoets: eerst aanmelden, dan draaien"):
        vastgelegd_naspelen(logboek, A1, data)
    logboek.registreer_poging("A1", {"arena": "oefenronde"}, "2021-11-01", "2021-11-10")  # geen kluistoets
    with pytest.raises(Geweigerd, match="nog niet aangemeld als kluistoets"):
        vastgelegd_naspelen(logboek, A1, data)
    poging = logboek.registreer_poging("A1", {"arena": "naspelen"}, "2021-11-01", "2021-11-10", kluis=True)["nr"]

    vast = vastgelegd_naspelen(logboek, A1, data)
    assert vast == {
        "eerste": date(2021, 11, 1),
        "laatste": {"goud": date(2021, 11, 9), "zilver": date(2021, 11, 9), "bitcoin": date(2021, 11, 10), "ether": date(2021, 11, 10)},
        "poging": poging,
    }
    # De vastlegging van A1 geldt niet voor A2: elke deelnemer heeft zijn eigen schone tijd en zijn eigen aanmelding.
    with pytest.raises(Geweigerd, match="bij A2 geen vastlegging van: uitslag van de geheugentest"):
        vastgelegd_naspelen(logboek, A2, data)

    # Verandert de data na de vastlegging, dan draait er niets.
    (data / "ecb" / "eurusd.csv").write_text("een nieuwere reeks\n", encoding="utf-8")
    with pytest.raises(Geweigerd, match="de bestanden zijn niet dezelfde"):
        vastgelegd_naspelen(logboek, A1, data)
    datamap(data)

    # Staat de uitkomst in het logboek, dan draait het naspelen niet nog eens. Narekenen mag wel.
    logboek.registreer_uitkomst(poging, {"oordeel": "geen oordeel"})
    with pytest.raises(Geweigerd, match="heeft al een uitkomst: het draait per deelnemer één keer"):
        vastgelegd_naspelen(logboek, A1, data)
    assert vastgelegd_naspelen(logboek, A1, data, narekenen=True) == vast

    (tmp_path / "goed" / "voorregistraties" / "A1.md").write_text("een andere tekst\n", "utf-8")
    with pytest.raises(Geweigerd, match="het logboek klopt niet"):
        vastgelegd_naspelen(logboek, A1, data, narekenen=True)


# ----------------------------------------------------------------- het commando


VAST = {
    "eerste": date(2021, 11, 1),
    "laatste": {"goud": date(2021, 11, 9), "zilver": date(2021, 11, 9), "bitcoin": date(2021, 11, 10), "ether": date(2021, 11, 10)},
    "poging": 7,
}


@pytest.fixture
def verzonnen(monkeypatch):
    """Het commando leest hier geen koersbestanden: het krijgt de verzonnen markten, in dit proces."""
    echte = naspelen.naspeel
    extra = {"apart_proces": False, "willekeurige_handelaren": WEINIG}
    monkeypatch.setattr(draai.markten, "markten", lambda map_: vier_markten())
    monkeypatch.setattr(draai.laders, "ecb_reeks", lambda pad, reeks: eurusd())
    monkeypatch.setattr(draai.naspelen, "naspeel", lambda *vast, **keuzes: echte(*vast, **{**keuzes, **extra}))
    return extra


def test_het_commando_stopt_netjes_gaat_verder_en_schrijft_dan_de_uitslag(tmp_path, verzonnen):
    uit, pad = tmp_path / "uit", tmp_path / "uit" / "naspelen-A1.json"
    tikken = iter(range(0, 100_000, 30))  # elke blik op de klok is een halve minuut later
    verzonnen["klok"] = lambda: float(next(tikken))
    code, tekst = draai.draai_naspelen(A1, tmp_path / "data", uit, VAST, nep, minuten=10)
    assert code == 3 and not pad.exists()
    assert tekst.startswith("Naspelen van A1 (claude-haiku-5-5):\n  gestopt vóór het eind: de tijd voor deze run is om (10 minuten)")
    gesteld = len((uit / "boek-naspelen-A1.jsonl").read_text("utf-8").splitlines())
    assert gesteld == 19  # de twintigste blik op de klok is tien minuten na de eerste

    # Narekenen op een boek dat niet af is: gestopt, en later opnieuw.
    code, tekst = draai.draai_naspelen(A1, tmp_path / "data", uit, VAST, nep, narekenen=True)
    assert code == 1 and "het antwoordenboek is niet af" in tekst and not pad.exists()

    del verzonnen["klok"]
    regels = []
    code, tekst = draai.draai_naspelen(A1, tmp_path / "data", uit, VAST, nep, meld=regels.append)
    assert code == 0 and tekst.startswith("Naspelen van A1 (claude-haiku-5-5), 2021-11-01 tot en met 2021-11-10:")
    verslag = json.loads(pad.read_text("utf-8"))
    assert verslag["samenvatting"] == tekst and verslag["klopt"] and verslag["deelnemer"] == "A1"
    assert verslag["laatste"] == {"goud": "2021-11-09", "zilver": "2021-11-09", "bitcoin": "2021-11-10", "ether": "2021-11-10"}
    assert {markt: cijfers["vragen"] for markt, cijfers in verslag["markten"].items()} == {"goud": 7, "zilver": 7, "bitcoin": 10, "ether": 10}
    assert len((uit / "boek-naspelen-A1.jsonl").read_text("utf-8").splitlines()) == 34 and regels == []

    # Narekenen geeft dezelfde uitslag, vraagt niets en schrijft niets weg.
    voor = {bestand.name: bestand.read_bytes() for bestand in uit.iterdir()}

    def mag_niet(deelnemer):
        raise AssertionError("narekenen maakt geen echt model")

    code, opnieuw = draai.draai_naspelen(A1, tmp_path / "data", uit, VAST, mag_niet, narekenen=True)
    assert code == 0 and opnieuw == tekst and {bestand.name: bestand.read_bytes() for bestand in uit.iterdir()} == voor


def test_het_commando_meldt_een_controle_die_niet_klopt_en_data_die_niet_bij_is(tmp_path, verzonnen, monkeypatch):
    monkeypatch.setattr(draai.laders, "ecb_reeks", lambda pad, reeks: eurusd(tot=date(2021, 10, 29)))
    code, tekst = draai.draai_naspelen(A1, tmp_path / "data", tmp_path / "oud", VAST, nep)
    assert code == 2 and tekst.startswith("geweigerd: op 2021-11-") and "ververs de data" in tekst
    assert not (tmp_path / "oud").exists()  # vóór de eerste vraag: er is niets gevraagd en niets geboekt

    monkeypatch.setattr(draai.laders, "ecb_reeks", lambda pad, reeks: eurusd())
    markt = type(vier_markten()[0])
    echte = markt.instellingen
    monkeypatch.setattr(markt, "instellingen", lambda zelf: {**echte(zelf), "markt": "platina, in euro"})
    code, tekst = draai.draai_naspelen(A1, tmp_path / "data", tmp_path / "fout", VAST, nep)
    assert code == 4 and "KLOPT NIET: dossier is wat op die dag bekend was (34 problemen)" in tekst
    assert not json.loads((tmp_path / "fout" / "naspelen-A1.json").read_text("utf-8"))["klopt"]


def test_het_naspelen_draait_per_deelnemer_en_weigert_zonder_vastlegging(tmp_path, capsys):
    data, uit = datamap(tmp_path / "data"), tmp_path / "uit"
    logboek = logboek_met(tmp_path / "logboek", namen=("A2",))
    vast = ["naspelen", "--data", str(data), "--uit", str(uit), "--logboek", str(logboek.pad)]
    for argumenten in (vast, vast + ["--deelnemer", "A1", "--deelnemer", "A2"]):
        with pytest.raises(SystemExit) as gestopt:
            draai._hoofd(argumenten)
        assert gestopt.value.code == 2 and "geef precies één --deelnemer" in capsys.readouterr().err
    assert draai._hoofd(vast + ["--deelnemer", "A1"]) == 2
    assert "geweigerd: A1 staat niet in het logboek" in capsys.readouterr().err
    assert draai._hoofd(vast + ["--deelnemer", "A2", "--narekenen"]) == 2
    assert "geweigerd: in het logboek staat bij A2 geen vastlegging van: uitslag van de geheugentest" in capsys.readouterr().err
    assert not uit.exists()
