"""N3: nulmeting voor U9 (kanaal van 240 uur). 400 kanaalregels met willekeurige vensters: uit onder het laagste slot
van de L_uit uur ervoor, in boven het hoogste slot van de L_in uur ervoor, L_uit en L_in elk los getrokken uit 24..720
uur (zaad 0..399). Dezelfde zeef, periode, kosten en lat als U9. Telt hoeveel er slagen en waar U9 staat.

    python onderzoek/nulmeting_uur.py CSV UITMAP
"""
import json
import os
import sys
from datetime import date

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import zeef_uur as z  # noqa: E402


def kanaal(slot, l_uit, l_in):
    n = len(slot)
    lo, hi = z.rol_min(slot, l_uit), z.rol_max(slot, l_in)
    pos = np.ones(n)
    p = 1.0
    for i in range(max(l_uit, l_in) + 1, n):
        if p == 1 and slot[i] < lo[i - 1]:
            p = 0.0
        elif p == 0 and slot[i] > hi[i - 1]:
            p = 1.0
        pos[i] = p
    return pos


def main(csv_, uit):
    os.makedirs(uit, exist_ok=True)
    o, s, u, wd, st = z.lees_csv(csv_, date(2012, 1, 1), date(2022, 12, 31), voor_dagen=60)
    origineel = z.wens
    rijen = []
    for zaad in range(400):
        rng = np.random.default_rng(zaad)
        l_uit, l_in = int(rng.integers(24, 721)), int(rng.integers(24, 721))
        z.wens = lambda regel, slot, uur, a=l_uit, b=l_in: kanaal(slot, a, b)
        x = z.zeef("N3", o, s, u, wd, st, "goud", rng=np.random.default_rng(zaad), snel=True)
        x.update({"zaad": zaad, "l_uit": l_uit, "l_in": l_in})
        rijen.append(x)
    z.wens = origineel
    with open(os.path.join(uit, "n3-uitvoer.jsonl"), "w") as f:
        for x in rijen:
            f.write(json.dumps(x) + "\n")
    lat = [x for x in rijen if x.get("lat")]
    geslaagd = [x for x in rijen if x.get("geslaagd")]
    ren = sorted(x["rendement"] for x in rijen)
    samen = {"regels": 400, "lat": len(lat), "geslaagd": len(geslaagd),
             "rendement_mediaan": ren[200], "rendement_beste": ren[-1],
             "val_mediaan": sorted(x["val"] for x in rijen)[200]}
    print(json.dumps(samen))
    with open(os.path.join(uit, "n3-samenvatting.json"), "w") as f:
        json.dump(samen, f)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
