import json
from datetime import date, datetime
from pathlib import Path

import pytest

from halal_ebt import papier
from halal_ebt.kern import UTC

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
