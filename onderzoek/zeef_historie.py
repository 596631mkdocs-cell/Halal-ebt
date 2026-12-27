"""Q1 tot en met Q8: acht maandregels één keer op de Londense dagfixings van 1990 tot en met 2010, in dollar.

De regels zijn die uit onderzoek/zeef_metalen.py (E254, E208, E216, E242, E256), daarnaast E242 en E256 zonder
palladium en E256 met een trap als trendrem. De lat (Mohamed, 27 december 2026): rendement minstens dat van het
mandje, diepste val hooguit 85 procent van die van het mandje, en hooguit 9 van 199 cyclisch verschoven versies met
minstens evenveel log-rendement per diepste val. Zonder palladium moet de regel ook goud alleen bijhouden.

Gebruik (PYTHONPATH=src):
  python onderzoek/zeef_historie.py kunstmatig [markten]   de rekensom vooraf
  python onderzoek/zeef_historie.py controle BESTAND DATA  gaten, uitschieters en vergelijking met de NAV; geen regeluitslag
  python onderzoek/zeef_historie.py echt BESTAND           de toets
  python onderzoek/zeef_historie.py ruw BESTAND            beschrijvend: dezelfde regels zonder tikfouten te schrappen
  python onderzoek/zeef_historie.py nulmeting BESTAND      400 willekeurige regels langs dezelfde lat
"""
from __future__ import annotations

import csv
import json
import os
import sys
import zlib
from datetime import date, datetime
from multiprocessing import Pool

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

METALEN = ("goud", "zilver", "platina", "palladium")
KOLOM = {"goud": "gold", "zilver": "silver", "platina": "platinum", "palladium": "palladium"}
EINDE = date(2010, 12, 31)
KOSTEN, VERSIES, HOOGUIT, VAL_DEEL, AANLOOP = 0.002, 199, 9, 0.85, 253
# naam: (bestaande regel, keuze, rem, aantal metalen)
REGELS = {
    "Q1": ("E254", "ulcer", "geen", 4), "Q2": ("E208", "val", "geen", 4), "Q3": ("E216", "val", "breedte", 4),
    "Q4": ("E242", "ulcer", "breedte", 4), "Q5": ("E256", "som", "breedte", 4),
    "Q6": ("E242 zonder palladium", "ulcer", "breedte", 3), "Q7": ("E256 zonder palladium", "som", "breedte", 3),
    "Q8": ("E256 met trap als trendrem", "som", "trap", 4),
}


def rang(x: np.ndarray) -> np.ndarray:
    return np.argsort(np.argsort(x))


def belegd(h: np.ndarray, rem: str) -> float:
    """Belegd deel naar het aantal metalen boven hun gemiddelde van 63 dagen. ``h``: (metalen, dagen)."""
    onder = int((h[:, -1] <= h[:, -63:].mean(1)).sum())
    if rem == "geen":
        return 1.0
    if rem == "breedte":  # hooguit één metaal eronder: vol belegd
        return 1.0 if onder <= 1 else 0.75
    return {0: 1.0, 1: 1.0, 2: 0.75}.get(onder, 0.5)


def gewichten(h: np.ndarray, keuze: str, rem: str) -> np.ndarray:
    """De twee rustigste metalen, 0,5 elk, maal het belegde deel. ``h`` bevat alleen koersen van vóór de beslisdag."""
    niv = h[:, -126:] / np.maximum.accumulate(h[:, -126:], axis=1)
    diepste, ulcer = -niv.min(1), np.sqrt(((1 - niv) ** 2).mean(1))
    if keuze == "val":
        plek = np.argsort(diepste)
    elif keuze == "ulcer":
        plek = np.argsort(ulcer, kind="stable")
    else:
        plek = np.argsort(rang(diepste) + rang(ulcer), kind="stable")
    w = np.zeros(len(h))
    w[plek[:2]] = 0.5
    return w * belegd(h, rem)


