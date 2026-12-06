"""IJking van de groepstoets: klopt de 5 procent van onderdeel b, en hoe scherp is de toets?

Onderdeel b van de groepstoets (zie ``GROEPSMAAT`` in ``halal_ebt/eisen.py``) belooft dat een
regel die niets weet hooguit in 5 procent van de gevallen slaagt. Dit script rekent dat na
op kunstmatige markten waarvan we het antwoord kennen: markten waarin niets te voorspellen
valt (de toets hoort daar in ongeveer 5 procent van de gevallen te slagen) en markten met
een ingebouwd trendeffect (daar hoort ze zo vaak mogelijk te slagen).

Het is een snelle nabootsing en niet de code van de toets zelf. Een maand telt 21 dagen, de
regel beslist op de maandgrens (belegd als het rendement over 12 maanden boven nul ligt,
anders contant) en elk instrument heeft elke dag een koers. De opzet volgt H1: 17
instrumenten, 13 maanden voorgeschiedenis, 11 jaar ontwikkelperiode, 0,2 procent kosten per
order, 199 toevalsversies, hooguit 9 minstens zo goed.

Twee opzetten staan naast elkaar:

* ``kop-of-munt`` met score ``tijdkeuze``: de maat die in ``GROEPSMAAT`` staat. Per dag
  beslist het toeval of de beweging gespiegeld wordt, en de score telt alleen wanneer de
  regel belegd was.
* ``schudden`` met score ``totaal``: de eerste versie, die is afgevallen. De dagen kregen
  een toevallige volgorde en de score was het hele rendement van de regel. Bij wisselende
  beweeglijkheid slaagde een regel die niets wist daar te vaak.

Dit script heeft numpy nodig; de rest van de repository niet. Gebruik::

    python onderzoek/ijking_groepstoets.py              # de maat uit GROEPSMAAT, 1000 markten per geval
    python onderzoek/ijking_groepstoets.py 1000 schudden totaal
"""

from __future__ import annotations

import json
import sys
import time
import zlib
from multiprocessing import Pool

import numpy as np

K, DPM, PRE_M, DEV_M, LOOK = 17, 21, 13, 132, 12
N_PRE, N_DEV = PRE_M * DPM, DEV_M * DPM
KOSTEN = 0.0005 + 0.0015  # per order: de helft van 0,1% spread per retourtje plus 0,15% wisselkosten
BEURTEN, HOOGUIT = 199, 9


def paden(rng, geval: dict) -> np.ndarray:
    """Dagelijkse logrendementen van K instrumenten, voorgeschiedenis en ontwikkelperiode achter elkaar."""
    n = N_PRE + N_DEV
    samenhang = geval.get("samenhang", 0.0)
    if geval.get("staarten"):  # dikke staarten: een t-verdeling met zoveel vrijheidsgraden
        df = geval["staarten"]
        schaal = np.sqrt(df / (df - 2))
        gemeen, eigen = rng.standard_t(df, size=(n, 1)) / schaal, rng.standard_t(df, size=(n, K)) / schaal
    else:
        gemeen, eigen = rng.standard_normal((n, 1)), rng.standard_normal((n, K))
    z = np.sqrt(samenhang) * gemeen + np.sqrt(1 - samenhang) * eigen
    if geval.get("klap"):  # af en toe een grote sprong één kant op: een scheve verdeling
        kans, grootte = geval["klap"]
        z = z + grootte * (rng.random((n, K)) < kans)
        z = (z - kans * grootte) / np.sqrt(1 + kans * (1 - kans) * grootte**2)

    # Wisselende beweeglijkheid: onrust houdt aan, en volgt desgewenst vooral op dalingen of op stijgingen.
    variantie = np.ones((n, K))
    if geval.get("onrust"):
        op_alles, op_een_kant, blijft = geval["onrust"]
        kant = geval.get("kant", 0)  # -1: extra onrust na dalingen, +1: na stijgingen
        h, schokken = np.ones(K), np.empty_like(z)
        for t in range(n):
            variantie[t] = h
            schokken[t] = np.sqrt(h) * z[t]
            extra = op_een_kant * (np.sign(z[t]) == kant) if kant else 0.0
            vast = 1 - op_alles - op_een_kant / 2 * abs(kant) - blijft  # zo blijft de variantie gemiddeld 1
            h = vast + (op_alles + extra) * schokken[t] ** 2 + blijft * h
        z = schokken

    sigma = 0.015 * rng.uniform(0.6, 1.6, size=K)  # het ene instrument is wilder dan het andere
    r = sigma * z + geval.get("drift", 0.0) / 252.0
    if geval.get("gewoon"):  # het verwachte gewone rendement is elke dag gelijk, in plaats van het logrendement
        r = r - 0.5 * sigma**2 * variantie
    if geval.get("trend"):  # een traag wisselend verwacht rendement: hier valt wel iets te voorspellen
        traagheid, sterkte = 0.9, geval["trend"]
        x = np.empty((PRE_M + DEV_M, K))
        x[0] = rng.standard_normal(K)
        for m in range(1, PRE_M + DEV_M):
            x[m] = traagheid * x[m - 1] + np.sqrt(1 - traagheid**2) * rng.standard_normal(K)
        r = r + np.repeat(x, DPM, axis=0) * sterkte * sigma
    return r


