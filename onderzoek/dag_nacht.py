"""Meet hoeveel van het rendement van goud en zilver (in euro) overdag en hoeveel 's nachts valt.

Overdag = beursuren van de ETC's op Euronext Amsterdam, 09:00 tot 17:30 Amsterdamse tijd; met uurkaarsen benaderd als
van de opening van het uur 09:00 tot de opening van het uur 17:00 plus de helft van dat uur (gemiddelde van open en
slot van het uur 17:00). 's Nachts = van dat punt tot 09:00 de volgende handelsdag (weekend inbegrepen). Prijs =
midden van bied en laat, in euro (gedeeld door EUR/USD van hetzelfde uur). Ook: gemiddeld rendement per uur van de dag.

Alleen beschrijvend; geen regel, geen kosten. Alleen de ontwikkelperiode wordt gelezen (kluis dicht).

    python onderzoek/dag_nacht.py DATAMAP VAN TOT        # bijv. 2012-01-01 2022-12-31
"""
from __future__ import annotations

import csv
import math
import sys
from datetime import date, datetime
from zoneinfo import ZoneInfo

AMS = ZoneInfo("Europe/Amsterdam")


def lees_mid(pad: str, van: date, tot: date) -> dict[datetime, tuple[float, float]]:
    uit = {}
    with open(pad) as f:
        for r in csv.DictReader(f):
            t = datetime.fromisoformat(r["tijd_utc"].replace("Z", "+00:00"))
            if not (van <= t.date() <= tot):
                continue
            heeft_laat = r["laat_open"] != ""
            if float(r["bied_volume"]) == 0 and (not heeft_laat or float(r["laat_volume"]) == 0):
                continue  # vlakke kaars: geen handel
            if heeft_laat:
                o = (float(r["bied_open"]) + float(r["laat_open"])) / 2
                c = (float(r["bied_slot"]) + float(r["laat_slot"])) / 2
            else:  # alleen bied: het verschil met het midden valt weg in rendementen
                o, c = float(r["bied_open"]), float(r["bied_slot"])
            uit[t] = (o, c)
    return uit


def samenvatting(naam: str, xs: list[float]) -> str:
    n = len(xs)
    gem = sum(xs) / n
    sd = math.sqrt(sum((x - gem) ** 2 for x in xs) / (n - 1))
    tot = math.exp(sum(xs)) - 1
    return (f"{naam:7s} n={n:5d}  gemiddeld {gem * 1e4:+6.2f} bp  t={gem / sd * math.sqrt(n):+5.2f}  "
            f"opgeteld {sum(xs) * 100:+7.1f} log-%  samengesteld {tot * 100:+7.1f}%")


def main(map_: str, van_s: str, tot_s: str) -> None:
    van, tot = date.fromisoformat(van_s), date.fromisoformat(tot_s)
    import os
    eur = lees_mid(f"{map_}/EURUSD_uur.csv", van, tot) if os.path.exists(f"{map_}/EURUSD_uur.csv") else None
    munt = "euro" if eur else "dollar"
    for sym, naam in (("XAUUSD", "goud"), ("XAGUSD", "zilver")):
        if not os.path.exists(f"{map_}/{sym}_uur.csv"):
            continue
        ruw = lees_mid(f"{map_}/{sym}_uur.csv", van, tot)
        if eur:
            prijs = {t: (o / eur[t][0], c / eur[t][1]) for t, (o, c) in ruw.items() if t in eur}
        else:  # nog geen EUR/USD per uur: in dollar
            prijs = ruw
        per_dag: dict[date, dict[int, tuple[float, float]]] = {}
        for t, oc in prijs.items():
            lt = t.astimezone(AMS)
            per_dag.setdefault(lt.date(), {})[lt.hour] = oc
        dagen = sorted(d for d, u in per_dag.items() if d.weekday() < 5 and 9 in u and 17 in u)
        dag, nacht = [], []
        vorige_slot = None
        for d in dagen:
            u = per_dag[d]
            open9 = u[9][0]
            slot = (u[17][0] + u[17][1]) / 2
            if vorige_slot is not None:
                nacht.append(math.log(open9 / vorige_slot))
            dag.append(math.log(slot / open9))
            vorige_slot = slot
        uur: dict[int, list[float]] = {}
        for t, (o, c) in prijs.items():
            uur.setdefault(t.astimezone(AMS).hour, []).append(math.log(c / o))
        print(f"== {naam} ({munt}), {van} tot {tot}")
        print(samenvatting("overdag", dag))
        print(samenvatting("nacht", nacht))
        print(samenvatting("samen", dag[1:] + nacht))
        print("  per uur (Amsterdamse tijd, begin van het uur): gemiddeld bp, t")
        for h in sorted(uur):
            xs = uur[h]
            g = sum(xs) / len(xs)
            sd = math.sqrt(sum((x - g) ** 2 for x in xs) / (len(xs) - 1))
            print(f"    {h:02d}:00  {g * 1e4:+5.2f}  t={g / sd * math.sqrt(len(xs)):+5.2f}  n={len(xs)}")
        print()


if __name__ == "__main__":
    main(*sys.argv[1:4])
