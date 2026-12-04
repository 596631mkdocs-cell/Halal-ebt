"""Het logboek en de kluis: eerst opschrijven, dan testen, en knoeien valt op."""

import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from halal_ebt.kern import UTC, Waarneming
from halal_ebt.kluis import buiten_de_kluis, open_de_kluis
from halal_ebt.logboek import KluisAlOpen, Logboek, LogboekFout, _hoofd
from hulp import dagkoers

REPOSITORY = Path(__file__).resolve().parents[1]
MIDDAG = datetime(2020, 1, 1, 12, tzinfo=UTC)  # ruim in het verleden, wat de klok van de computer ook zegt


@pytest.fixture
def logboek(tmp_path):
    """Een logboek met één vastgelegde hypothese, H9."""
    (tmp_path / "voorregistraties").mkdir()
    (tmp_path / "voorregistraties" / "H9.md").write_text("Als A, dan B.\n", encoding="utf-8")
    boek = Logboek(tmp_path / "logboek.jsonl")
    boek.registreer_hypothese("H9", "een proef", "voorregistraties/H9.md", "2026-12-03", tijd=MIDDAG)
    return boek


def _herschrijf(boek, bewerk):
    regels = boek.pad.read_text(encoding="utf-8").splitlines()
    boek.pad.write_text("\n".join(bewerk(regels)) + "\n", encoding="utf-8")


def test_elke_regel_bouwt_voort_op_de_vorige(logboek):
    logboek.voeg_toe("notitie", {"tekst": "tweede regel"})
    eerste, tweede = logboek.regels()
    assert (eerste["nr"], tweede["nr"]) == (1, 2)
    assert eerste["vorige"] == "0" * 64 and tweede["vorige"] == eerste["hash"]
    assert eerste["inhoud"]["geboortedatum"] == "2026-12-03" and len(eerste["inhoud"]["sha256"]) == 64
    assert logboek.controleer() == []


def test_een_regel_achteraf_veranderen_valt_op(logboek):
    logboek.voeg_toe("notitie", {"tekst": "tweede regel"})
    _herschrijf(logboek, lambda regels: [regels[0].replace("een proef", "een succes"), regels[1]])
    assert logboek.controleer() == ["regel 1: de inhoud is achteraf veranderd"]


def test_een_regel_weghalen_valt_op(logboek):
    logboek.voeg_toe("notitie", {"tekst": "een mislukte poging"})
    logboek.voeg_toe("notitie", {"tekst": "derde regel"})
    _herschrijf(logboek, lambda regels: [regels[0], regels[2]])
    assert logboek.controleer() == ["regel 2: het nummer klopt niet", "regel 2: sluit niet aan op de regel ervoor"]


def test_de_tekst_van_een_voorregistratie_veranderen_valt_op(logboek):
    tekst = logboek.pad.parent / "voorregistraties" / "H9.md"
    tekst.write_text("Als A, dan misschien B.\n", encoding="utf-8")
    assert logboek.controleer() == [
        "voorregistraties/H9.md: de tekst is veranderd zonder nieuwe regel in het logboek"
    ]

    logboek.wijzig_hypothese("H9", "voorregistraties/H9.md", "minder stellig")
    assert logboek.controleer() == []
    oud, nieuw = [regel["inhoud"]["sha256"] for regel in logboek.regels()]
    assert oud != nieuw  # de oude vingerafdruk blijft staan

    tekst.write_bytes(tekst.read_bytes().replace(b"\n", b"\r\n"))  # dezelfde tekst, opgeslagen op Windows
    assert logboek.controleer() == []

    tekst.unlink()
    assert logboek.controleer() == ["voorregistraties/H9.md: het bestand ontbreekt"]


def test_eerst_opschrijven_dan_testen(logboek):
    with pytest.raises(LogboekFout, match="eerst opschrijven"):
        logboek.registreer_poging("H10", {"maanden": 12}, "2012-01-01", "2022-12-31")
    with pytest.raises(LogboekFout, match="staat al in het logboek"):
        logboek.registreer_hypothese("H9", "nog een keer", "voorregistraties/H9.md", "2026-12-03")
    with pytest.raises(LogboekFout, match="bestaat niet"):
        logboek.registreer_hypothese("H10", "zonder tekst", "voorregistraties/H10.md", "2026-12-03")
    assert len(logboek.regels()) == 1


def test_elke_poging_telt_en_een_uitkomst_hoort_bij_precies_een_poging(logboek):
    eerste = logboek.registreer_poging("H9", {"maanden": 12}, "2012-01-01", "2022-12-31")
    tweede = logboek.registreer_poging("H9", {"maanden": 9}, "2012-01-01", "2022-12-31")
    assert [poging["inhoud"]["variant"] for poging in logboek.pogingen("H9")] == [{"maanden": 12}, {"maanden": 9}]

    logboek.registreer_uitkomst(eerste["nr"], {"geslaagd": False, "t": 0.4})
    with pytest.raises(LogboekFout, match="heeft al een uitkomst"):
        logboek.registreer_uitkomst(eerste["nr"], {"geslaagd": True, "t": 3.1})
    with pytest.raises(LogboekFout, match="is geen poging"):
        logboek.registreer_uitkomst(1, {"geslaagd": True})
    logboek.registreer_uitkomst(tweede["nr"], {"geslaagd": False, "t": -0.2})
    assert logboek.controleer() == []


def test_na_de_eerste_test_ligt_de_tekst_vast(logboek):
    logboek.wijzig_hypothese("H9", "voorregistraties/H9.md", "vóór de eerste test mag dit")
    logboek.registreer_poging("H9", {"maanden": 12}, "2012-01-01", "2022-12-31")
    with pytest.raises(LogboekFout, match="ligt daarmee vast"):
        logboek.wijzig_hypothese("H9", "voorregistraties/H9.md", "bijschaven na de test")
    with pytest.raises(LogboekFout, match="staat niet in het logboek"):
        logboek.wijzig_hypothese("H10", "voorregistraties/H9.md", "bestaat niet")