def posities(pre_log: np.ndarray, dev_log: np.ndarray) -> np.ndarray:
    """Per maand van de ontwikkelperiode: belegd (1) als het rendement over de 12 maanden ervoor boven nul ligt."""
    vorm = dev_log.shape[:-2]
    maanden = np.concatenate([np.broadcast_to(pre_log, vorm + pre_log.shape), dev_log], axis=-2)
    stand = np.concatenate([np.zeros(vorm + (1, K)), np.cumsum(maanden, axis=-2)], axis=-2)
    j = np.arange(PRE_M, PRE_M + DEV_M)
    return (stand[..., j, :] - stand[..., j - LOOK, :] > 0).astype(float)


def groepsscore(pre_log, dev_log, dev_gewoon, sigma, score: str):
    """De score van de groep en het aantal orders, voor één markt of een stapel toevalsversies."""
    pos = posities(pre_log, dev_log)
    vorige = np.concatenate([np.zeros(dev_log.shape[:-2] + (1, K)), pos[..., :-1, :]], axis=-2)
    orders = np.abs(pos - vorige).sum(axis=-2)
    winst = (pos * dev_gewoon).sum(axis=-2) - KOSTEN * orders
    if score == "tijdkeuze":  # min wat hetzelfde belegde deel zonder keuze van moment had opgeleverd
        winst = winst - pos.mean(axis=-2) * dev_gewoon.sum(axis=-2)
    return (winst / N_DEV / sigma).mean(axis=-1), orders.sum(axis=-1), pos


def toets(rng, r: np.ndarray, opzet: str, score: str) -> tuple[int, float, float]:
    """Eén markt: hoeveel van de toevalsversies scoren minstens zo hoog als de echte?"""
    pre_log = r[:N_PRE].reshape(PRE_M, DPM, K).sum(1)
    dev = r[N_PRE:]
    gewoon = np.expm1(dev)
    sigma = gewoon.std(axis=0, ddof=1)

    def per_maand(dagen: np.ndarray) -> np.ndarray:
        return dagen.reshape(dagen.shape[:-2] + (DEV_M, DPM, K)).sum(-2)

    echt, orders, pos = groepsscore(pre_log, per_maand(dev), per_maand(gewoon), sigma, score)
    lang_kort = (2 * pos - 1) * per_maand(dev)  # lang of kort, zonder kosten: de maat uit de literatuur
    sharpe = float((lang_kort.mean(0) / lang_kort.std(0, ddof=1)).mean() * np.sqrt(12))

    if opzet == "kop-of-munt":  # per dag gespiegeld rond het gemiddelde of niet, voor alle instrumenten gelijk
        midden = dev.mean(0)
        versies = midden + rng.choice((-1.0, 1.0), size=(BEURTEN, N_DEV, 1)) * (dev - midden)
        toeval, _, _ = groepsscore(pre_log, per_maand(versies), per_maand(np.expm1(versies)), sigma, score)
    else:  # schudden: de dagen in een toevallige volgorde, voor alle instrumenten dezelfde
        volgorde = np.argsort(rng.random((BEURTEN, N_DEV)), axis=1)
        toeval, _, _ = groepsscore(pre_log, per_maand(dev[volgorde]), per_maand(gewoon[volgorde]), sigma, score)
    return int((toeval >= echt).sum()), float(orders), sharpe


def _deel(taak) -> list:
    geval, zaad, aantal, opzet, score = taak
    rng = np.random.default_rng(zaad)
    return [toets(rng, paden(rng, geval), opzet, score) for _ in range(aantal)]


def _sharpe(geval: dict, aantal: int = 150) -> float:
    """De gemiddelde Sharpe per instrument van lang-of-kort op het 12-maandssignaal, zonder kosten."""
    rng = np.random.default_rng(5)
    waarden = []
    for _ in range(aantal):
        r = paden(rng, geval)
        dev_log = r[N_PRE:].reshape(DEV_M, DPM, K).sum(1)
        lang_kort = (2 * posities(r[:N_PRE].reshape(PRE_M, DPM, K).sum(1), dev_log) - 1) * dev_log
        waarden.append((lang_kort.mean(0) / lang_kort.std(0, ddof=1)).mean() * np.sqrt(12))
    return float(np.mean(waarden))


