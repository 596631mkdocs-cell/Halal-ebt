"""P1 tot en met P4 op papier: vier deterministische regels op vier metalen, naast het mandje van vasthouden.

De tekst staat vast in ``logboek/voorregistraties/P1-beweeglijkheid-metalen.md`` en
``P2-gelijk-gewicht-metalen.md`` (logboekregel 54 tot en met 63), P3 en P4 idem (regel 64 tot en met 73). Wat hier staat volgt die tekst; wijkt de code af,
dan is de code fout. Geen model, geen order: alleen koersen lezen, een papieren kasboek bijhouden.

Een run per dag is genoeg en vaker draaien verandert niets: het eerste volledige koersmoment van een dag telt, en elke
maand wordt één keer beslist.

    python -m halal_ebt.papier run --data DATA --staat STAAT
    python -m halal_ebt.papier meet --data DATA --staat STAAT
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import date, datetime
from pathlib import Path
from statistics import pstdev

from . import laders
from .gevoel.bronnen import Trading212
from .kern import UTC, tijd_naar_tekst, vaste_json, vingerafdruk

EERSTE_DAG = date(2026, 12, 14)
EERSTE_DAG_P5 = date(2026, 12, 21)  # P5 (= E182) begint later dan P1 tot en met P4; zie voorregistraties/P5-E182-op-papier.md
EERSTE_DAG_P6 = date(2026, 12, 21)  # P6 (= E216); zie voorregistraties/P6-E216-op-papier.md
EERSTE_DAG_P7 = date(2026, 12, 22)  # P7 (= E62); zie voorregistraties/P7-E62-op-papier.md
EERSTE_DAG_P8 = date(2027, 1, 4)  # P8 (= E256); zie voorregistraties/P8-E256-op-papier.md
LATER = {"P5": EERSTE_DAG_P5, "P6": EERSTE_DAG_P6, "P7": EERSTE_DAG_P7, "P8": EERSTE_DAG_P8}
VAL_DEEL = {"P8": 0.85}  # diepste val hooguit dit deel van die van het mandje (Mohamed, 27 december 2026); de andere regels 0,75
START_EURO = 1000.0
KOSTEN = 0.002  # per order, deel van de omzet
METALEN = {  # naam: (ticker op de oefenrekening, ISIN, NAV-bestand)
    "goud": ("PHAUa_EQ", "JE00B1VS3770", "data-live/wisdomtree/physical-gold-JE00B1VS3770.xlsx"),
    "zilver": ("PHAGa_EQ", "JE00B1VS3333", "data-live/wisdomtree/physical-silver-JE00B1VS3333.xlsx"),
    "platina": ("VZLAd_EQ", "JE00B1VS2W53", "data-ronde2/wisdomtree/physical-platinum-JE00B1VS2W53.xlsx"),
    "palladium": ("VZLBd_EQ", "JE00B1VS3002", "data-ronde2/wisdomtree/physical-palladium-JE00B1VS3002.xlsx"),
}
NAMEN = list(METALEN)
REGELS = ("P1", "P2", "P3", "P4", "P5", "P6", "P7", "P8", "mandje")
TE_BEOORDELEN = ("P1", "P2", "P3", "P4", "P5", "P6", "P7", "P8")
KORT, LANG = 63, 252


# ------------------------------------------------------------------ de regels (zuiver)


def dagrendementen(prijzen: list[float]) -> list[float]:
    return [b / a - 1.0 for a, b in zip(prijzen, prijzen[1:])]


def gewichten_p1(rendementen: dict[str, list[float]]) -> dict[str, float]:
    """0,25 x min(1; v252 / v63) per metaal, met v de standaardafwijking van de laatste 252 en 63 dagrendementen."""
    uit = {}
    for naam in NAMEN:
        r = rendementen[naam]
        if len(r) < LANG:
            raise ValueError(f"{naam}: minder dan {LANG} dagrendementen")
        v63, v252 = pstdev(r[-KORT:]), pstdev(r[-LANG:])
        uit[naam] = 0.25 if v63 <= 0 else 0.25 * min(1.0, v252 / v63)
    return uit


def gewichten_p5(rendementen: dict[str, list[float]]) -> dict[str, float]:
    """P5 = E182: de twee metalen met de kleinste diepste val binnen 126 dagen 0,35, de twee andere 0,15; alle gewichten
    maal (0,5 plus 0,5 maal het aandeel metalen boven zijn 63-daags gemiddelde); de rest contant."""
    diepst, boven = {}, 0
    for naam in NAMEN:
        r = rendementen[naam]
        if len(r) < 126:
            raise ValueError(f"{naam}: minder dan 126 dagrendementen")
        niveau, reeks = 1.0, [1.0]
        for x in r[-125:]:
            niveau *= 1.0 + x
            reeks.append(niveau)
        top = 0.0
        laagste = 1.0
        for n in reeks:
            top = max(top, n)
            laagste = min(laagste, n / top)
        diepst[naam] = laagste
        if reeks[-1] > sum(reeks[-63:]) / 63:
            boven += 1
    beste = sorted(NAMEN, key=lambda n: (-diepst[n], NAMEN.index(n)))[:2]
    factor = 0.5 + 0.5 * boven / 4
    return {naam: (0.35 if naam in beste else 0.15) * factor for naam in NAMEN}


def gewichten_p6(rendementen: dict[str, list[float]]) -> dict[str, float]:
    """P6 = E216: de twee metalen met de kleinste diepste val binnen 126 dagen krijgen 0,5 elk, de twee andere 0; staan minder dan
    3 van de 4 metalen boven hun 63-daags gemiddelde, dan alle gewichten maal 0,75 (rest contant)."""
    diepst, boven = {}, 0
    for naam in NAMEN:
        r = rendementen[naam]
        if len(r) < 126:
            raise ValueError(f"{naam}: minder dan 126 dagrendementen")
        niveau, reeks = 1.0, [1.0]
        for x in r[-125:]:
            niveau *= 1.0 + x
            reeks.append(niveau)
        top, laagste = 0.0, 1.0
        for n in reeks:
            top = max(top, n)
            laagste = min(laagste, n / top)
        diepst[naam] = laagste
        if reeks[-1] > sum(reeks[-63:]) / 63:
            boven += 1
    beste = sorted(NAMEN, key=lambda n: (-diepst[n], NAMEN.index(n)))[:2]
    factor = 1.0 if boven >= 3 else 0.75
    return {naam: (0.5 if naam in beste else 0.0) * factor for naam in NAMEN}


def gewichten_p7(rendementen: dict[str, list[float]]) -> dict[str, float]:
    """P7 = E62: de twee metalen met de kleinste prijsverandering over 21 dagen 0,35, de twee andere 0,15; staan minder dan
    3 van de 4 metalen boven hun 63-daags gemiddelde, dan alle gewichten maal 0,25 (rest contant)."""
    verandering, boven = {}, 0
    for naam in NAMEN:
        r = rendementen[naam]
        if len(r) < 63:
            raise ValueError(f"{naam}: minder dan 63 dagrendementen")
        niveau, reeks = 1.0, [1.0]
        for x in r[-62:]:
            niveau *= 1.0 + x
            reeks.append(niveau)
        verandering[naam] = reeks[-1] / reeks[-22] - 1.0
        if reeks[-1] > sum(reeks) / 63:
            boven += 1
    laagste = sorted(NAMEN, key=lambda n: (verandering[n], NAMEN.index(n)))[:2]
    factor = 1.0 if boven >= 3 else 0.25
    return {naam: (0.35 if naam in laagste else 0.15) * factor for naam in NAMEN}


def gewichten_p8(rendementen: dict[str, list[float]]) -> dict[str, float]:
    """P8 = E256: per metaal de rang van de diepste val en de rang van de ulcerindex, beide over 126 dagen (kleinste eerst); de
    twee metalen met de laagste som van rangen krijgen 0,5 elk, de twee andere 0; staan minder dan 3 van de 4 metalen boven
    hun 63-daags gemiddelde, dan alle gewichten maal 0,75 (rest contant)."""
    diepst, ulcer, boven = {}, {}, 0
    for naam in NAMEN:
        r = rendementen[naam]
        if len(r) < 126:
            raise ValueError(f"{naam}: minder dan 126 dagrendementen")
        niveau, reeks = 1.0, [1.0]
        for x in r[-125:]:
            niveau *= 1.0 + x
            reeks.append(niveau)
        top, vallen = 0.0, []
        for n in reeks:
            top = max(top, n)
            vallen.append(1.0 - n / top)
        diepst[naam], ulcer[naam] = max(vallen), math.sqrt(sum(v * v for v in vallen) / len(vallen))
        if reeks[-1] > sum(reeks[-63:]) / 63:
            boven += 1
    som = {n: sorted(NAMEN, key=diepst.get).index(n) + sorted(NAMEN, key=ulcer.get).index(n) for n in NAMEN}
    beste = sorted(NAMEN, key=som.get)[:2]
    factor = 1.0 if boven >= 3 else 0.75
    return {naam: (0.5 if naam in beste else 0.0) * factor for naam in NAMEN}


def gewichten_p2() -> dict[str, float]:
    return {naam: 0.25 for naam in NAMEN}


def gewichten_p3(rendementen: dict[str, list[float]]) -> dict[str, float]:
    """De twee metalen met het hoogste rendement over de 252 dagen die 21 dagen eerder eindigen, elk 50 procent."""
    score = {}
    for naam in NAMEN:
        r = rendementen[naam]
        if len(r) < LANG + 21:
            raise ValueError(f"{naam}: minder dan {LANG + 21} dagrendementen")
        groei = 1.0
        for x in r[-(LANG + 21) : -21]:
            groei *= 1.0 + x
        score[naam] = groei - 1.0
    beste = sorted(NAMEN, key=lambda n: (-score[n], NAMEN.index(n)))[:2]
    return {naam: 0.5 if naam in beste else 0.0 for naam in NAMEN}


def gewichten_p4(rendementen: dict[str, list[float]]) -> dict[str, float]:
    """Gewicht omgekeerd aan v63, de standaardafwijking van de laatste 63 dagrendementen; samen 1."""
    omgekeerd = {}
    for naam in NAMEN:
        r = rendementen[naam]
        if len(r) < KORT:
            raise ValueError(f"{naam}: minder dan {KORT} dagrendementen")
        v = pstdev(r[-KORT:])
        omgekeerd[naam] = 1.0 / v if v > 0 else 1e9
    som = sum(omgekeerd.values())
    return {naam: omgekeerd[naam] / som for naam in NAMEN}


# ------------------------------------------------------------------ het dossier


def nav_reeksen(data: str | Path) -> dict[str, list[tuple[date, float]]]:
    data = Path(data)
    return {naam: laders.wisdomtree_nav(data / pad)[1] for naam, (_, _, pad) in METALEN.items()}


def in_euro(data: str | Path, nav: dict[str, list[tuple[date, float]]]) -> dict[str, list[tuple[date, float]]]:
    """De NAV in euro met de ECB-koers van die dag, precies zoals de zeef (onderzoek/zeef_metalen.py) rekent."""
    eurusd = laders.ecb_reeks(Path(data) / "data-live" / "ecb" / "eurusd.csv", "eurusd")
    return {naam: [(k.tijd.date(), k.slot) for k in laders.in_euro(naam, nav[naam], eurusd)] for naam in NAMEN}


def rendementen_in_euro(nav_euro: dict[str, list[tuple[date, float]]], koersen: list[dict]) -> dict[str, list[float]]:
    """Dagrendementen in euro voor P5 tot en met P8, die in euro getest zijn.

    De NAV per stuk in euro en de beurskoers van de ETC zijn dezelfde grootheid. De overgang tussen beide telt dus mee.
    """
    return {n: dagrendementen([w for _, w in nav_euro[n]] + [k["prijzen"][n] for k in koersen if n in k["prijzen"]]) for n in NAMEN}


def rendementen_uit(nav: dict[str, list[tuple[date, float]]], koersen: list[dict]) -> dict[str, list[float]]:
    """Dagrendementen uit de NAV tot de laatste NAV-datum, daarna uit de vastgelegde dagkoersen (P1, P3 en P4).

    De sprong van NAV (dollar) naar eigen koers (euro) telt niet mee, en dagen zonder koers ook niet.
    """
    uit = {}
    for naam in NAMEN:
        reeks = [w for _, w in nav[naam]]
        eigen = [k["prijzen"][naam] for k in koersen if naam in k["prijzen"]]
        uit[naam] = dagrendementen(reeks) + dagrendementen(eigen)
    return uit


# ------------------------------------------------------------------ opslag


def _lees(pad: Path) -> list[dict]:
    if not pad.exists():
        return []
    with open(pad, encoding="utf-8") as f:
        return [json.loads(r) for r in f if r.strip()]


def _voeg_toe(pad: Path, regel: dict) -> dict:
    regels = _lees(pad)
    kern = {**regel, "nr": len(regels) + 1, "vorige": regels[-1]["hash"] if regels else "0" * 64}
    kern["hash"] = vingerafdruk(vaste_json(kern))
    pad.parent.mkdir(parents=True, exist_ok=True)
    with open(pad, "a", encoding="utf-8", newline="\n") as f:
        f.write(vaste_json(kern).decode("utf-8") + "\n")
        f.flush()
    return kern


def controleer_ketting(pad: Path) -> list[str]:
    problemen, vorige = [], "0" * 64
    for i, r in enumerate(_lees(pad), 1):
        kern = {k: v for k, v in r.items() if k != "hash"}
        if r.get("nr") != i or r.get("vorige") != vorige or r.get("hash") != vingerafdruk(vaste_json(kern)):
            problemen.append(f"{pad.name} regel {i} klopt niet")
        vorige = r.get("hash", "")
    return problemen


# ------------------------------------------------------------------ het kasboek


def nieuw_kasboek() -> dict:
    return {"contant": START_EURO, "stukken": {n: 0.0 for n in NAMEN}, "gewichten": None, "gekocht": False}


def waarde(kas: dict, prijzen: dict[str, float]) -> float:
    return kas["contant"] + sum(kas["stukken"][n] * prijzen[n] for n in NAMEN)


def herschik(kas: dict, prijzen: dict[str, float], doel: dict[str, float]) -> dict:
    """Verkoop eerst wat te zwaar is, koop dan wat te licht is; 0,2 procent van de omzet per order."""
    totaal = waarde(kas, prijzen)
    stukken, contant = dict(kas["stukken"]), kas["contant"]
    verschil = {n: doel[n] * totaal - stukken[n] * prijzen[n] for n in NAMEN}
    for n in NAMEN:  # verkopen
        if verschil[n] < 0:
            omzet = -verschil[n]
            stukken[n] -= omzet / prijzen[n]
            contant += omzet * (1 - KOSTEN)
    for n in NAMEN:  # kopen: de kosten gaan van de koopsom af, zodat contant niet onder nul komt
        if verschil[n] > 0:
            bedrag = min(verschil[n], contant / (1 + KOSTEN))
            stukken[n] += bedrag / prijzen[n]
            contant -= bedrag * (1 + KOSTEN)
    return {**kas, "contant": contant, "stukken": stukken, "gewichten": doel, "gekocht": True}


def drie_boeken(staat: Path) -> dict[str, list[dict]]:
    return {r: _lees(staat / f"kasboek-{r}.jsonl") for r in REGELS}


# ------------------------------------------------------------------ de run


def lees_prijzen(bron: Trading212 | None = None) -> tuple[datetime, dict[str, float]] | None:
    """De ``currentPrice`` van de vier ETC's, in euro. ``None`` als er één ontbreekt: dan telt de dag nog niet."""
    bron = bron or Trading212()
    antwoord, binnen = bron._json("https://demo.trading212.com/api/v0/equity/positions")
    posities = antwoord.get("items") if isinstance(antwoord, dict) else antwoord
    per_ticker = {}
    for p in posities if isinstance(posities, list) else []:
        i = p.get("instrument") if isinstance(p.get("instrument"), dict) else {}
        per_ticker[i.get("ticker") or p.get("ticker")] = (p, i)
    prijzen = {}
    for naam, (ticker, isin, _) in METALEN.items():
        if ticker not in per_ticker:
            return None
        p, i = per_ticker[ticker]
        if i.get("currency") != "EUR" or i.get("isin") not in (None, isin):
            return None
        koers = float(p.get("currentPrice") or 0)
        if not koers > 0 or math.isinf(koers):
            return None
        prijzen[naam] = koers
    return binnen, prijzen


