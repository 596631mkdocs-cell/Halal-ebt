"""IJking van de lat 'rust' (RUST_BEHOUD 0,75 en RUST_TERUGVAL 2/3 in ``halal_ebt/eisen.py``).

Vraag: hoe vaak haalt een regel die NIETS weet de lat 'rust' (dat moet zelden zijn), en hoe vaak een
regel die een echt patroon benut (dat moet vaak zijn)? Het script ijkt de eisen 2, 3, 4 en 6 (de maat
``_rustig``: rendement minstens ``behoud`` van vasthouden, diepste val hooguit ``terugval`` van die van
vasthouden). Eis 5 (de toets op toeval) is al geijkt in ``ijking_groepstoets.py``.

Snelle nabootsing, niet de code van de toets: één instrument per run, de regel beslist op de maandgrens
(21 dagen), kosten 0,2 procent per order, 11 jaar ontwikkelperiode, markten uit ``ijking_groepstoets.paden``.
Regels: ``trend`` (belegd als het rendement over 12 maanden boven nul ligt, anders contant) en
``toeval-p`` (elke maand kop of munt, met kans p belegd; weet niets). Vensters: 4 stukken van 33 maanden;
"meeste vensters" = minstens 3 van 4 (de echte venstermaat van de toets kan afwijken).

Gebruik::  python onderzoek/ijking_rustlat.py [aantal markten per geval]   (numpy nodig)
"""

from __future__ import annotations

import os
import sys
import zlib

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ijking_groepstoets as g  # noqa: E402

DPM, DEV_M, PRE_M, K = g.DPM, g.DEV_M, g.PRE_M, g.K
RASTERS = [(b, t) for b in (0.6, 0.75, 0.9) for t in (0.5, 2 / 3, 0.8)]


def curve(r_dag: np.ndarray, pos_maand: np.ndarray, kosten: float) -> np.ndarray:
    """Waardeverloop (n_dagen+1, K) van de regel; kosten per order op de eerste dag van de maand."""
    pos = np.repeat(pos_maand, DPM, axis=0)  # (dagen, K)
    vorige = np.vstack([np.zeros((1, pos.shape[1])), pos[:-1]])
    f = 1 + pos * r_dag
    f = f * (1 - kosten * np.abs(pos - vorige))
    return np.vstack([np.ones((1, pos.shape[1])), np.cumprod(f, axis=0)])


def val(w: np.ndarray) -> np.ndarray:
    return (1 - w / np.maximum.accumulate(w, axis=0)).max(axis=0)


def rustig(w_r, w_v, behoud, terugval):
    rend, vast = w_r[-1] - 1, w_v[-1] - 1
    nodig = np.where(vast > 0, behoud * vast, vast)
    dv = val(w_v)
    return (rend >= nodig) & (dv > 0) & (val(w_r) <= terugval * dv)


def beoordeel(r_dag, pos, kosten):
    """Per raster: (heel, meeste vensters, allebei) als fractie van de runs (kolommen)."""
    uit = {}
    w_v = np.vstack([np.ones((1, r_dag.shape[1])), np.cumprod(1 + r_dag, axis=0)])
    w_r = curve(r_dag, pos, kosten)
    stuk = DEV_M // 4
    for b, t in RASTERS:
        heel = rustig(w_r, w_v, b, t)
        vensters = np.zeros(r_dag.shape[1], int)
        for v in range(4):
            a, e = v * stuk * DPM, (v + 1) * stuk * DPM
            wr, wv = w_r[a : e + 1] / w_r[a], w_v[a : e + 1] / w_v[a]
            vensters += rustig(wr, wv, b, t)
        meeste = vensters >= 3
        uit[(b, t)] = (heel.mean(), meeste.mean(), (heel & meeste).mean())
    return uit


def run(geval, aantal, zaad):
    rng = np.random.default_rng(zaad)
    acc = {}
    for _ in range(aantal):
        r = g.paden(rng, geval)
        dev = r[g.N_PRE :]
        gewoon = np.expm1(dev)
        pre_log = r[: g.N_PRE].reshape(PRE_M, DPM, K).sum(1)
        dev_log_m = dev.reshape(DEV_M, DPM, K).sum(1)
        regels = {
            "trend": g.posities(pre_log, dev_log_m),
            "toeval p=0,8": (rng.random((DEV_M, K)) < 0.8).astype(float),
            "toeval p=0,5": (rng.random((DEV_M, K)) < 0.5).astype(float),
        }
        for naam, pos in regels.items():
            for kosten_naam, kosten in (("gewoon", g.KOSTEN), ("dubbel", 2 * g.KOSTEN)):
                for rs, cijfers in beoordeel(gewoon, pos, kosten).items():
                    acc.setdefault((naam, kosten_naam, rs), []).append(cijfers)
    return {k: np.mean(v, axis=0) for k, v in acc.items()}


def main(arg):
    aantal = int(arg[0]) if arg else 60
    alle = g.gevallen()
    kies = [
        "niets (gewoon): zuivere ruis",
        "niets (gewoon): stijgend, wisselende beweeglijkheid",
        "niets (gewoon): dalend, wisselende beweeglijkheid",
        "niets (gewoon): stijgend, scheef omlaag, onrust na dalingen",
        "trend, Sharpe 0.30 per instrument",
        "trend, Sharpe 0.15 per instrument",
    ]
    if len(arg) > 1:  # alleen geval nummer i (om geval voor geval parallel te draaien)
        kies = [kies[int(arg[1])]]
    for naam in kies:
        res = run(alle[naam], aantal, zlib.crc32(naam.encode()))
        print(f"\n== {naam}  ({aantal} markten x {K} instrumenten)", flush=True)
        for regel in ("trend", "toeval p=0,8", "toeval p=0,5"):
            for kosten in ("gewoon", "dubbel"):
                if kosten == "dubbel" and regel != "trend":
                    continue
                kol = []
                for (b, t) in RASTERS:
                    heel, meeste, beide = res[(regel, kosten, (b, t))]
                    kol.append(f"{beide*100:5.1f}")
                print(f"{regel:<14}{kosten:<7} beide(heel+vensters) % per (behoud,terugval): "
                      + "  ".join(f"{b:.2f}/{t:.2f}:{x}" for (b, t), x in zip(RASTERS, kol)), flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
