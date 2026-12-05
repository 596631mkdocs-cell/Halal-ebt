import json
from datetime import date, datetime

import pytest

from halal_ebt.kern import UTC
from halal_ebt.laders import bekend_op, ecb_reeks, is_target_werkdag, kraken_api, kraken_archief, voeg_samen

D1 = 1735689600  # 2025-01-01 00:00 UTC
DAG = 86400


def _archief(tmp_path, rijen):
    pad = tmp_path / "XBTEUR_1440.csv"
    pad.write_text("".join(",".join(str(x) for x in r) + "\n" for r in rijen))
    return pad


def test_archief_kaars_is_bekend_aan_het_eind_van_de_dag(tmp_path):
    pad = _archief(tmp_path, [(D1, 10, 12, 9, 11, 1.5, 3), (D1 + DAG, 11, 13, 10, 12, 2.0, 4)])
    koersen = kraken_archief(pad, "bitcoin")
    assert [k.slot for k in koersen] == [11.0, 12.0]
    assert koersen[0].opent == datetime(2025, 1, 1, tzinfo=UTC)
    assert koersen[0].tijd == datetime(2025, 1, 2, tzinfo=UTC)
    assert (koersen[0].open, koersen[0].hoog, koersen[0].laag) == (10.0, 12.0, 9.0)


def test_archief_weigert_kaars_die_niet_om_middernacht_begint(tmp_path):
    with pytest.raises(ValueError):
        kraken_archief(_archief(tmp_path, [(D1 + 3600, 1, 1, 1, 1, 1, 1)]), "bitcoin")


def test_archief_weigert_tijden_die_niet_oplopen(tmp_path):
    with pytest.raises(ValueError):
        kraken_archief(_archief(tmp_path, [(D1 + DAG, 1, 1, 1, 1, 1, 1), (D1, 1, 1, 1, 1, 1, 1)]), "bitcoin")


def _api(tmp_path, begins, last):
    rijen = [[b, "1", "2", "0.5", "1.5", "1.4", "10", 5] for b in begins]
    pad = tmp_path / "api.json"
    pad.write_text(json.dumps({"error": [], "result": {"XXBTZEUR": rijen, "last": last}}))
    return pad


def test_api_laat_de_lopende_kaars_weg(tmp_path):
    begins = [D1, D1 + DAG, D1 + 2 * DAG]
    koersen = kraken_api(_api(tmp_path, begins, last=D1 + DAG), "bitcoin")
    assert [k.opent.day for k in koersen] == [1, 2]


def test_api_laat_de_laatste_rij_altijd_weg(tmp_path):
    begins = [D1, D1 + DAG]
    koersen = kraken_api(_api(tmp_path, begins, last=D1 + DAG), "bitcoin")
    assert [k.opent.day for k in koersen] == [1]


def test_samenvoegen_neemt_alleen_dagen_na_het_archief(tmp_path):
    archief = kraken_archief(_archief(tmp_path, [(D1, 1, 1, 1, 1, 1, 1), (D1 + DAG, 2, 2, 2, 2, 1, 1)]), "bitcoin")
    recent = kraken_api(_api(tmp_path, [D1 + DAG, D1 + 2 * DAG, D1 + 3 * DAG], last=D1 + 2 * DAG), "bitcoin")
    samen = voeg_samen(archief, recent)
    assert [k.opent.day for k in samen] == [1, 2, 3]
    assert samen[1].slot == 2.0  # het archief wint bij overlap


def test_target_werkdagen():
    assert not is_target_werkdag(date(2024, 3, 29))  # Goede Vrijdag
    assert not is_target_werkdag(date(2024, 4, 1))  # Paasmaandag
    assert not is_target_werkdag(date(2024, 12, 26))
    assert not is_target_werkdag(date(2024, 12, 28))  # zaterdag
    assert is_target_werkdag(date(2024, 12, 27))


def test_bekend_op():
    assert bekend_op(date(2024, 3, 28), "volgende_werkdag") == datetime(2024, 4, 2, 9, tzinfo=UTC)
    assert bekend_op(date(2024, 3, 28), "wisselkoers") == datetime(2024, 3, 28, 16, tzinfo=UTC)
    assert bekend_op(date(2024, 3, 28), "aangekondigd") == datetime(2024, 3, 28, tzinfo=UTC)


def test_ecb_csv(tmp_path):
    pad = tmp_path / "estr.csv"
    pad.write_text("KEY,FREQ,TIME_PERIOD,OBS_VALUE\nEST.B,B,2024-12-24,3.16\nEST.B,B,2024-12-27,\n")
    [w] = ecb_reeks(pad, "estr")
    assert (w.reeks, w.periode, w.waarde) == ("estr", "2024-12-24", 3.16)
    assert w.bekend_op == datetime(2024, 12, 27, 9, tzinfo=UTC)