def test_een_keuze_vastleggen_kan_alleen_voor_de_eerste_test(logboek):
    assert logboek.vastgelegd("H9") == {}
    logboek.leg_vast("H9", "databron", {"bron": "A"})
    logboek.leg_vast("H9", "kosten", {"spread": 0.001})
    logboek.leg_vast("H9", "databron", {"bron": "B", "reden": "A bleek onvolledig"})  # herzien mag, en blijft zichtbaar
    assert logboek.vastgelegd("H9") == {"databron": {"bron": "B", "reden": "A bleek onvolledig"}, "kosten": {"spread": 0.001}}
    assert [regel["soort"] for regel in logboek.regels()] == ["hypothese"] + ["vastlegging"] * 3
    with pytest.raises(LogboekFout, match="staat niet in het logboek"):
        logboek.leg_vast("H10", "databron", {"bron": "A"})

    logboek.registreer_poging("H9", {"maanden": 12}, "2012-01-01", "2022-12-31")
    with pytest.raises(LogboekFout, match="alleen vóór de eerste test"):
        logboek.leg_vast("H9", "databron", {"bron": "C"})
    assert logboek.vastgelegd("H9")["databron"]["bron"] == "B" and logboek.controleer() == []


def test_een_poging_kan_een_toelichting_dragen(logboek):
    gewoon = logboek.registreer_poging("H9", {"maanden": 12}, "2012-01-01", "2022-12-31")
    herhaald = logboek.registreer_poging("H9", {"maanden": 12}, "2012-01-01", "2022-12-31", toelichting="stroomstoring")
    assert "toelichting" not in gewoon["inhoud"] and herhaald["inhoud"]["toelichting"] == "stroomstoring"
    kluis = open_de_kluis(logboek, "H9", {"maanden": 12}, "2023-01-01", "2026-12-31", toelichting="tot en met november")
    assert kluis["inhoud"]["kluis"] is True and kluis["inhoud"]["toelichting"] == "tot en met november"


def test_de_kluis_gaat_per_hypothese_een_keer_open(logboek):
    (logboek.pad.parent / "voorregistraties" / "H8.md").write_text("Een ander idee.\n", encoding="utf-8")
    logboek.registreer_hypothese("H8", "een ander idee", "voorregistraties/H8.md", "2026-12-03")

    logboek.registreer_poging("H9", {"maanden": 12}, "2012-01-01", "2022-12-31")  # ontwikkelen mag vaker
    regel = open_de_kluis(logboek, "H9", {"maanden": 12}, "2023-01-01", "2026-12-03")
    assert regel["inhoud"]["kluis"] is True
    with pytest.raises(KluisAlOpen):
        open_de_kluis(logboek, "H9", {"maanden": 9}, "2023-01-01", "2026-12-03")
    open_de_kluis(logboek, "H8", {}, "2023-01-01", "2026-12-03")  # een andere hypothese heeft haar eigen kans
    assert logboek.controleer() == []


def test_de_tijd_in_het_logboek_loopt_niet_terug(logboek):
    with pytest.raises(LogboekFout, match="niet vóór de vorige"):
        logboek.voeg_toe("notitie", {"tekst": "gisteren"}, tijd=MIDDAG - timedelta(days=1))
    assert len(logboek.regels()) == 1  # er is niets bijgekomen


def test_buiten_de_kluis_blijft_alleen_wat_voor_de_grens_bekend_was():
    koersen = [dagkoers(30, 100, 100, maand=12, jaar=2022), dagkoers(2, 100, 100, maand=1, jaar=2023)]
    cijfers = [
        Waarneming("rente", "2022-12", 2.0, datetime(2022, 12, 15, tzinfo=UTC)),
        Waarneming("rente", "2022-12", 2.5, datetime(2023, 1, 15, tzinfo=UTC)),  # een herziening van na de grens
    ]
    assert buiten_de_kluis(koersen, cijfers, "dagdata") == (koersen[:1], cijfers[:1])
    assert buiten_de_kluis(koersen, cijfers, "crypto") == (koersen, cijfers)
    # De grens mag ook als moment worden opgegeven. Wat precies op de grens bekend wordt, ligt in de kluis.
    assert buiten_de_kluis(koersen, cijfers, datetime(2023, 1, 1, tzinfo=UTC)) == (koersen[:1], cijfers[:1])
    assert buiten_de_kluis(koersen, cijfers, koersen[1].tijd) == (koersen[:1], cijfers[:1])


def test_controleren_vanaf_de_opdrachtregel(logboek, capsys):
    assert _hoofd(["controleer", str(logboek.pad)]) == 0
    assert "Het logboek klopt: 1 regels, 1 hypothesen, 0 pogingen." in capsys.readouterr().out
    _herschrijf(logboek, lambda regels: [regels[0].replace("een proef", "een succes")])
    assert _hoofd(["controleer", str(logboek.pad)]) == 1
    assert _hoofd([]) == 2


def test_het_logboek_van_deze_repository_klopt():
    """Wie een voorregistratie aanpast zonder nieuwe regel in het logboek, laat deze test falen."""
    boek = Logboek(REPOSITORY / "logboek" / "logboek.jsonl")
    assert boek.controleer() == []
    vastgelegd = {regel["inhoud"]["hypothese"] for regel in boek.regels() if regel["soort"] == "hypothese"}
    assert {"H1", "C1"} <= vastgelegd
    for regel in boek.regels():
        json.dumps(regel)  # elke regel is gewone JSON
