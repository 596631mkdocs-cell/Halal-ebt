import json
from datetime import date, datetime
from pathlib import Path

import pytest

from halal_ebt import papier
from halal_ebt.kern import UTC

ECHTE_OMREKENING = papier.in_euro


@pytest.fixture(autouse=True)
def _wisselkoers_een(monkeypatch):
    """De runproeven gebruiken een verzonnen NAV zonder ECB-bestand; de omrekening zelf heeft een eigen test."""
    monkeypatch.setattr(papier, "in_euro", lambda data, nav: nav)


PRIJZEN = {"goud": 100.0, "zilver": 20.0, "platina": 50.0, "palladium": 40.0}


def test_p2_gelijk_gewicht_en_kosten(tmp_path):
    kas = papier.nieuw_kasboek()
    kas = papier.herschik(kas, PRIJZEN, papier.gewichten_p2())
    assert kas["contant"] >= 0
    assert papier.waarde(kas, PRIJZEN) == pytest.approx(1000 * (1 - 0.002 / 1.002), rel=1e-6)
    assert all(v > 0 for v in kas["stukken"].values())


def test_herschikken_verkoopt_wat_te_zwaar_is():
    kas = papier.herschik(papier.nieuw_kasboek(), PRIJZEN, papier.gewichten_p2())
    nieuw = {**PRIJZEN, "goud": 200.0}
    kas2 = papier.herschik(kas, nieuw, papier.gewichten_p2())
    waarde = papier.waarde(kas2, nieuw)
    assert kas2["stukken"]["goud"] * 200.0 == pytest.approx(0.25 * waarde, rel=0.01)
    assert kas2["contant"] >= -1e-9


def test_p1_rustig_als_beweeglijkheid_toeneemt():
    rustig = [0.001 * (-1) ** i for i in range(300)]
    wild = rustig[:-63] + [0.05 * (-1) ** i for i in range(63)]
    r = {n: wild for n in papier.NAMEN}
    gew = papier.gewichten_p1(r)
    assert all(0 < g < 0.25 for g in gew.values())
    r = {n: rustig for n in papier.NAMEN}
    assert papier.gewichten_p1(r) == {n: 0.25 for n in papier.NAMEN} or all(g <= 0.25 for g in papier.gewichten_p1(r).values())


def test_p1_te_weinig_geschiedenis():
    with pytest.raises(ValueError):
        papier.gewichten_p1({n: [0.01] * 10 for n in papier.NAMEN})


def test_draai_idempotent_en_ketting(tmp_path, monkeypatch):
    nav = {n: [(date(2025, 1, 1) , 1.0)] for n in papier.NAMEN}
    monkeypatch.setattr(papier, "nav_reeksen", lambda data: {n: [(date(2020, 1, 1 + 0), 100.0 + ((-1) ** i) * 0.1 * (1 + i % 3)) for i in range(400)] for n in papier.NAMEN})
    nu = datetime(2026, 12, 14, 9, 10, tzinfo=UTC)
    eerste = papier.draai("x", tmp_path, nu, PRIJZEN)
    assert eerste["melding"] == "klaar"
    assert papier.draai("x", tmp_path, nu.replace(hour=15), PRIJZEN)["melding"] == "vandaag al vastgelegd"
    volgende = papier.draai("x", tmp_path, datetime(2026, 12, 15, 9, 10, tzinfo=UTC), {**PRIJZEN, "goud": 101.0})
    assert volgende["nieuw_besluit"] == {r: False for r in papier.REGELS}
    nieuwe_maand = papier.draai("x", tmp_path, datetime(2027, 1, 4, 9, 10, tzinfo=UTC), PRIJZEN)
    assert nieuwe_maand["nieuw_besluit"]["P2"] is True
    for r in papier.REGELS:
        assert papier.controleer_ketting(tmp_path / f"kasboek-{r}.jsonl") == []
    uit = papier.meet(tmp_path)
    assert set(uit) == set(papier.REGELS)


def test_voor_de_eerste_dag_en_zonder_koers(tmp_path):
    assert papier.draai("x", tmp_path, datetime(2026, 12, 11, 9, tzinfo=UTC), PRIJZEN)["melding"] == "nog niet begonnen"
    assert papier.draai("x", tmp_path, datetime(2026, 12, 14, 9, tzinfo=UTC), None)["open"] is True


def test_p3_kiest_de_twee_sterkste():
    r = {n: [0.0] * 300 for n in papier.NAMEN}
    r["goud"] = [0.001] * 300
    r["platina"] = [0.002] * 300
    r["zilver"] = [-0.001] * 300
    gew = papier.gewichten_p3(r)
    assert gew == {"goud": 0.5, "zilver": 0.0, "platina": 0.5, "palladium": 0.0}