def paden(p: np.ndarray, uitvoer: np.ndarray, w: np.ndarray, kosten: float = KOSTEN) -> np.ndarray:
    """Waardeverloop (versies, dagen); ``w`` (versies, maanden, metalen). Zelfde boeking als waarde_pad in zeef_metalen."""
    v, mnd, m = w.shape
    stuk, contant, uit = np.zeros((v, m)), np.ones(v), np.empty((v, len(p)))
    rij, grens = np.arange(v), np.append(uitvoer, len(p))
    for k in range(mnd):
        koers = p[grens[k]]
        nu = stuk * koers
        verschil = w[:, k] * (contant + nu.sum(1))[:, None] - nu
        verkoop = np.minimum(verschil, 0)
        stuk += verkoop / koers
        contant -= verkoop.sum(1) * (1 - kosten)
        for i in range(m):
            koop = np.clip(np.minimum(verschil[:, i], contant / (1 + kosten)), 0, None)
            stuk[rij, i] += koop / koers[i]
            contant -= koop * (1 + kosten)
        uit[:, grens[k] : grens[k + 1]] = contant[:, None] + stuk @ p[grens[k] : grens[k + 1]].T
    return uit / uit[:, :1]


def val(w: np.ndarray) -> np.ndarray:
    return (1 - w / np.maximum.accumulate(w, axis=-1)).max(axis=-1)


def beoordeel(p: np.ndarray, uitvoer: np.ndarray, w: np.ndarray, rng, snel: bool = False) -> dict:
    """``p`` loopt van de eerste uitvoerdag tot en met het einde, met alleen de metalen van de regel; kolom 0 is goud."""
    regel, mandje, goud = paden(p, uitvoer, w[None])[0], (p / p[0]).mean(1), p[:, 0] / p[0, 0]
    ren, ren_m, ren_g = regel[-1] - 1, mandje[-1] - 1, goud[-1] - 1
    v, v_m = float(val(regel)), float(val(mandje))
    uit = {"rendement": ren, "rendement_mandje": ren_m, "rendement_goud": ren_g, "val": v, "val_mandje": v_m, "val_goud": float(val(goud))}
    if ren_m <= 0:
        return uit | {"lat": False, "geslaagd": False, "oordeel": "geen oordeel (mandje had geen positief rendement)"}
    nodig = max(ren_m, ren_g) if p.shape[1] == 3 else ren_m
    uit["lat"] = bool(ren >= nodig and v <= VAL_DEEL * v_m)
    if snel and not uit["lat"]:
        return uit | {"geslaagd": False}
    s = paden(p, uitvoer, np.stack([np.roll(w, int(k), axis=0) for k in rng.integers(2, len(w) - 2, VERSIES)]))
    uit["eis5_even_goed"] = int((np.log(s[:, -1]) / val(s) >= np.log(regel[-1]) / v).sum())
    uit["eis5"] = uit["eis5_even_goed"] <= HOOGUIT
    uit["geslaagd"] = uit["lat"] and uit["eis5"]
    return uit | {"oordeel": "geslaagd" if uit["geslaagd"] else "gezakt"}


def beslisdagen(maand: np.ndarray) -> np.ndarray:
    """Eerste koersdag van elke maand met minstens AANLOOP eerdere koersdagen."""
    u = np.flatnonzero(np.r_[True, maand[1:] != maand[:-1]])
    return u[u >= AANLOOP]


def regelgewichten(prijs: np.ndarray, u: np.ndarray, naam: str) -> np.ndarray:
    _, keuze, rem, m = REGELS[naam]
    return np.stack([gewichten(prijs[k - AANLOOP : k, :m].T, keuze, rem) for k in u])


def toets(prijs: np.ndarray, maand: np.ndarray, naam: str, rng=None, snel: bool = False) -> dict:
    u, m = beslisdagen(maand), REGELS[naam][3]
    w = regelgewichten(prijs, u, naam)
    return {"regel": naam, "bron": REGELS[naam][0], "maanden": len(u), "belegd": float(w.sum(1).mean())} | beoordeel(
        prijs[u[0] :, :m], u - u[0], w, rng or np.random.default_rng(0), snel)


# ------------------------------------------------------------------ data


def _datum(tekst: str) -> date:
    for vorm in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%m/%d/%Y"):
        try:
            return datetime.strptime(tekst.strip()[:10], vorm).date()
        except ValueError:
            pass
    raise SystemExit(f"onbekende datum: {tekst!r}")


