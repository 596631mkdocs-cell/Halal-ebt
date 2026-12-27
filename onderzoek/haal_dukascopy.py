"""Haalt uurkaarsen (bied en laat) van Dukascopy op voor goud, zilver en EUR/USD, traag en hervatbaar.

Dukascopy geeft per maand één bestand met uurkaarsen:
    https://datafeed.dukascopy.com/datafeed/{SYMBOOL}/{JAAR}/{MAAND-1:02d}/{BID|ASK}_candles_hour_1.bi5
(maand telt vanaf 00). Het bestand is LZMA-gecomprimeerd; elk record is 24 bytes: int32 seconden vanaf het begin van
de maand, int32 open, slot, laag, hoog (gedeeld door de schaal van het symbool) en float32 volume.

De site remt af (429). Dit script wacht tussen aanvragen, wacht steeds langer bij 429 en slaat bestanden over die al
binnen zijn, zodat het na een onderbreking gewoon opnieuw kan. Ruwe bestanden blijven bewaard; omzetten naar csv doet
``zet_om``. Er wordt geen koers bekeken of beoordeeld: alleen opgehaald en omgezet.

    python onderzoek/haal_dukascopy.py haal DOELMAP [VAN_JAAR TOT_JAAR [SYMBOLEN [ZIJDEN]]]
    (bijv. ... 2011 2022 XAUUSD,XAGUSD BID; pauze via DUKA_PAUZE, standaard 30 s)
    python onderzoek/haal_dukascopy.py zet_om DOELMAP
"""
from __future__ import annotations

import csv
import lzma
import os
import struct
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

SYMBOLEN = {"XAUUSD": 1000.0, "XAGUSD": 1000.0, "EURUSD": 100000.0}
ZIJDEN = ("BID", "ASK")
BASIS = "https://datafeed.dukascopy.com/datafeed"
PAUZE = float(os.environ.get("DUKA_PAUZE", "30"))  # seconden tussen aanvragen; de site remt sterk af


def url(symbool: str, jaar: int, maand: int, zijde: str) -> str:
    return f"{BASIS}/{symbool}/{jaar}/{maand - 1:02d}/{zijde}_candles_hour_1.bi5"


def pad(doel: str, symbool: str, jaar: int, maand: int, zijde: str) -> str:
    return os.path.join(doel, "ruw", symbool, f"{jaar}-{maand:02d}-{zijde}.bi5")


def haal_een(u: str, bestemming: str) -> str:
    wacht = 60.0
    for _ in range(40):  # de site sluit soms uren; blijf traag proberen
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r:
                data = r.read()
            os.makedirs(os.path.dirname(bestemming), exist_ok=True)
            with open(bestemming + ".tmp", "wb") as f:
                f.write(data)
            os.replace(bestemming + ".tmp", bestemming)
            return "ok"
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return "404"
            if e.code != 429 and e.code < 500:
                return f"fout {e.code}"
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError):
            pass
        time.sleep(wacht)
        wacht = min(wacht * 2, 1800.0)
    return "opgegeven"


def haal(doel: str, van: int, tot: int, symbolen=tuple(SYMBOLEN), zijden=ZIJDEN) -> None:
    nu = datetime.now(timezone.utc)
    taken = [(s, j, m, z) for z in zijden for s in symbolen for j in range(van, tot + 1) for m in range(1, 13)
             if (j, m) < (nu.year, nu.month)]
    log = open(os.path.join(doel, "haal.log"), "a")
    for i, (s, j, m, z) in enumerate(taken):
        best = pad(doel, s, j, m, z)
        if os.path.exists(best):
            continue
        uitkomst = haal_een(url(s, j, m, z), best)
        print(f"{datetime.now(timezone.utc):%H:%M:%S} {i + 1}/{len(taken)} {s} {j}-{m:02d} {z} {uitkomst}", file=log, flush=True)
        if uitkomst == "opgegeven":
            print("gestopt: de site blijft weigeren", file=log, flush=True)
            sys.exit(2)
        time.sleep(PAUZE)
    print("klaar", file=log, flush=True)


def lees(bestand: str, schaal: float, jaar: int, maand: int) -> list[tuple]:
    with open(bestand, "rb") as f:
        ruw = f.read()
    if not ruw:
        return []
    data = lzma.decompress(ruw)
    begin = datetime(jaar, maand, 1, tzinfo=timezone.utc)
    uit = []
    for k in range(0, len(data) - len(data) % 24, 24):
        t, o, c, lo, hi, vol = struct.unpack(">5if", data[k:k + 24])
        uit.append((begin + timedelta(seconds=t), o / schaal, hi / schaal, lo / schaal, c / schaal, vol))
    return uit


def zet_om(doel: str) -> None:
    for s, schaal in SYMBOLEN.items():
        rijen: dict[datetime, dict] = {}
        map_ = os.path.join(doel, "ruw", s)
        if not os.path.isdir(map_):
            continue
        for naam in sorted(os.listdir(map_)):
            if not naam.endswith(".bi5"):
                continue
            jm, zijde = naam[:-4].rsplit("-", 1)
            jaar, maand = map(int, jm.split("-"))
            for t, o, hi, lo, c, vol in lees(os.path.join(map_, naam), schaal, jaar, maand):
                r = rijen.setdefault(t, {})
                r[zijde] = (o, hi, lo, c, vol)
        with open(os.path.join(doel, f"{s}_uur.csv"), "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["tijd_utc", "bied_open", "bied_hoog", "bied_laag", "bied_slot", "bied_volume",
                        "laat_open", "laat_hoog", "laat_laag", "laat_slot", "laat_volume"])
            for t in sorted(rijen):
                b, a = rijen[t].get("BID"), rijen[t].get("ASK")
                if b is None:
                    continue
                if a is None:  # alleen biedkoersen opgehaald: laat-kolommen leeg
                    a = ("",) * 5
                w.writerow([t.strftime("%Y-%m-%dT%H:%M:%SZ"), *b, *a])


if __name__ == "__main__":
    if sys.argv[1] == "haal":
        doel = sys.argv[2]
        os.makedirs(doel, exist_ok=True)
        van, tot = (int(sys.argv[3]), int(sys.argv[4])) if len(sys.argv) > 4 else (2011, datetime.now().year)
        symbolen = tuple(sys.argv[5].split(",")) if len(sys.argv) > 5 else tuple(SYMBOLEN)
        zijden = tuple(sys.argv[6].split(",")) if len(sys.argv) > 6 else ZIJDEN
        haal(doel, van, tot, symbolen, zijden)
    else:
        zet_om(sys.argv[2])