def trendsterkte(doel: float, basis: dict) -> float:
    """De sterkte van het ingebouwde trendeffect waarbij lang-of-kort per instrument Sharpe ``doel`` haalt."""
    laag, hoog = 0.0, 0.2
    for _ in range(12):
        midden = (laag + hoog) / 2
        laag, hoog = (midden, hoog) if _sharpe({**basis, "trend": midden}) < doel else (laag, midden)
    return (laag + hoog) / 2


def gevallen() -> dict[str, dict]:
    onrustig = {"samenhang": 0.3, "staarten": 5, "onrust": (0.08, 0.0, 0.90)}
    hardnekkig = {"samenhang": 0.3, "staarten": 4, "onrust": (0.12, 0.0, 0.87)}
    na_dalingen = {"samenhang": 0.3, "staarten": 5, "onrust": (0.03, 0.08, 0.91), "kant": -1, "klap": (0.01, -4.0)}
    na_stijgingen = {"samenhang": 0.3, "staarten": 5, "onrust": (0.03, 0.08, 0.91), "kant": 1, "klap": (0.01, 4.0)}
    niets = {
        "zuivere ruis": {},
        "dalend, samenhang tussen de instrumenten": {"drift": -0.10, "samenhang": 0.3},
        "dalend, wisselende beweeglijkheid": {"drift": -0.10, **onrustig},
        "stijgend, wisselende beweeglijkheid": {"drift": 0.10, **onrustig},
        "dalend, zeer hardnekkige beweeglijkheid": {"drift": -0.10, **hardnekkig},
        "stijgend, zeer hardnekkige beweeglijkheid": {"drift": 0.10, **hardnekkig},
        "dalend, scheef omlaag, onrust na dalingen": {"drift": -0.10, **na_dalingen},
        "stijgend, scheef omlaag, onrust na dalingen": {"drift": 0.10, **na_dalingen},
        "dalend, scheef omhoog, onrust na stijgingen": {"drift": -0.10, **na_stijgingen},
        "stijgend, scheef omhoog, onrust na stijgingen": {"drift": 0.10, **na_stijgingen},
    }
    alle = {}
    # Twee lezingen van "niets te voorspellen": het verwachte gewone rendement is elke dag gelijk (de
    # gebruikelijke), of het verwachte logrendement is elke dag gelijk.
    for lezing, extra in (("gewoon", {"gewoon": True}), ("log", {})):
        for naam, geval in niets.items():
            alle[f"niets ({lezing}): {naam}"] = {**geval, **extra}
    for doel in (0.30, 0.15):
        sterkte = trendsterkte(doel, onrustig)  # zonder drift: alleen het effect van de trend zelf
        alle[f"trend, Sharpe {doel:.2f} per instrument"] = {"drift": -0.05, **onrustig, "trend": sterkte}
    return alle


def hoofd(argumenten: list[str]) -> int:
    aantal = int(argumenten[0]) if argumenten else 1000
    opzet = argumenten[1] if len(argumenten) > 1 else "kop-of-munt"
    score = argumenten[2] if len(argumenten) > 2 else "tijdkeuze"
    if opzet not in ("kop-of-munt", "schudden") or score not in ("tijdkeuze", "totaal"):
        print("gebruik: ijking_groepstoets.py [aantal] [kop-of-munt|schudden] [tijdkeuze|totaal]")
        return 2
    print(f"opzet {opzet}, score {score}, {aantal} markten per geval, {BEURTEN} toevalsversies per markt")
    uit = {}
    with Pool(4) as pool:
        for naam, geval in gevallen().items():
            begin = time.time()
            zaad = zlib.crc32(naam.encode("utf-8"))  # per geval een vast zaad, los van de volgorde
            taken = [(geval, [zaad, deel], aantal // 4, opzet, score) for deel in range(4)]
            rijen = [rij for stuk in pool.map(_deel, taken) for rij in stuk]
            minstens = np.array([rij[0] for rij in rijen])
            uit[naam] = {
                "markten": len(rijen),
                "geslaagd": float((minstens <= HOOGUIT).mean()),
                "orders_gemiddeld": float(np.mean([rij[1] for rij in rijen])),
                "orders_minste": float(np.min([rij[1] for rij in rijen])),
                "sharpe_lang_of_kort": float(np.mean([rij[2] for rij in rijen])),
            }
            cijfers = uit[naam]
            print(
                f"{naam:<62} geslaagd {cijfers['geslaagd'] * 100:5.1f}%   orders {cijfers['orders_gemiddeld']:4.0f}"
                f"   Sharpe lang-of-kort {cijfers['sharpe_lang_of_kort']:+.2f}   ({time.time() - begin:.0f} s)",
                flush=True,
            )
    print(json.dumps(uit, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(hoofd(sys.argv[1:]))
