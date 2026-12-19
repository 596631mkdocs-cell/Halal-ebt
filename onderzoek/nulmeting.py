"""Nulmeting: hoeveel WILLEKEURIGE regels van dezelfde soort als onze doorkomers halen de lat op 2012-2022?

Elke regel kiest elke maand twee willekeurige metalen (deterministisch uit zaad en maand), kantelt ze zwaarder (0,35/0,15,
0,4/0,1 of 0,5/0) en past soms de breedterem toe (maal 0,75 als minder dan 3 van de 4 metalen boven hun 63-daags gemiddelde
staan). Zelfde zeef, zelfde lat (rendement >= mandje, val <= 3/4, eis 5 hooguit 9 van 199), alleen 2012-2022: de kluis blijft dicht.
Dit zegt hoe vaak een regel zonder enige kennis slaagt, en dus hoeveel van onze doorkomers toeval kunnen zijn.

    python onderzoek/nulmeting.py DATA AANTAL [ZAAD0]
"""
import json
import sys
from datetime import date

import numpy as np

sys.path.insert(0, __file__.rsplit("/", 1)[0])
import zeef_metalen as zm  # noqa: E402

SOORTEN = [(0.35, 0.15, False), (0.5, 0.0, False), (0.4, 0.1, True), (0.5, 0.0, True)]


def maak_regel(k: int):
    hoog, laag, rem = SOORTEN[k % 4]

    def gewichten(hist):
        n = len(hist[zm.NAMEN[0]])
        rng = np.random.default_rng(k * 1_000_003 + n)
        gekozen = rng.permutation(4)[:2]
        w = np.full(4, laag)
        w[gekozen] = hoog
        if rem:
            boven = sum(hist[nm][-1] > np.mean(hist[nm][-63:]) for nm in zm.NAMEN)
            if boven < 3:
                w = w * 0.75
        return {nm: float(w[i]) for i, nm in enumerate(zm.NAMEN)}

    return gewichten


def main(a: list[str]) -> int:
    data, aantal = a[0], int(a[1])
    zaad0 = int(a[2]) if len(a) > 2 else 0
    dagen, prijs = zm.echte_data(data)
    orig = zm.gewichten_regel
    regels = {}
    uit = []
    for k in range(zaad0, zaad0 + aantal):
        naam = f"N{k}"
        regels[naam] = maak_regel(k)
        zm.gewichten_regel = lambda basis, hist, _r=regels: _r[basis](hist) if basis in _r else orig(basis, hist)
        r = zm.zeef(naam, dagen, prijs, date(2012, 1, 1), date(2022, 12, 31), snel=True)
        uit.append(r)
        print(json.dumps({"k": k, "soort": SOORTEN[k % 4], "rendement": r["rendement"], "val": r["val"], "rustig": r.get("rustig"),
                          "eis5_even_goed": r.get("eis5_even_goed"), "geslaagd": r.get("geslaagd")}), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
