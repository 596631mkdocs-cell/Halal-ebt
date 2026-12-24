"""N5: nulmeting voor U17 (twee fasen). 400 regels van dezelfde soort met willekeurige instellingen: fasevenster W uur
(W uit 120..960), drempel D (uit 0,5..1,5), kanaal L uur (L uit 24..720, in en uit gelijk); zaden 0..399. Stijgend
(kracht > D) = in; anders het kanaal. Zelfde zeef, periode, kosten en lat als U17.

    python onderzoek/nulmeting_uur_fase.py CSV UITMAP
"""
import json
import os
import sys
from datetime import date

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import zeef_uur as z  # noqa: E402


def twee_fasen(slot, w, d, l):
    n = len(slot)
    lr = np.diff(np.log(slot), prepend=np.log(slot[0]))
    sd = np.sqrt(np.convolve(lr ** 2, np.ones(w), "full")[:n] / w)
    lo, hi = z.rol_min(slot, l), z.rol_max(slot, l)
    pos = np.ones(n)
    p = 1.0
    for i in range(max(w, l) + 1, n):
        kracht = np.log(slot[i] / slot[i - w]) / (sd[i] * np.sqrt(w) + 1e-12)
        if kracht > d:
            p = 1.0
        elif p == 1 and slot[i] < lo[i - 1]:
            p = 0.0
        elif p == 0 and slot[i] > hi[i - 1]:
            p = 1.0
        pos[i] = p
    return pos


def main(csv_, uitmap):
    os.makedirs(uitmap, exist_ok=True)
    o, s, u, wd, st = z.lees_csv(csv_, date(2012, 1, 1), date(2022, 12, 31))
    origineel = z.wens
    rijen = []
    for zaad in range(400):
        rng = np.random.default_rng(zaad)
        w, d, l = int(rng.integers(120, 961)), float(rng.uniform(0.5, 1.5)), int(rng.integers(24, 721))
        z.wens = lambda regel, slot, uur, a=w, b=d, c=l: twee_fasen(slot, a, b, c)
        x = z.zeef("N5", o, s, u, wd, st, "goud", rng=np.random.default_rng(zaad), snel=True)
        x.update({"zaad": zaad, "venster": w, "drempel": d, "kanaal": l})
        rijen.append(x)
    z.wens = origineel
    with open(os.path.join(uitmap, "n5-uitvoer.jsonl"), "w") as f:
        for x in rijen:
            f.write(json.dumps(x) + "\n")
    ren = sorted(x["rendement"] for x in rijen)
    samen = {"regels": 400, "lat": int(sum(bool(x.get("lat")) for x in rijen)),
             "geslaagd": int(sum(bool(x.get("geslaagd")) for x in rijen)), "rendement_mediaan": float(ren[200]),
             "rendement_beste": float(ren[-1]), "val_mediaan": float(sorted(x["val"] for x in rijen)[200]),
             "beter_rendement_dan_U17": int(sum(x["rendement"] >= 0.331 for x in rijen))}
    print(json.dumps(samen))
    with open(os.path.join(uitmap, "n5-samenvatting.json"), "w") as f:
        json.dump(samen, f)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