def beurs_open(dag: date) -> bool:
    """Zijn Euronext Amsterdam (goud, zilver) en Xetra (platina, palladium) allebei open?

    Beide sluiten op dezelfde feestdagen als TARGET; Xetra ook op 24 en 31 december.
    """
    return laders.is_target_werkdag(dag) and (dag.month, dag.day) not in {(12, 24), (12, 31)}


def draai(data: str | Path, staat: str | Path, nu: datetime, prijzen: dict[str, float] | None) -> dict:
    """Eén run: de dagkoersen, de beslissing van de maand, de waarde van de dag. Geeft een korte melding terug."""
    staat = Path(staat)
    dag = nu.date()
    if dag < EERSTE_DAG:
        return {"melding": "nog niet begonnen"}
    if not beurs_open(dag):  # een oude slotkoers op een feestdag is geen nieuwe koers: beslissen en handelen wacht
        return {"melding": "geen handelsdag"}
    if prijzen is None:
        return {"melding": "geen volledige koers", "open": True}
    koersboek = staat / "koersen.jsonl"
    koersen = _lees(koersboek)
    if any(k["dag"] == dag.isoformat() for k in koersen):
        return {"melding": "vandaag al vastgelegd"}
    if koersen and koersen[-1]["prijzen"] == prijzen:
        return {"melding": "geen nieuwe koers (beurs dicht of niets bewogen): de dag telt niet"}
    _voeg_toe(koersboek, {"dag": dag.isoformat(), "tijd": tijd_naar_tekst(nu), "prijzen": prijzen})
    koersen = _lees(koersboek)
    maand = dag.strftime("%Y-%m")
    verwerkt = {}
    for regel in REGELS:
        if regel in LATER and dag < LATER[regel]:
            verwerkt[regel] = False
            continue
        pad = staat / f"kasboek-{regel}.jsonl"
        boek = _lees(pad)
        kas = boek[-1]["kas"] if boek else nieuw_kasboek()
        besluit = None
        if not boek or boek[-1]["maand"] != maand:
            if regel in ("P1", "P3", "P4", "P5", "P6", "P7", "P8"):
                nav = nav_reeksen(data)
                rend = rendementen_in_euro(in_euro(data, nav), koersen[:-1]) if regel in LATER else rendementen_uit(nav, koersen[:-1])
                doel = {"P1": gewichten_p1, "P3": gewichten_p3, "P4": gewichten_p4, "P5": gewichten_p5, "P6": gewichten_p6,
                        "P7": gewichten_p7, "P8": gewichten_p8}[regel](rend)
            else:
                doel = gewichten_p2()
            if regel == "mandje":
                if not kas["gekocht"]:
                    kas = herschik(kas, prijzen, doel)
            else:
                kas = herschik(kas, prijzen, doel)
            besluit = doel
        _voeg_toe(pad, {"dag": dag.isoformat(), "maand": maand, "tijd": tijd_naar_tekst(nu), "besluit": besluit,
                        "kas": kas, "waarde": waarde(kas, prijzen)})
        verwerkt[regel] = besluit is not None
    return {"melding": "klaar", "nieuw_besluit": verwerkt}