def test_p3_negeert_de_laatste_maand():
    r = {n: [0.001] * 300 for n in papier.NAMEN}
    r["zilver"] = [0.0] * 279 + [0.5] * 21  # alleen de laatste 21 dagen: telt niet mee
    assert papier.gewichten_p3(r)["zilver"] == 0.0


def test_p4_gewichten_tellen_op_tot_een_en_wild_weegt_minder():
    r = {n: [0.001 * (-1) ** i for i in range(100)] for n in papier.NAMEN}
    r["zilver"] = [0.02 * (-1) ** i for i in range(100)]
    gew = papier.gewichten_p4(r)
    assert sum(gew.values()) == pytest.approx(1.0)
    assert gew["zilver"] < gew["goud"]


def test_weekend_en_ongewijzigde_koers_tellen_niet(tmp_path, monkeypatch):
    monkeypatch.setattr(papier, "nav_reeksen", lambda data: {n: [(date(2020, 1, 1), 100.0 + (i % 3)) for i in range(400)] for n in papier.NAMEN})
    assert papier.draai("x", tmp_path, datetime(2026, 12, 19, 9, tzinfo=UTC), PRIJZEN)["melding"] == "geen handelsdag"
    assert papier.draai("x", tmp_path, datetime(2026, 12, 14, 9, tzinfo=UTC), PRIJZEN)["melding"] == "klaar"
    assert papier.draai("x", tmp_path, datetime(2026, 12, 15, 9, tzinfo=UTC), PRIJZEN)["melding"].startswith("geen nieuwe koers")


def test_p5_is_e182_gewichten():
    import random

    rnd = random.Random(7)
    r = {n: [rnd.gauss(0.0003, 0.01) for _ in range(300)] for n in papier.NAMEN}
    gew = papier.gewichten_p5(r)
    assert sorted(set(round(g / max(gew.values()), 6) for g in gew.values()))[0] > 0
    assert sum(gew.values()) <= 1.0 + 1e-9 and all(g >= 0 for g in gew.values())
    assert len(set(round(g, 9) for g in gew.values())) == 2
    with pytest.raises(ValueError):
        papier.gewichten_p5({n: [0.01] * 10 for n in papier.NAMEN})


def test_p6_is_e216_gewichten():
    import random

    rnd = random.Random(11)
    r = {n: [rnd.gauss(0.0003, 0.01) for _ in range(300)] for n in papier.NAMEN}
    gew = papier.gewichten_p6(r)
    assert sum(1 for g in gew.values() if g > 0) == 2
    assert sum(gew.values()) in (pytest.approx(1.0), pytest.approx(0.75))
    with pytest.raises(ValueError):
        papier.gewichten_p6({n: [0.01] * 10 for n in papier.NAMEN})


def test_p7_is_e62_gewichten():
    import random

    rnd = random.Random(13)
    r = {n: [rnd.gauss(0.0003, 0.01) for _ in range(300)] for n in papier.NAMEN}
    gew = papier.gewichten_p7(r)
    assert len(set(round(g, 9) for g in gew.values())) == 2
    assert sum(gew.values()) in (pytest.approx(1.0), pytest.approx(0.25))
    with pytest.raises(ValueError):
        papier.gewichten_p7({n: [0.01] * 10 for n in papier.NAMEN})


def test_p8_is_e256_gewichten():
    np = pytest.importorskip("numpy")
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).parents[1] / "onderzoek"))
    import zeef_metalen as zm

    for zaad in range(60):
        r = np.random.default_rng(zaad).standard_normal((4, 300)) * 0.012
        hist = {n: np.cumprod(np.r_[100.0, 1 + r[i]]) for i, n in enumerate(papier.NAMEN)}
        verwacht = zm.gewichten_regel("E256", hist)
        assert papier.gewichten_p8({n: list(r[i]) for i, n in enumerate(papier.NAMEN)}) == pytest.approx(verwacht)
    with pytest.raises(ValueError):
        papier.gewichten_p8({n: [0.01] * 10 for n in papier.NAMEN})


def test_p8_meet_met_de_ruimere_lat(tmp_path):
    for regel, waarden in {"mandje": (1000.0, 900.0, 1100.0), "P7": (1000.0, 920.0, 1200.0), "P8": (1000.0, 920.0, 1200.0)}.items():
        for dag, w in zip(("2027-01-04", "2027-01-05", "2027-01-06"), waarden):
            papier._voeg_toe(tmp_path / f"kasboek-{regel}.jsonl", {"dag": dag, "waarde": w})
    uit = papier.meet(tmp_path)
    assert uit["P8"]["rustig"] and not uit["P7"]["rustig"]  # val 8 tegen 10 procent: wel binnen 85, niet binnen 75 procent