def lees(bestand: str) -> dict[str, dict[date, float]]:
    """Per metaal de fixing per dag tot en met 2010 (middagfixing als die er is). Latere regels worden weggegooid."""
    with open(bestand, encoding="utf-8-sig", newline="") as f:
        rijen = list(csv.reader(f))
    kop = [k.strip().lower() for k in rijen[0]]
    kies = {}
    for naam, woord in KOLOM.items():
        kandidaten = [i for i, k in enumerate(kop) if woord in k]
        if not kandidaten:
            raise SystemExit(f"geen kolom voor {naam} in {rijen[0]}")
        kies[naam] = next((i for i in kandidaten if "pm" in kop[i].replace("_", " ").split()), kandidaten[-1])
    dag = next(i for i, k in enumerate(kop) if "date" in k or "datum" in k)
    uit: dict[str, dict[date, float]] = {n: {} for n in METALEN}
    for r in rijen[1:]:
        if not any(r):
            continue
        d = _datum(r[dag])
        if d > EINDE:
            continue
        for n, i in kies.items():
            try:
                x = float(r[i].replace(",", ""))
            except (ValueError, IndexError):
                continue
            if x > 0:
                uit[n][d] = x
    return uit


# Tikfouten in het bestand, geschrapt vóór de eerste poging (voor alle metalen). Twee gronden: de koers wijkt meer dan 6
# procent af van de dag ervoor én erna, terwijl die twee binnen 3 procent van elkaar liggen en noch de ochtendfixing noch
# de NAV hem bevestigt (of hij wijkt meer dan 25 procent af); of de NAV van WisdomTree wijkt meer dan 3 procent af.
TIKFOUTEN = tuple(date.fromisoformat(d) for d in (
    "2002-06-18", "2003-01-06", "2004-06-24", "2005-05-18", "2008-06-25",  # palladium
    "2007-01-17", "2008-09-19", "2008-10-15",  # zilver
    "2007-11-28", "2008-11-18", "2008-11-19", "2008-11-20", "2008-11-21"))  # goud


def tabel(reeksen: dict[str, dict[date, float]], schrap: tuple[date, ...] = TIKFOUTEN) -> tuple[list[date], np.ndarray, np.ndarray]:
    dagen = sorted(set.intersection(*[set(v) for v in reeksen.values()]) - set(schrap))
    return dagen, np.array([[reeksen[n][d] for n in METALEN] for d in dagen]), np.array([d.year * 12 + d.month for d in dagen])


def controle(bestand: str, data: str) -> None:
    from halal_ebt import laders, papier

    reeksen = lees(bestand)
    dagen, prijs, maand = tabel(reeksen)
    print(json.dumps({"gezamenlijke_dagen": len(dagen), "begin": str(dagen[0]), "eind": str(dagen[-1]), "beslismaanden": len(beslisdagen(maand)),
                      "langste_gaten": sorted(((b - a).days, str(a)) for a, b in zip(dagen, dagen[1:]))[-5:]}))
    for i, n in enumerate(METALEN):
        r = np.diff(np.log(prijs[:, i]))
        terug = [str(dagen[k + 1]) for k in range(len(r) - 1) if abs(r[k]) > 0.08 and abs(r[k] + r[k + 1]) < 0.25 * abs(r[k])]
        langst = max((len(s) for s in "".join("0" if x == 0 else " " for x in r).split()), default=0)
        print(json.dumps({"metaal": n, "dagen": len(reeksen[n]), "grootste_sprongen": [(str(dagen[k + 1]), round(float(r[k]), 3)) for k in np.argsort(-abs(r))[:5]],
                          "sprong_en_terug": terug, "langste_reeks_zelfde_koers": langst}))
        nav = {d: x for d, x in laders.wisdomtree_nav(os.path.join(data, papier.METALEN[n][2]))[1] if d <= EINDE}
        samen = sorted(set(nav) & set(reeksen[n]))
        if len(samen) > 60:
            q = np.array([nav[d] / reeksen[n][d] for d in samen])
            print(json.dumps({"metaal": n, "nav_dagen": len(samen), "vanaf": str(samen[0]), "verhouding_begin": q[0], "verhouding_eind": q[-1],
                              "grootste_dagafwijking": float(abs(np.diff(np.log(q))).max()), "mediaan_dagafwijking": float(np.median(abs(np.diff(np.log(q)))))}))


