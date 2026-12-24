"""N4: nulmeting voor U14 (paniek-RSI). 400 regels van dezelfde soort met willekeurige instellingen: RSI over L uur
(L uit 6..48), uit als de RSI onder A zakt (A uit 10..35), weer in boven B (B uit 40..70); zaden 0..399. Zelfde zeef,
periode, kosten en lat als U14.

    python onderzoek/nulmeting_uur_rsi.py CSV UITMAP
"""
import json
import os
import sys
from datetime import date

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import zeef_uur as z  # noqa: E402


def paniek(slot, lengte, uit, terug):
    r = np.diff(slot, prepend=slot[0])
    winst, verlies = z.ema(np.maximum(r, 0), 2 * lengte - 1), z.ema(np.maximum(-r, 0), 2 * lengte - 1)
    rsi = 100 - 100 / (1 + winst / np.maximum(verlies, 1e-12))
    pos = np.ones(len(slot))
    p = 1.0
    for i in range(len(slot)):
        if p == 1 and rsi[i] < uit:
            p = 0.0
        elif p == 0 and rsi[i] > terug:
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
        lengte, uit, terug = int(rng.integers(6, 49)), int(rng.integers(10, 36)), int(rng.integers(40, 71))
        z.wens = lambda regel, slot, uur, a=lengte, b=uit, c=terug: paniek(slot, a, b, c)
        x = z.zeef("N4", o, s, u, wd, st, "goud", rng=np.random.default_rng(zaad), snel=True)
        x.update({"zaad": zaad, "lengte": lengte, "uit": uit, "terug": terug})
        rijen.append(x)
    z.wens = origineel
    with open(os.path.join(uitmap, "n4-uitvoer.jsonl"), "w") as f:
        for x in rijen:
            f.write(json.dumps(x) + "\n")
    ren = sorted(x["rendement"] for x in rijen)
    samen = {"regels": 400, "lat": sum(bool(x.get("lat")) for x in rijen),
             "geslaagd": sum(bool(x.get("geslaagd")) for x in rijen), "rendement_mediaan": ren[200],
             "rendement_beste": ren[-1], "val_mediaan": sorted(x["val"] for x in rijen)[200],
             "beter_rendement_dan_U14": int(sum(x["rendement"] >= 0.4729 for x in rijen))}
    print(json.dumps(samen))
    with open(os.path.join(uitmap, "n4-samenvatting.json"), "w") as f:
        json.dump(samen, f)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
