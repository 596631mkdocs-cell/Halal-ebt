"""V1: geen vooruitkijken, juiste waarde, en de kluis blijft dicht."""
import importlib.util
from datetime import date
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
_s = importlib.util.spec_from_file_location("zo", Path(__file__).parents[1] / "onderzoek" / "zeef_optiepremie.py")
zo = importlib.util.module_from_spec(_s)
_s.loader.exec_module(zo)


def test_besluit_kijkt_niet_vooruit():
    maand, p, iv = zo.kunstmatige_markt(np.random.default_rng(3), 0.03)
    u, pos, _ = zo.besluiten(maand, p, iv)
    k = 60
    p2, iv2 = p.copy(), iv.copy()
    p2[u[k]:] *= np.linspace(1.5, 3, len(p) - u[k])
    iv2[u[k]:] = 99
    u2, pos2, _ = zo.besluiten(maand, p2, iv2)
    assert (u2 == u).all() and (pos2[: k + 1] == pos[: k + 1]).all()


def test_waarde_met_de_hand():
    prijs = np.array([100.0, 110, 120, 60, 90])
    w = zo.paden(prijs, np.array([0, 2, 4]), np.array([1.0, 0.0, 1.0]), 0.01)[0]
    assert w == pytest.approx([0.99, 1.089, 1.188 * 0.99, 1.188 * 0.99, 1.188 * 0.99 * 0.99])


def test_kluis_blijft_dicht():
    with pytest.raises(SystemExit):
        zo.echt("bestaat-niet", "goud", date(2012, 1, 1), date(2023, 1, 31))