@pytest.mark.parametrize("dag", ["2026-12-24", "2026-12-25", "2026-12-31", "2027-01-01", "2027-03-26", "2027-03-29"])
def test_feestdag_telt_niet_ook_niet_met_een_andere_koers(tmp_path, monkeypatch, dag):
    monkeypatch.setattr(papier, "nav_reeksen", lambda data: {n: [(date(2020, 1, 1), 100.0 + (i % 3)) for i in range(400)] for n in papier.NAMEN})
    papier.draai("x", tmp_path, datetime(2026, 12, 14, 9, tzinfo=UTC), PRIJZEN)
    d = date.fromisoformat(dag)
    uit = papier.draai("x", tmp_path, datetime(d.year, d.month, d.day, 9, tzinfo=UTC), {**PRIJZEN, "goud": 101.0})
    assert uit["melding"] == "geen handelsdag"
    assert len(papier._lees(tmp_path / "koersen.jsonl")) == 1


def test_januari_beslist_op_de_eerste_open_beursdag(tmp_path, monkeypatch):
    monkeypatch.setattr(papier, "nav_reeksen", lambda data: {n: [(date(2020, 1, 1), 100.0 + (i % 3)) for i in range(400)] for n in papier.NAMEN})
    papier.draai("x", tmp_path, datetime(2026, 12, 30, 9, tzinfo=UTC), PRIJZEN)
    papier.draai("x", tmp_path, datetime(2027, 1, 1, 9, tzinfo=UTC), {**PRIJZEN, "goud": 101.0})
    uit = papier.draai("x", tmp_path, datetime(2027, 1, 4, 9, tzinfo=UTC), {**PRIJZEN, "goud": 102.0})
    assert all(uit["nieuw_besluit"][r] for r in papier.TE_BEOORDELEN)


def test_dossier_in_euro_met_de_overgang_naar_de_beurskoers(tmp_path):
    map_ = tmp_path / "data-live" / "ecb"
    map_.mkdir(parents=True)
    (map_ / "eurusd.csv").write_text("TIME_PERIOD,OBS_VALUE\n2026-12-01,1.0\n2026-12-02,1.25\n")
    nav = {n: [(date(2026, 12, 1), 100.0), (date(2026, 12, 2), 100.0)] for n in papier.NAMEN}
    r = papier.rendementen_in_euro(ECHTE_OMREKENING(tmp_path, nav), [{"prijzen": {n: 88.0 for n in papier.NAMEN}}])
    assert r["goud"] == pytest.approx([-0.2, 0.1])  # 100 naar 80 euro door de dollar, daarna 80 naar 88 op de beurs


def test_alleen_p5_tot_en_met_p8_lezen_het_dossier_in_euro(tmp_path, monkeypatch):
    dollar, euro = {n: [0.0] for n in papier.NAMEN}, {n: [1.0] for n in papier.NAMEN}
    monkeypatch.setattr(papier, "nav_reeksen", lambda data: {})
    monkeypatch.setattr(papier, "rendementen_uit", lambda nav, koersen: dollar)
    monkeypatch.setattr(papier, "rendementen_in_euro", lambda nav, koersen: euro)
    gezien = {}
    for i in (1, 3, 4, 5, 6, 7, 8):
        monkeypatch.setattr(papier, f"gewichten_p{i}", lambda r, i=i: gezien.__setitem__(f"P{i}", r) or papier.gewichten_p2())
    papier.draai("x", tmp_path, datetime(2027, 1, 4, 9, tzinfo=UTC), PRIJZEN)
    assert {k for k, v in gezien.items() if v is euro} == set(papier.LATER)
    assert {k for k, v in gezien.items() if v is dollar} == {"P1", "P3", "P4"}


def test_later_begonnen_regel_en_mandje_betalen_allebei_hun_aankoop(tmp_path):
    for regel, start, pad in (("mandje", 1050.0, (1.0, 0.9, 1.1)), ("P6", 1000.0 / 1.002, (1.0, 0.95, 1.1))):
        for dag, groei in zip(("2027-01-04", "2027-01-05", "2027-01-06"), pad):
            papier._voeg_toe(tmp_path / f"kasboek-{regel}.jsonl", {"dag": dag, "waarde": start * groei})
    uit = papier.meet(tmp_path)["P6"]
    assert uit["rendement"] == pytest.approx(1.1 / 1.002 - 1)
    assert uit["rustig"]  # zelfde eindpunt als het mandje en een kleinere val
