"""Q1 tot en met Q8: zelfde regels als in zeef_metalen, geen vooruitkijken, en niets van na 2010."""
import sys
from datetime import date
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
sys.path.insert(0, str(Path(__file__).parents[1] / "onderzoek"))
import zeef_historie as zh  # noqa: E402
import zeef_metalen as zm  # noqa: E402


def markt(zaad, dagen=1200):
    r = np.random.default_rng(zaad).standard_normal((dagen, 4)) * [0.010, 0.018, 0.014, 0.020]
    return 100 * np.exp(np.cumsum(r, axis=0)), np.arange(dagen) // 21


@pytest.mark.parametrize("naam", ["Q1", "Q2", "Q3", "Q4", "Q5"])
def test_zelfde_gewichten_als_zeef_metalen(naam):
    prijs, maand = markt(1)
    u = zh.beslisdagen(maand)
    for k, w in zip(u, zh.regelgewichten(prijs, u, naam)):
        oud = zm.gewichten_regel(zh.REGELS[naam][0], {n: prijs[:k, i] for i, n in enumerate(zm.NAMEN)})
        assert w == pytest.approx([oud[n] for n in zm.NAMEN])


def test_zelfde_waardeverloop_als_zeef_metalen():
    prijs, maand = markt(2)
    u = zh.beslisdagen(maand)
    w = zh.regelgewichten(prijs, u, "Q5")
    p, rel = prijs[u[0] :], u - u[0]
    oud = zm.waarde_pad(p, list(rel), w)
    assert zh.paden(p, rel, w[None])[0] == pytest.approx(oud / oud[0], rel=2e-4)  # koopvolgorde raakt alleen de kosten


@pytest.mark.parametrize("naam", list(zh.REGELS))
def test_kijkt_niet_vooruit(naam):
    prijs, maand = markt(3)
    u = zh.beslisdagen(maand)
    anders = prijs.copy()
    anders[u[20] :] *= np.linspace(1.5, 4, len(prijs) - u[20])[:, None]
    assert (zh.regelgewichten(prijs, u, naam)[:21] == zh.regelgewichten(anders, u, naam)[:21]).all()


def test_trap_en_zonder_palladium():
    stijgt, daalt = np.linspace(1, 2, 253), np.linspace(2, 1, 253)
    for daal, trap, breedte in ((0, 1, 1), (1, 1, 1), (2, 0.75, 0.75), (3, 0.5, 0.75), (4, 0.5, 0.75)):
        h = np.array([daalt] * daal + [stijgt] * (4 - daal))
        assert (zh.belegd(h, "trap"), zh.belegd(h, "breedte")) == (trap, breedte)
    prijs, maand = markt(4)
    assert zh.regelgewichten(prijs, zh.beslisdagen(maand), "Q6").shape[1] == 3


def test_lezen_stopt_bij_2010_en_kiest_de_middagfixing(tmp_path):
    f = tmp_path / "x.csv"
    f.write_text("Date,Gold AM Fix,Gold PM Fix,Silver Fix,Platinum AM Fix,Platinum PM Fix,Palladium AM Fix,Palladium PM Fix\n"
                 "2010-12-30,1,2,3,4,5,6,7\n2010-12-31,1,,3,4,5,6,7\n2011-01-04,9,9,9,9,9,9,9\n")
    x = zh.lees(str(f))
    assert x["goud"] == {date(2010, 12, 30): 2.0} and x["palladium"][date(2010, 12, 31)] == 7.0
    assert max(max(v) for v in x.values()) == date(2010, 12, 31)
