"""De zeef voor regel V1: goud vasthouden als opties duur zijn, op de goudvolatiliteitsindex GVZ (maandelijks).

- Premie op de laatste koersdag van de maand: GVZ min de werkelijke beweeglijkheid van de laatste 21 dagrendementen
  (dollarkoers, op jaarbasis, in procentpunten). Dat is de gewone berekening uit BIS Working Paper 619.
- In als de premie boven de mediaan ligt van alle maandpremies tot en met die maand, anders helemaal uit (contant, 0%).
- Uitvoering tegen de eerste koers van de maand erna. Kosten: half retour per kant (goud 6 bp, zilver 12 bp retour).
- Lat (Mohamed, 17 december 2026): rendement >= vasthouden, diepste val <= 3/4 daarvan, eis 5: hooguit 9 van 199
  cyclisch verschoven versies doen het minstens zo goed. Resultaat in euro.

    python onderzoek/zeef_optiepremie.py kunstmatig [MARKTEN]
    python onderzoek/zeef_optiepremie.py echt DATA goud|zilver BEGIN EIND

De kluis (2023 en later) wordt bij het inlezen weggegooid.
"""
from __future__ import annotations

import csv
import json
import os
import sys
from datetime import date

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
from halal_ebt import laders, papier  # noqa: E402

RETOUR = {"goud": 0.0006, "zilver": 0.0012}
INDEX = {"goud": "GVZCLS", "zilver": "VXSLVCLS"}
VENSTER, VERSIES, HOOGUIT = 21, 199, 9
KLUIS = date(2023, 1, 1)


