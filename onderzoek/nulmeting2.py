"""Nulmeting N2: hoe vaak haalt een WILLEKEURIGE kanteling met de absorptierem van E296 de lat op 2012-2022?

Elke regel kiest elke maand twee willekeurige metalen (deterministisch uit zaad en maand) die 0,35 krijgen, de twee
andere 0,15 (zoals E260), en vermenigvuldigt alles met het belegde deel van E296 (0,75 als de absorptieverhouding over
63 dagen boven die over 250 dagen ligt). Zelfde zeef en lat als de rondes; de kluis blijft dicht. Vergelijkingsmaat voor E325.

    python onderzoek/nulmeting2.py DATA AANTAL [ZAAD0]
"""
import json
import sys
from datetime import date

import numpy as np

sys.path.insert(0, __file__.rsplit("/", 1)[0])
import zeef_metalen as zm  # noqa: E402


def maak_regel(k: int):
    def gewichten(hist):
        n = len(hist[zm.NAMEN[0]])
        rng = np.random.default_rng(k * 1_000_003 + n)
        w = np.full(4, 0.15)
        w[rng.permutation(4)[:2]] = 0.35
        H = np.array([hist[nm][-253:] for nm in zm.NAMEN])
        w = w * zm.nieuw_w("E296", H, np.diff(H, axis=1) / H[:, :-1]).sum()
        return {nm: float(w[i]) for i, nm in enumerate(zm.NAMEN)}
    return gewichten


def main(a: list[str]) -> int:
    data, aantal = a[0], int(a[1])
    zaad0 = int(a[2]) if len(a) > 2 else 0
    dagen, prijs = zm.echte_data(data)
    orig = zm.gewichten_regel
    regels = {}
    for k in range(zaad0, zaad0 + aantal):
        naam = f"N2_{k}"
        regels[naam] = maak_regel(k)
        zm.gewichten_regel = lambda basis, hist, _r=regels: _r[basis](hist) if basis in _r else orig(basis, hist)
        r = zm.zeef(naam, dagen, prijs, date(2012, 1, 1), date(2022, 12, 31), snel=True)
        print(json.dumps({"k": k, "rendement": r["rendement"], "val": r["val"], "rustig": r.get("rustig"),
                          "eis5_even_goed": r.get("eis5_even_goed"), "geslaagd": r.get("geslaagd")}), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