# ------------------------------------------------------------------ kunstmatige markten en nulmeting

GEVALLEN = {
    "ruis stijgend": {"drift": 0.08, "samenhang": 0.5},
    "ruis vlak": {"drift": 0.0, "samenhang": 0.5},
    "beweeglijkheid wisselt, onrust na dalingen": {"drift": 0.10, "samenhang": 0.5, "staarten": 5, "onrust": (0.03, 0.08, 0.91), "kant": -1, "klap": (0.01, -4.0)},
    "trend Sharpe 0,3": {"drift": 0.05, "samenhang": 0.5, "staarten": 5, "onrust": (0.08, 0.0, 0.90), "trend": 0.06},
}
MAANDEN = 236  # mei 1991 tot en met december 2010


def _markt(a: tuple[str, int]) -> list[tuple[bool, bool, bool]]:
    import ijking_groepstoets as g

    g.DEV_M, g.N_DEV = MAANDEN, MAANDEN * g.DPM
    rng = np.random.default_rng([zlib.crc32(a[0].encode()), a[1]])
    prijs = np.exp(np.cumsum(g.paden(rng, GEVALLEN[a[0]])[:, :4], axis=0))
    maand = np.arange(len(prijs)) // g.DPM
    uit = []
    for naam in REGELS:
        x = toets(prijs, maand, naam, rng, snel=True)
        uit.append((x["rendement_mandje"] > 0, x["lat"], x["geslaagd"]))
    return uit


def kunstmatig(n: int) -> None:
    with Pool() as pool:
        for geval in GEVALLEN:
            u = np.array(pool.map(_markt, [(geval, i) for i in range(n)], chunksize=5))
            print(json.dumps({"geval": geval, "markten": n, "geslaagd_procent": {k: round(100 * float(u[:, i, 2].mean()), 1) for i, k in enumerate(REGELS)},
                              "lat_procent": {k: round(100 * float(u[:, i, 1].mean()), 1) for i, k in enumerate(REGELS)},
                              "minstens_een_van_acht": round(100 * float(u[:, :, 2].any(1).mean()), 1)}, ensure_ascii=False), flush=True)


def willekeurig(prijs: np.ndarray, u: np.ndarray, rng) -> np.ndarray:
    """Een willekeurige regel van dezelfde soort: twee metalen op een vaste, willekeurige mix van zes maten, rem of niet."""
    mix, rem = rng.standard_normal(6), ("geen", "breedte", "trap")[rng.integers(3)]
    w = np.zeros((len(u), 4))
    for j, k in enumerate(u):
        h = prijs[k - AANLOOP : k].T
        r = np.diff(np.log(h), axis=1)
        maten = [h[:, -1] / h[:, -1 - n] for n in (21, 63, 126, 252)] + [r[:, -63:].std(1), (h[:, -126:] / np.maximum.accumulate(h[:, -126:], axis=1)).min(1)]
        score = sum(a * rang(x) for a, x in zip(mix, maten))
        w[j, np.argsort(-score, kind="stable")[:2]] = 0.5 * belegd(h, rem)
    return w


def main(a: list[str]) -> int:
    if a[:1] == ["kunstmatig"]:
        kunstmatig(int(a[1]) if len(a) > 1 else 300)
        return 0
    if a[:1] == ["controle"] and len(a) == 3:
        controle(a[1], a[2])
        return 0
    if a[:1] in (["echt"], ["ruw"], ["nulmeting"]) and len(a) == 2:
        dagen, prijs, maand = tabel(lees(a[1]), () if a[0] == "ruw" else TIKFOUTEN)
        if a[0] != "nulmeting":
            for naam in REGELS:
                x = toets(prijs, maand, naam)
                print(json.dumps(x | {"begin": str(dagen[beslisdagen(maand)[0]]), "eind": str(dagen[-1])}, ensure_ascii=False, default=float), flush=True)
            return 0
        u, rng = beslisdagen(maand), np.random.default_rng(6)
        for i in range(400):
            x = beoordeel(prijs[u[0] :], u - u[0], willekeurig(prijs, u, rng), rng)
            print(json.dumps({"nr": i} | x, ensure_ascii=False, default=float), flush=True)
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
