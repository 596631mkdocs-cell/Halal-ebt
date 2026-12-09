import json
import zipfile
from datetime import date, datetime

import pytest

from halal_ebt.kern import UTC
from halal_ebt.kern import Waarneming
from halal_ebt.laders import in_euro, wisdomtree_nav, bekend_op, ecb_reeks, is_target_werkdag, kraken_api, kraken_archief, kraken_kaarsen, voeg_samen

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


def test_kaarsen_rechtstreeks_uit_een_antwoord_van_de_api():
    def antwoord(begins, last, fout=()):
        rijen = [[b, "1", "2", "0.5", "1.5", "1.4", "10", 5] for b in begins]
        return {"error": list(fout), "result": {"XXBTZEUR": rijen, "last": last}}

    koersen = kraken_kaarsen(antwoord([D1, D1 + DAG, D1 + 2 * DAG], D1 + DAG), "bitcoin")
    assert [(k.instrument, k.opent.day, k.tijd.day, k.slot) for k in koersen] == [("bitcoin", 1, 2, 1.5), ("bitcoin", 2, 3, 1.5)]
    # Wat ``last`` nog niet vast noemt, valt weg, ook als het niet de laatste rij is.
    assert len(kraken_kaarsen(antwoord([D1, D1 + DAG, D1 + 2 * DAG], D1), "bitcoin")) == 1
    with pytest.raises(ValueError, match="de API van Kraken: Kraken gaf een fout"):
        kraken_kaarsen(antwoord([D1], D1, fout=["EGeneral:Invalid arguments"]), "bitcoin")
    with pytest.raises(ValueError, match="live: kaars begint niet op 00:00 UTC"):
        kraken_kaarsen(antwoord([D1 + 3600, D1 + DAG], D1 + DAG), "bitcoin", "live")
    with pytest.raises(ValueError):
        kraken_kaarsen(antwoord([D1 + DAG, D1, D1 + 2 * DAG], D1 + DAG), "bitcoin")  # de tijden lopen niet op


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


def _xlsx(pad, rijen):
    """Een minimale xlsx zoals WisdomTree die maakt: tekst via sharedStrings, getallen als waarde."""
    teksten, xml_rijen = [], []
    for nr, rij in enumerate(rijen, 1):
        cellen = []
        for waarde in rij:
            if isinstance(waarde, str):
                teksten.append(waarde)
                cellen.append(f'<c t="s"><v>{len(teksten) - 1}</v></c>')
            else:
                cellen.append(f"<c><v>{waarde}</v></c>")
        xml_rijen.append(f'<row r="{nr}">{"".join(cellen)}</row>')
    m = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    with zipfile.ZipFile(pad, "w") as z:
        z.writestr("xl/sharedStrings.xml", f'<sst xmlns="{m}">' + "".join(f"<si><t>{t}</t></si>" for t in teksten) + "</sst>")
        z.writestr("xl/worksheets/sheet1.xml", f'<worksheet xmlns="{m}"><sheetData>{"".join(xml_rijen)}</sheetData></worksheet>')
    return pad


def test_wisdomtree_export(tmp_path):
    pad = _xlsx(tmp_path / "goud.xlsx", [["Disclaimer"], ["WisdomTree Physical Gold"], ["Date", "NAV"],
                                         ["2024-01-02", 190.5], ["2024-01-03", 191.25]])
    naam, reeks = wisdomtree_nav(pad)
    assert naam == "WisdomTree Physical Gold"
    assert reeks == [(date(2024, 1, 2), 190.5), (date(2024, 1, 3), 191.25)]


def test_wisdomtree_weigert_datums_die_niet_oplopen(tmp_path):
    pad = _xlsx(tmp_path / "x.xlsx", [["Date", "NAV"], ["2024-01-03", 1.0], ["2024-01-02", 1.0]])
    with pytest.raises(ValueError):
        wisdomtree_nav(pad)


def test_in_euro_gebruikt_alleen_een_bekende_wisselkoers():
    eurusd = [
        Waarneming("eurusd", "2024-01-02", 1.10, datetime(2024, 1, 2, 16, tzinfo=UTC)),
        Waarneming("eurusd", "2024-01-04", 1.25, datetime(2024, 1, 4, 16, tzinfo=UTC)),
    ]
    nav = [(date(2024, 1, 1), 100.0), (date(2024, 1, 2), 110.0), (date(2024, 1, 3), 110.0), (date(2024, 1, 4), 125.0)]
    koersen = in_euro("goud", nav, eurusd)
    assert [k.tijd.day for k in koersen] == [2, 3, 4]  # op 1 januari is er nog geen koers bekend
    assert [round(k.slot, 6) for k in koersen] == [100.0, 100.0, 100.0]
    assert koersen[0].tijd == datetime(2024, 1, 2, 22, tzinfo=UTC)


def test_groep_weigert_verkeerd_product(tmp_path):
    from halal_ebt.laders import wisdomtree_groep

    (tmp_path / "ecb").mkdir()
    (tmp_path / "ecb" / "eurusd.csv").write_text("TIME_PERIOD,OBS_VALUE\n2024-01-02,1.1\n")
    (tmp_path / "wisdomtree" / "groep").mkdir(parents=True)
    _xlsx(tmp_path / "wisdomtree" / "groep" / "koper.xlsx", [["WisdomTree Nickel"], ["Date", "NAV"], ["2024-01-02", 1.0]])
    with pytest.raises(ValueError):
        wisdomtree_groep(tmp_path, ["koper"])
    _xlsx(tmp_path / "wisdomtree" / "groep" / "koper.xlsx", [["WisdomTree Copper"], ["Date", "NAV"], ["2024-01-02", 1.1]])
    [koers] = wisdomtree_groep(tmp_path, ["koper"])
    assert (koers.instrument, round(koers.slot, 9)) == ("koper", 1.0)
