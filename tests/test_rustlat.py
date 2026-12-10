"""De lat 'rust': ongeveer het rendement van vasthouden, met duidelijk kleinere dalen."""

from dataclasses import replace
from datetime import datetime

import pytest

from halal_ebt import eisen
from halal_ebt.eisen import (
    C1,
    H1,
    H2,
    LAT_RENDEMENT,
    LAT_RUST,
    ONDERWERP_LAT,
    RUSTLAT,
    Speelveld,
    ToetsGeweigerd,
    kluistoets,
    latkeuze,
    ontwikkeltoets,
)
from halal_ebt.kern import UTC
from halal_ebt.kosten import Kostenmodel
from halal_ebt.maatstaven import grootste_terugval, totaalrendement
from halal_ebt.tijdmachine import speel
from halal_ebt.wereld import Wereld
from hulp import dagkaarsen
from test_eisen import K1, MAANDAG, P1, WEKEN, boek, patroon, toeval, uitkomst_van

GOEDKOOP = Kostenmodel("goedkoop", commissie=0.0002)
R1 = replace(K1, hypothese="R1", lat=LAT_RUST)  # K1 op de lat 'rust'
R0 = replace(R1, hypothese="R0", plateau=())  # en zonder buurvarianten
# Een halfjaar: twintig weken 2 procent omhoog met vier losse dipjes van 2 procent, en dan vier weken 3 procent omlaag.
HALFJAAR = ([0.02] * 4 + [-0.02]) * 4 + [0.02] * 4 + [-0.03] * 4


def dipjes_en_dalen(weken: int = WEKEN) -> list:
    """Een stijgende markt met losse dipjes en eens per halfjaar een lange daling.

    De regel van K1 stapt na elke slechte week uit. Aan de dipjes verliest hij: hij mist de week van
    herstel. Van de lange daling pakt hij alleen de eerste week mee. Samen houdt hij iets minder over
    dan vasthouden, met een veel kleiner dal.
    """
    sloten, slot = [], 100.0
    for week in range(weken):
        factor = (1.0 + HALFJAAR[week % len(HALFJAAR)]) ** (1 / 7)
        for _ in range(7):
            slot *= factor
            sloten.append(slot)
    return dagkaarsen(sloten, begin=MAANDAG, instrument="munt")


def rustboek(map_, plan):
    logboek = boek(map_, plan)
    logboek.leg_vast(plan.hypothese, ONDERWERP_LAT, latkeuze(plan))
    return logboek


def toets(plan, koersen, logboek, kosten=GOEDKOOP):
    return ontwikkeltoets(plan, "munt", Speelveld(koersen, kosten=kosten), logboek, apart_proces=False)


def test_de_oude_plannen_houden_hun_lat_en_een_plan_kiest_uit_twee():
    assert (H1.lat, H2.lat, C1.lat, K1.lat) == (LAT_RENDEMENT,) * 4
    with pytest.raises(ValueError, match="de lat is"):
        replace(K1, lat="gevoel")
    with pytest.raises(ValueError, match="past nog niet op een paar"):
        replace(P1, lat=LAT_RUST)
    with pytest.raises(ToetsGeweigerd, match="niets voor vast te leggen"):
        latkeuze(K1)


def test_de_maat_noemt_de_getallen_van_de_code():
    tekst = " ".join(RUSTLAT)
    assert "minstens 75 procent" in tekst and eisen.RUST_BEHOUD == 0.75
    assert "hooguit twee derde" in tekst and eisen.RUST_TERUGVAL == pytest.approx(2 / 3)
    assert latkeuze(R1) == {"lat": "rust", "behoud": 0.75, "terugval": eisen.RUST_TERUGVAL, "maat": list(RUSTLAT)}


def test_rustig_vraagt_behoud_van_rendement_en_een_duidelijk_kleiner_dal():
    rustig = eisen._rustig
    assert rustig(0.30, 0.40, 0.10, 0.30)  # 75 procent van het rendement, een derde van het dal
    assert not rustig(0.29, 0.40, 0.10, 0.30)  # te weinig rendement over
    assert not rustig(0.40, 0.40, 0.21, 0.30)  # het dal is niet duidelijk kleiner
    assert rustig(0.40, 0.40, 0.20, 0.30)  # precies twee derde telt
    assert rustig(-0.10, -0.10, 0.10, 0.30) and not rustig(-0.11, -0.10, 0.10, 0.30)  # bij verlies: niet meer verliezen
    assert not rustig(0.50, 0.40, 0.0, 0.0)  # vasthouden had geen dal: er valt niets rustiger te doen


def test_zonder_vastgelegde_lat_begint_de_toets_niet(tmp_path):
    logboek = boek(tmp_path, R1)
    with pytest.raises(ToetsGeweigerd, match="leg vóór de eerste test latkeuze"):
        toets(R1, dipjes_en_dalen(), logboek)
    logboek.leg_vast("R1", ONDERWERP_LAT, {**latkeuze(R1), "behoud": 0.5})  # een andere maat dan die van de code
    with pytest.raises(ToetsGeweigerd, match="niet de maat van deze code"):
        toets(R1, dipjes_en_dalen(), logboek)
    assert [regel["soort"] for regel in logboek.regels()] == ["hypothese", "vastlegging"]  # geen poging aangemeld