# ------------------------------------------------------------------ meten


def grootste_val(waarden: list[float]) -> float:
    top, ergste = -math.inf, 0.0
    for w in waarden:
        top = max(top, w)
        ergste = max(ergste, 1.0 - w / top)
    return ergste


def meet(staat: str | Path, tot: date | None = None) -> dict:
    boeken = drie_boeken(Path(staat))
    uit = {}
    for regel, boek in boeken.items():
        rijen = [r for r in boek if tot is None or date.fromisoformat(r["dag"]) <= tot]
        if rijen:
            w = [r["waarde"] for r in rijen]
            uit[regel] = {"dagen": len(w), "rendement": w[-1] / START_EURO - 1.0, "diepste_val": grootste_val([START_EURO] + w)}
    mandje = uit.get("mandje")
    for regel in TE_BEOORDELEN:
        r = uit.get(regel)
        m = mandje
        if regel in LATER and r and mandje:  # P5 tot en met P8 beginnen later: het mandje telt vanaf hun eerste dag
            eerste = next((x["dag"] for x in boeken[regel] if tot is None or date.fromisoformat(x["dag"]) <= tot), None)
            mrijen = [x for x in boeken["mandje"] if x["dag"] >= eerste and (tot is None or date.fromisoformat(x["dag"]) <= tot)] if eerste else []
            if mrijen:
                # ook het mandje betaalt zijn aankoop, net als de regel en net als in de zeef
                w = [x["waarde"] / mrijen[0]["waarde"] * START_EURO / (1 + KOSTEN) for x in mrijen]
                m = {"dagen": len(w), "rendement": w[-1] / START_EURO - 1.0, "diepste_val": grootste_val([START_EURO] + w)}
        if r and m:
            vast = m["rendement"]
            deel = 1.0 if regel in LATER else 0.75  # P5 tot en met P8 meten met de lat van 17 december 2026: rendement minstens als het mandje
            nodig = deel * vast if vast > 0 else vast
            r["rustig"] = bool(
                m["diepste_val"] > 0 and r["rendement"] >= nodig and r["diepste_val"] <= VAL_DEEL.get(regel, 0.75) * m["diepste_val"]
            )
            r["oordeel"] = "geen oordeel (mandje had geen positief rendement)" if vast <= 0 else ("rustig" if r["rustig"] else "niet rustig")
    return uit


def _hoofd(argv: list[str]) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("opdracht", choices=("run", "meet"))
    p.add_argument("--data", default="/mnt/project-files/halal-ebt/")
    p.add_argument("--staat", default="/mnt/project-files/halal-ebt/papier/")
    a = p.parse_args(argv)
    if a.opdracht == "meet":
        for regel, cijfers in meet(a.staat).items():
            print(regel, json.dumps(cijfers, ensure_ascii=False))
        return 0
    meting = lees_prijzen()
    nu = meting[0] if meting else datetime.now(UTC)
    uitkomst = draai(a.data, a.staat, nu, meting[1] if meting else None)
    print(json.dumps(uitkomst, ensure_ascii=False))
    problemen = [m for r in REGELS for m in controleer_ketting(Path(a.staat) / f"kasboek-{r}.jsonl")]
    for m in problemen:
        print(m)
    return 1 if uitkomst.get("open") else (2 if problemen else 0)


if __name__ == "__main__":
    sys.exit(_hoofd(sys.argv[1:]))
