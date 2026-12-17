"""Rekensom vooraf voor de dagelijkse regels D1 tot en met D5: hoe vaak slagen ze op kunstmatige markten?

Zonder echt patroon (``ruis stijgend``, ``ruis vlak``) en met een trendeffect van Sharpe 0,3. Gebruikt dezelfde zeef
als de echte data (``zeef_metalen.zeef``), met een korte weg: eis 5 wordt alleen berekend als de lat 'rust' gehaald is.
Gebruik: python onderzoek/ijking_dagelijks.py [markten per geval]   (numpy nodig; draait op 4 kernen)
"""
from __future__ import annotations

import os
import sys
import zlib
from concurrent.futures import ProcessPoolExecutor
from datetime import date

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ijking_groepstoets as g  # noqa: E402
import zeef_metalen as zm  # noqa: E402

GEVALLEN = {
    "ruis stijgend": {"drift": 0.08, "samenhang": 0.5},
    "ruis vlak": {"drift": 0.0, "samenhang": 0.5},
    "trend Sharpe 0,3, stijgend": {"drift": 0.05, "samenhang": 0.5, "staarten": 5, "onrust": (0.08, 0.0, 0.90), "trend": 0.06},
}


def een(argumenten):
    naam, regel, zaad = argumenten
    rng = np.random.default_rng(zaad)
    r = np.expm1(g.paden(rng, GEVALLEN[naam]))[:, :4]
    prijs = 100 * np.cumprod(1 + r, axis=0)
    n = prijs.shape[0]
    dagen = [date.fromordinal(date(2010, 12, 1).toordinal() + i + 2 * (i // 5)) for i in range(n)]
    uit = zm.zeef(regel, dagen, prijs, dagen[g.N_PRE], dagen[-1], rng=np.random.default_rng(zaad + 1), snel=True)
    if "geen oordeel" in uit["oordeel"]:
        return None
    return bool(uit.get("geslaagd")), bool(uit.get("rustig"))


def main(arg):
    n = int(arg[0]) if arg else 30
    with ProcessPoolExecutor(4) as pool:
        for naam in GEVALLEN:
            for regel in (arg[1:] or [r for r in zm.DAGELIJKS if r in ("D1", "D2", "D3", "D4", "D5")]):
                taken = [(naam, regel, zlib.crc32(f"{naam}{regel}{i}".encode())) for i in range(n)]
                uit = [u for u in pool.map(een, taken) if u is not None]
                if not uit:
                    print(f"{naam:<30}{regel:<5} geen oordeel overal", flush=True)
                    continue
                a = np.array(uit, float).mean(0) * 100
                print(f"{naam:<30}{regel:<5} beoordeeld {len(uit)}/{n}  slaagt (lat en eis 5) {a[0]:5.1f}%  lat gehaald {a[1]:5.1f}%", flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