def test_minder_rendement_met_een_kleiner_dal_haalt_rust_en_zakt_op_rendement(tmp_path):
    koersen = dipjes_en_dalen()
    (tmp_path / "rust").mkdir()
    logboek = rustboek(tmp_path / "rust", R0)
    uitslag = toets(R0, koersen, logboek)

    cijfers = uitkomst_van(logboek)
    assert cijfers["lat"] == "rust" and uitslag.gehaald, uitslag.als_tekst()
    # Minder dan vasthouden, maar minstens driekwart ervan, met hooguit twee derde van het dal.
    assert 0.75 * cijfers["vasthouden"] <= cijfers["rendement"] < cijfers["vasthouden"]
    assert 0 < cijfers["terugval"] <= 2 / 3 * cijfers["terugval_vasthouden"] and cijfers["rustig"]
    assert all(venster["gewonnen"] for venster in cijfers["vensters"]) and cijfers["voorsprong"] < 0
    assert cijfers["dubbele_kosten"]["rustig"] and cijfers["t"] > cijfers["drempel"]
    # De cijfers zijn die van een gewone run over dezelfde periode.
    ontwikkeling = [koers for koers in koersen if koers.tijd < datetime(2020, 1, 1, tzinfo=UTC)]

    def los(strategie, instellingen):
        wereld = Wereld(ontwikkeling, kosten=GOEDKOOP, begin=datetime(2016, 1, 1, tzinfo=UTC))
        return speel(wereld, strategie, {"instrument": "munt", **instellingen}, apart_proces=False).verloop

    regel, vast = los(R0.regel, {"weken": 1}), los(eisen.VASTHOUDEN, {})
    assert cijfers["terugval"] == pytest.approx(grootste_terugval(regel))
    assert cijfers["terugval_vasthouden"] == pytest.approx(grootste_terugval(vast))
    assert cijfers["rendement"] == pytest.approx(totaalrendement(regel))
    tekst = uitslag.als_tekst()
    assert "3 van de 3 vensters rustiger dan vasthouden" in tekst and "tegen hetzelfde belegde deel" in tekst

    kluis = kluistoets(R0, Speelveld(koersen, kosten=GOEDKOOP), logboek, apart_proces=False)["munt"]
    in_de_kluis = uitkomst_van(logboek, -1)["instrumenten"]["munt"]
    assert kluis.gehaald and in_de_kluis["lat"] == "rust" and in_de_kluis["rustig"]
    assert in_de_kluis["voorsprong_per_jaar"] < 0 and "diepste val" in kluis.als_tekst()
    assert logboek.controleer() == []

    # Dezelfde regel op dezelfde koersen, op de lat van H1, H2 en C1: gezakt, want hij verdient minder.
    (tmp_path / "rendement").mkdir()
    gewoon = boek(tmp_path / "rendement", K1)
    assert toets(K1, koersen, gewoon).gezakt_op == [2, 3, 5]
    assert "lat" not in uitkomst_van(gewoon) and "terugval" not in uitkomst_van(gewoon)


def test_het_plateau_telt_ook_op_rust(tmp_path):
    """Met twee weken terugkijken mist de regel te veel van de stijging: het dal is klein, het rendement ook."""
    logboek = rustboek(tmp_path, R1)
    uitslag = toets(R1, dipjes_en_dalen(), logboek)
    buur = uitkomst_van(logboek, -1)
    assert buur["toets"] == "plateau" and buur["lat"] == "rust" and not buur["rustig"]
    assert buur["terugval"] <= 2 / 3 * buur["terugval_vasthouden"] and buur["rendement"] < 0.75 * buur["vasthouden"]
    assert uitslag.gezakt_op == [4] and "2 weken rendement" in uitslag.als_tekst()
    with pytest.raises(ToetsGeweigerd, match="de kluis blijft dicht"):
        kluistoets(R1, Speelveld(dipjes_en_dalen(), kosten=GOEDKOOP), logboek, apart_proces=False)


def test_een_kleiner_dal_zonder_keuze_van_moment_is_geen_bewijs(tmp_path):
    """Wie maar een klein deel belegt, valt minder diep. Hij weet niets, en houdt veel minder over."""
    plan = replace(R1, regel="hulp:Vijfde", min_trades=1)
    logboek = rustboek(tmp_path, plan)
    uitslag = toets(plan, dipjes_en_dalen(), logboek)

    cijfers = uitkomst_van(logboek)
    assert cijfers["terugval"] <= 2 / 3 * cijfers["terugval_vasthouden"]  # het dal is wel kleiner
    assert cijfers["rendement"] < 0.75 * cijfers["vasthouden"] and not cijfers["rustig"]
    assert abs(cijfers["t"]) < cijfers["drempel"]
    assert uitslag.gezakt_op == [2, 3, 5]
    with pytest.raises(ToetsGeweigerd, match="de kluis blijft dicht"):
        kluistoets(plan, Speelveld(dipjes_en_dalen(), kosten=GOEDKOOP), logboek, apart_proces=False)


def test_toeval_zakt_ook_op_rust_en_een_patroon_haalt_het(tmp_path):
    (tmp_path / "toeval").mkdir()
    logboek = rustboek(tmp_path / "toeval", R1)
    assert toets(R1, toeval(), logboek).gezakt_op == [2, 3, 5]
    (tmp_path / "patroon").mkdir()
    logboek = rustboek(tmp_path / "patroon", R1)
    assert toets(R1, patroon(), logboek).gehaald


def test_een_plan_wisselt_niet_van_lat_na_een_uitkomst(tmp_path):
    logboek = boek(tmp_path, K1)
    eerste = toets(K1, toeval(), logboek)
    logboek_regels = logboek.regels()
    # Hetzelfde plan met een andere lat: de vastlegging kan niet meer, en de oude uitkomst blijft staan.
    with pytest.raises(ToetsGeweigerd, match="leg vóór de eerste test latkeuze"):
        toets(replace(K1, lat=LAT_RUST), toeval(), logboek)
    assert logboek.regels() == logboek_regels and toets(K1, toeval(), logboek) == eerste