def besluiten(maand: np.ndarray, usd: np.ndarray, iv: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Uitvoerdag (index), positie en premie per maand; het besluit gebruikt niets van de uitvoerdag of later."""
    r = np.diff(np.log(usd))
    uitvoer, pos, premies = [], [], []
    for u in np.flatnonzero(np.diff(maand)) + 1:  # u = eerste koersdag van een nieuwe maand, u-1 = besluitdag
        if u - 1 < VENSTER or np.isnan(iv[u - 1]):
            continue
        premies.append(iv[u - 1] - 100 * np.sqrt(252 * np.mean(r[u - 1 - VENSTER : u - 1] ** 2)))
        uitvoer.append(u)
        pos.append(float(premies[-1] > np.median(premies)))
    return np.array(uitvoer), np.array(pos), np.array(premies)


def paden(prijs: np.ndarray, uitvoer: np.ndarray, pos: np.ndarray, kant: float) -> np.ndarray:
    """Waardeverloop per dag voor elke rij van ``pos`` (versies, maanden); begint contant op uitvoer[0] = dag 0."""
    pos = np.atleast_2d(pos)
    dag = np.zeros(len(prijs), int)
    dag[uitvoer] = 1
    h = pos[:, np.cumsum(dag) - 1]  # positie vanaf (het slot van) dag d
    groei = np.ones_like(h)
    groei[:, 1:] = 1 + h[:, :-1] * (prijs[1:] / prijs[:-1] - 1)
    wissel = np.abs(np.diff(h, prepend=0, axis=1))
    return np.cumprod(groei * (1 - kant * wissel), axis=1)


def val(w: np.ndarray) -> np.ndarray:
    top = np.maximum(np.maximum.accumulate(w, axis=-1), 1.0)
    return (1 - w / top).max(axis=-1)


def samenhang(prijs: np.ndarray, uitvoer: np.ndarray, pos: np.ndarray, premie: np.ndarray) -> dict:
    """Beschrijvend: maandrendement in 'in'- en 'uit'-maanden, en de correlatie met de premie."""
    rm = np.append(prijs[uitvoer[1:]], prijs[-1]) / prijs[uitvoer] - 1
    a, b = rm[pos == 1], rm[pos == 0]
    if min(len(a), len(b)) < 2:
        return {}
    c = np.corrcoef(premie, rm)[0, 1]
    return {"maanden": len(rm), "gem_in": a.mean(), "gem_uit": b.mean(),
            "t_verschil": (a.mean() - b.mean()) / np.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b)),
            "correlatie": c, "r2": c * c}


def zeef(prijs, uitvoer, pos, premie, metaal, rng=None, snel=False) -> dict:
    """``prijs`` loopt van de eerste uitvoerdag tot en met het einde; ``uitvoer`` telt vanaf 0."""
    rng = rng or np.random.default_rng(0)
    kant = RETOUR[metaal] / 2
    hold = paden(prijs, uitvoer, np.ones(len(pos)), kant)[0]
    w = paden(prijs, uitvoer, pos, kant)[0]
    ren, ren_h, v, v_h = w[-1] - 1, hold[-1] - 1, val(w), val(hold)
    uit = {"rendement": ren, "rendement_vasthouden": ren_h, "val": v, "val_vasthouden": v_h, "deel_in": pos.mean(),
           "orders": int(np.abs(np.diff(pos, prepend=0)).sum())}
    if not snel:
        uit["samenhang"] = samenhang(prijs, uitvoer, pos, premie)
    if ren_h <= 0:
        return uit | {"geslaagd": False, "oordeel": "geen oordeel (vasthouden had geen positief rendement)"}
    uit["lat"] = bool(ren >= ren_h and v <= 0.75 * v_h)
    if snel and not uit["lat"]:
        return uit | {"geslaagd": False}
    s = paden(prijs, uitvoer, np.stack([np.roll(pos, k) for k in rng.integers(2, len(pos) - 2, VERSIES)]), kant)
    score = np.where(s[:, -1] - 1 >= ren_h, val(s) / v_h, 5.0)
    echt = v / v_h if ren >= ren_h else 5.0
    uit["eis5_even_goed"] = int((score <= echt).sum())
    uit["eis5"] = uit["eis5_even_goed"] <= HOOGUIT
    uit["geslaagd"] = uit["lat"] and uit["eis5"]
    return uit | {"oordeel": "geslaagd" if uit["geslaagd"] else "gezakt"}


def lees(data: str, metaal: str):
    """Dagen, eurokoers, dollarkoers en index (laatste waarde van hooguit 7 dagen oud), alles vóór de kluis."""
    nav = laders.wisdomtree_nav(os.path.join(data, papier.METALEN[metaal][2]))[1]
    eurusd = laders.ecb_reeks(os.path.join(data, "data-live", "ecb", "eurusd.csv"), "eurusd")
    usd = {d: x for d, x in nav if d < KLUIS}
    eur = {k.tijd.date(): k.slot for k in laders.in_euro(metaal, nav, eurusd) if k.tijd.date() < KLUIS}
    with open(os.path.join(data, "data-optieprijzen", "fred", INDEX[metaal] + ".csv")) as f:
        ix = [(date.fromisoformat(d), float(x)) for d, x in list(csv.reader(f))[1:] if x not in ("", ".")]
    ix = [r for r in ix if r[0] < KLUIS]
    dagen = sorted(set(usd) & set(eur))
    iv, j = np.full(len(dagen), np.nan), -1
    for i, d in enumerate(dagen):
        while j + 1 < len(ix) and ix[j + 1][0] <= d:
            j += 1
        if j >= 0 and (d - ix[j][0]).days <= 7:
            iv[i] = ix[j][1]
    return dagen, np.array([eur[d] for d in dagen]), np.array([usd[d] for d in dagen]), iv


def venster(dagen, uitvoer, begin: date, eind: date):
    """De maanden waarvan de uitvoerdag in de periode ligt, en de dagindex van het einde (exclusief)."""
    m = np.array([begin <= dagen[u] <= eind for u in uitvoer])
    return m, sum(d <= eind for d in dagen)


def echt(data: str, metaal: str, begin: date, eind: date) -> dict:
    if eind >= KLUIS:
        raise SystemExit("de kluis blijft dicht")
    dagen, eur, usd, iv = lees(data, metaal)
    uitvoer, pos, premie = besluiten(np.array([d.year * 12 + d.month for d in dagen]), usd, iv)
    m, e = venster(dagen, uitvoer, begin, eind)
    u, eerste = uitvoer[m], uitvoer[m][0]
    return {"regel": "V1", "metaal": metaal, "begin": dagen[eerste].isoformat(), "eind": dagen[e - 1].isoformat(),
            "maanden_voorgeschiedenis": int((uitvoer < eerste).sum())} | zeef(eur[eerste:e], u - eerste, pos[m], premie[m], metaal)


def kunstmatige_markt(rng, r2: float):
    """Tien-plus jaren van 252 dagen (21 per maand): 43 maanden aanloop en 132 testmaanden, drift 3 procent per jaar.

    De premie is een traag proces (autocorrelatie 0,6 per maand) dat ``r2`` van het maandrendement verklaart."""
    mnd = 43 + 132 + 1
    x = np.empty(mnd)
    x[0] = rng.standard_normal()
    for i in range(1, mnd):
        x[i] = 0.6 * x[i - 1] + 0.8 * rng.standard_normal()
    lv = np.empty(mnd)
    lv[0] = 0
    for i in range(1, mnd):
        lv[i] = 0.8 * lv[i - 1] + 0.6 * 0.3 * rng.standard_normal()
    sd = 0.0095 * np.exp(lv - 0.045)
    vorige = np.r_[0.0, x[:-1]]
    mu = 0.0025 + np.sqrt(r2) * 0.0095 * np.sqrt(21) * vorige
    r = (np.repeat(mu / 21, 21) + np.repeat(sd, 21) * rng.standard_normal(mnd * 21))
    p = 100 * np.exp(np.cumsum(r))
    maand = np.repeat(np.arange(mnd), 21)
    rv = np.full(len(r), np.nan)
    lr2 = np.diff(np.log(p)) ** 2
    c = np.cumsum(np.r_[0, lr2])
    rv[21:] = 100 * np.sqrt(252 * (c[21:] - c[:-21]) / 21)
    return maand, p, rv + 1.0 + 3 * np.repeat(x, 21)


def main(a: list[str]) -> int:
    if a[:1] == ["kunstmatig"]:
        n = int(a[1]) if len(a) > 1 else 1000
        for r2 in (0.0, 0.01, 0.03, 0.076):
            rng = np.random.default_rng(1)
            t = {"lat": 0, "geslaagd": 0, "geen_oordeel": 0}
            for _ in range(n):
                maand, p, iv = kunstmatige_markt(rng, r2)
                u, pos, pr = besluiten(maand, p, iv)
                u, pos, pr = u[-132:], pos[-132:], pr[-132:]
                x = zeef(p[u[0]:], u - u[0], pos, pr, "goud", rng, snel=True)
                t["lat"] += x.get("lat", False)
                t["geslaagd"] += x["geslaagd"]
                t["geen_oordeel"] += "oordeel" in x and "geen" in x["oordeel"]
            print(json.dumps({"r2_per_maand": r2, "markten": n} | {k: round(100 * v / n, 1) for k, v in t.items()}), flush=True)
        return 0
    if a[:1] == ["echt"] and len(a) == 5:
        x = echt(a[1], a[2], date.fromisoformat(a[3]), date.fromisoformat(a[4]))
        print(json.dumps(x, ensure_ascii=False, default=float))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
