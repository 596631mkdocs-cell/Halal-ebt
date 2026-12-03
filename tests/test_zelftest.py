"""De test van de test, in het klein. De volledige versie draait met ``python -m halal_ebt.zelftest``."""

from halal_ebt import zelftest
from halal_ebt.proeflekken import Proeflek, eerlijk


def _toon(deel):
    return deel.titel + "\n" + "\n".join(deel.regels)


def test_de_klok_zit_dicht_voor_de_regels_van_spoor_b():
    deel = zelftest.toets_klok(grenzen=2)
    assert deel.geslaagd, _toon(deel)


def test_alle_ingebouwde_lekken_worden_gevonden():
    deel = zelftest.toets_lekken(40)
    assert deel.geslaagd, _toon(deel)
    assert len(deel.regels) == len(zelftest.LEKKEN) + 2  # elk lek, de eerlijke versie en de slotsom


def test_een_lek_dat_niet_wordt_gevonden_laat_de_zelftest_zakken(monkeypatch):
    """De zelftest mag niet vanzelf slagen: een 'lek' dat er geen is, wordt niet gevonden en telt als fout."""
    monkeypatch.setattr(zelftest, "LEKKEN", (Proeflek("geen echt lek", eerlijk),))
    deel = zelftest.toets_lekken(40)
    assert not deel.geslaagd
    assert "FOUT" in deel.regels[0]


def test_de_struikeldraad_houdt_ontsnappingen_tegen():
    deel = zelftest.toets_struikeldraad()
    assert deel.geslaagd and len(deel.regels) == 2, _toon(deel)


def test_willekeurige_signalen_vinden_niets():
    deel = zelftest.toets_willekeur(paden=6, per_pad=5)
    assert deel.geslaagd, _toon(deel)


def test_een_ingebouwd_patroon_wordt_teruggevonden():
    deel = zelftest.toets_patroon(controles=3)
    assert deel.geslaagd and len(deel.regels) == 4, _toon(deel)


def test_draai_meldt_het_als_een_onderdeel_zakt(monkeypatch, capsys):
    goed, fout = zelftest.Deel("goed onderdeel"), zelftest.Deel("fout onderdeel")
    fout.meld("proef", False, "dit ging mis")
    for naam in ("toets_klok", "toets_lekken", "toets_struikeldraad", "toets_willekeur"):
        monkeypatch.setattr(zelftest, naam, lambda: goed)
    monkeypatch.setattr(zelftest, "toets_patroon", lambda: fout)
    assert zelftest.draai() is False
    assert "NIET in orde" in capsys.readouterr().out

    monkeypatch.setattr(zelftest, "toets_patroon", lambda: goed)
    assert zelftest.draai() is True
    assert "alles in orde" in capsys.readouterr().out
