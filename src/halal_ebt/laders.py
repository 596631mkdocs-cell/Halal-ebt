"""Laders: van ruwe bestanden naar ``Koers`` en ``Waarneming``, met het juiste moment van bekend worden.

Ruwe data staat buiten de repository, in ``data/`` (zie ``.gitignore``). Ophalen kan met::

    python -m halal_ebt.laders haal data

Dat haalt:

* uit het OHLCVT-archief van Kraken alleen de dagkaarsen van bitcoin en ether in euro
  (``XBTEUR_1440.csv`` en ``ETHEUR_1440.csv``), zonder het hele archief van ongeveer 10 GB
  binnen te halen: de zip wordt met deelaanvragen gelezen en elk bestand wordt tegen de
  CRC in de zip gecontroleerd;
* de recente dagkaarsen uit de openbare API van Kraken (de laatste 720 dagen);
* reeksen van de ECB (wisselkoers en korte rente) als CSV.

Hoe de tijd wordt gezet:

* Kraken: het tijdstempel is het begin van de kaars (00:00 UTC). De kaars is af en dus
  bekend op het begin plus één dag. Dat wordt ``Koers.tijd``; het begin wordt ``opent``.
  De laatste kaars van de API is nog niet af en valt weg.
* WisdomTree: de export van de intrinsieke waarde (NAV) per stuk, in dollar, met de hand
  gedownload van de productpagina (de site weigert automatische aanvragen). De NAV van
  dag d rust op de LBMA-prijs van die middag in Londen en is na de handelsdag bekend.
  Bekend op: dag d 22:00 UTC. Omgerekend naar euro met de ECB-koers van dezelfde dag, of
  anders de laatste die toen al bekend was. Uitvoering tegen de volgende NAV
  (``uitvoerprijs="slot"``), want de bron heeft geen openingskoers. De lopende kosten van
  de ETC zitten al in de NAV.
* ECB-wisselkoers: de referentiekoers van 14:15 CET wordt rond 16:00 CET gepubliceerd.
  Bekend op: die dag 16:00 UTC, na de publicatie in winter- en zomertijd.
* ECB-rente van de depositofaciliteit: het besluit wordt weken vóór de ingangsdatum
  aangekondigd. Bekend op: de ingangsdag 00:00 UTC.
* €STR en EONIA: gepubliceerd op de volgende TARGET-werkdag rond 08:00 CET.
  Bekend op: die werkdag 09:00 UTC.

De ECB-API geeft de laatste stand van een reeks, geen eerdere versies. Een herziening
van vóór het ophalen is dus niet te zien; voor deze reeksen komt dat zelden voor.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import sys
import urllib.request
import zipfile
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Iterable

from .kern import UTC, Koers, Waarneming

DAG = timedelta(days=1)

KRAKEN_ARCHIEF = "https://assets.kraken.com/marketing/institutions/"
KRAKEN_DELEN = tuple(f"Kraken_OHLCVT_Full.zip.part{i:02d}" for i in range(5))
KRAKEN_API = "https://api.kraken.com/0/public/OHLC"
ECB_API = "https://data-api.ecb.europa.eu/service/data/"

# Instrumentnaam in de toets -> paar bij Kraken.
KRAKEN_PAREN = {"bitcoin": "XBTEUR", "ether": "ETHEUR"}

# Reeksnaam -> sleutel bij de ECB en de regel voor het moment van bekend worden.
ECB_REEKSEN = {
    "eurusd": ("EXR/D.USD.EUR.SP00.A", "wisselkoers"),
    "depositorente": ("FM/D.U2.EUR.4F.KR.DFR.LEV", "aangekondigd"),
    "estr": ("EST/B.EU000A2X2A25.WT", "volgende_werkdag"),
    "eonia": ("EON/D.EONIA_TO.RATE", "volgende_werkdag"),
}

_KOP = {"User-Agent": "koersen-lader/0.1"}  # een algemene naam: niets over het project


# ------------------------------------------------------------------- Kraken lezen


def _kraken_koers(instrument: str, begin: int, o, h, l, c) -> Koers:
    opent = datetime.fromtimestamp(begin, UTC)
    return Koers(instrument, opent + DAG, float(c), open=float(o), opent=opent, hoog=float(h), laag=float(l))


def kraken_archief(pad: str | Path, instrument: str) -> list[Koers]:
    """Dagkaarsen uit een bestand van het archief: tijdstempel, open, high, low, close, volume, trades."""
    koersen = []
    with open(pad, newline="") as bestand:
        for rij in csv.reader(bestand):
            if not rij:
                continue
            begin = int(float(rij[0]))
            if begin % 86400:
                raise ValueError(f"{pad}: kaars begint niet op 00:00 UTC ({begin})")
            koersen.append(_kraken_koers(instrument, begin, *rij[1:5]))
    return _controleer_volgorde(koersen, str(pad))


def kraken_api(pad: str | Path, instrument: str) -> list[Koers]:
    """Dagkaarsen uit een antwoord van de OHLC-API. De laatste, onafgesloten kaars valt weg."""
    return kraken_kaarsen(json.loads(Path(pad).read_text()), instrument, str(pad))


def kraken_kaarsen(antwoord: dict, instrument: str, bron: str = "de API van Kraken") -> list[Koers]:
    """De afgesloten dagkaarsen uit een antwoord van de OHLC-API, oud naar nieuw."""
    if antwoord.get("error"):
        raise ValueError(f"{bron}: Kraken gaf een fout: {antwoord['error']}")
    resultaat = antwoord["result"]
    rijen = next(waarde for sleutel, waarde in resultaat.items() if sleutel != "last")
    # ``last`` is het begin van de laatste kaars die vastligt. De laatste rij is de lopende
    # kaars en valt altijd weg, ook als ``last`` iets anders zou zeggen.
    laatste_af = int(resultaat["last"])
    koersen = []
    for rij in rijen[:-1]:
        if int(rij[0]) > laatste_af:
            continue
        if int(rij[0]) % 86400:
            raise ValueError(f"{bron}: kaars begint niet op 00:00 UTC ({rij[0]})")
        koersen.append(_kraken_koers(instrument, int(rij[0]), *rij[1:5]))
    return _controleer_volgorde(koersen, bron)


def voeg_samen(archief: list[Koers], recent: list[Koers]) -> list[Koers]:
    """Het archief, aangevuld met de recente kaarsen van na het archief."""
    if not archief:
        return list(recent)
    eind = archief[-1].tijd
    return _controleer_volgorde(list(archief) + [k for k in recent if k.tijd > eind], "samengevoegd")


def _controleer_volgorde(koersen: list[Koers], bron: str) -> list[Koers]:
    for vorige, volgende in zip(koersen, koersen[1:]):
        if not vorige.tijd < volgende.tijd:
            raise ValueError(f"{bron}: tijden lopen niet op bij {volgende.tijd}")
    return koersen


def kraken_dagkoersen(map_: str | Path, instrumenten: Iterable[str] = ("bitcoin", "ether")) -> list[Koers]:
    """Alle dagkaarsen uit ``map_/kraken``: het archief plus de API, voor de gevraagde instrumenten."""
    map_ = Path(map_) / "kraken"
    koersen = []
    for instrument in instrumenten:
        paar = KRAKEN_PAREN[instrument]
        archief = kraken_archief(map_ / f"{paar}_1440.csv", instrument)
        api = map_ / f"api_{paar}_1440.json"
        koersen += voeg_samen(archief, kraken_api(api, instrument) if api.exists() else [])
    return koersen


# ---------------------------------------------------------------------- ECB lezen


def _pasen(jaar: int) -> date:
    a, b, c = jaar % 19, jaar // 100, jaar % 100
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    maand, dag = divmod(h + l - 7 * m + 114, 31)
    return date(jaar, maand, dag + 1)


def is_target_werkdag(dag: date) -> bool:
    """TARGET2 is dicht in het weekend, op 1 januari, Goede Vrijdag, Paasmaandag, 1 mei en 25 en 26 december."""
    if dag.weekday() >= 5 or (dag.month, dag.day) in {(1, 1), (5, 1), (12, 25), (12, 26)}:
        return False
    pasen = _pasen(dag.year)
    return dag not in {pasen - timedelta(days=2), pasen + timedelta(days=1)}


def bekend_op(periode: date, regel: str) -> datetime:
    middernacht = datetime(periode.year, periode.month, periode.day, tzinfo=UTC)
    if regel == "wisselkoers":
        return middernacht + timedelta(hours=16)
    if regel == "aangekondigd":
        return middernacht
    if regel == "volgende_werkdag":
        dag = periode + DAG
        while not is_target_werkdag(dag):
            dag += DAG
        return datetime(dag.year, dag.month, dag.day, 9, tzinfo=UTC)
    raise ValueError(f"onbekende regel {regel!r}")


def ecb_reeks(pad: str | Path, reeks: str) -> list[Waarneming]:
    """Een reeks uit een CSV van de ECB-API (``format=csvdata``)."""
    regel = ECB_REEKSEN[reeks][1]
    waarnemingen = []
    with open(pad, newline="", encoding="utf-8") as bestand:
        for rij in csv.DictReader(bestand):
            if not rij.get("OBS_VALUE"):
                continue
            periode = date.fromisoformat(rij["TIME_PERIOD"])
            waarnemingen.append(Waarneming(reeks, periode.isoformat(), float(rij["OBS_VALUE"]), bekend_op(periode, regel)))
    return waarnemingen


# ------------------------------------------------------------------ WisdomTree lezen

WISDOMTREE_UUR = 22  # UTC: na de LBMA-prijs van de middag en na de ECB-koers van 16:00 CET


def _xlsx_rijen(pad: str | Path) -> list[list]:
    """De niet-lege cellen per rij van het eerste werkblad, met alleen wat bij Python zit."""
    import xml.etree.ElementTree as ET

    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    with zipfile.ZipFile(pad) as zip_:
        teksten = []
        if "xl/sharedStrings.xml" in zip_.namelist():
            for si in ET.fromstring(zip_.read("xl/sharedStrings.xml")).findall("m:si", ns):
                teksten.append("".join(t.text or "" for t in si.iter(f"{{{ns['m']}}}t")))
        blad = ET.fromstring(zip_.read("xl/worksheets/sheet1.xml"))
    rijen = []
    for rij in blad.iter(f"{{{ns['m']}}}row"):
        cellen = []
        for cel in rij.findall("m:c", ns):
            soort, v = cel.get("t"), cel.find("m:v", ns)
            if soort == "inlineStr":
                cellen.append("".join(t.text or "" for t in cel.iter(f"{{{ns['m']}}}t")))
            elif v is not None and v.text is not None:
                cellen.append(teksten[int(v.text)] if soort == "s" else v.text if soort == "str" else float(v.text))
        if cellen:
            rijen.append(cellen)
    return rijen


def wisdomtree_nav(pad: str | Path) -> tuple[str | None, list[tuple[date, float]]]:
    """De productnaam en de reeks (datum, NAV in dollar) uit een export van WisdomTree."""
    naam, reeks, in_tabel = None, [], False
    for cellen in _xlsx_rijen(pad):
        if in_tabel:
            if not isinstance(cellen[0], str):
                raise ValueError(f"{pad}: datum als getal ({cellen[0]!r}); verwacht tekst als 2007-04-20")
            reeks.append((date.fromisoformat(cellen[0][:10]), float(cellen[1])))
        elif cellen[:2] == ["Date", "NAV"]:
            in_tabel = True
        elif isinstance(cellen[0], str) and cellen[0].startswith("WisdomTree "):
            naam = cellen[0]
    if not reeks:
        raise ValueError(f"{pad}: geen tabel met Date en NAV gevonden")
    for (vorige, _), (volgende, _) in zip(reeks, reeks[1:]):
        if not vorige < volgende:
            raise ValueError(f"{pad}: datums lopen niet op bij {volgende}")
    return naam, reeks


def in_euro(instrument: str, nav: list[tuple[date, float]], eurusd: list[Waarneming]) -> list[Koers]:
    """NAV in dollar naar ``Koers`` in euro, met alleen een ECB-koers die op dat moment bekend was."""
    koersen_eurusd = sorted(eurusd, key=lambda w: w.bekend_op)
    koersen, j, laatste = [], 0, None
    for dag, waarde in nav:
        tijd = datetime(dag.year, dag.month, dag.day, WISDOMTREE_UUR, tzinfo=UTC)
        while j < len(koersen_eurusd) and koersen_eurusd[j].bekend_op <= tijd:
            laatste = koersen_eurusd[j]
            j += 1
        if laatste is None:
            continue  # nog geen wisselkoers bekend
        koersen.append(Koers(instrument, tijd, waarde / laatste.waarde))
    return koersen


WISDOMTREE_BESTANDEN = {
    "goud": "physical-gold-JE00B1VS3770.xlsx",
    "zilver": "physical-silver-JE00B1VS3333.xlsx",
}


# De groep voor eis 1 van H1: 17 grondstoffen van WisdomTree (Classic, synthetisch; alleen
# als bewijs, nooit om te handelen). Bestanden in ``map_/wisdomtree/groep/<naam>.xlsx``.
WISDOMTREE_GROEP = {
    "aluminium": "WisdomTree Aluminium",
    "koper": "WisdomTree Copper",
    "nikkel": "WisdomTree Nickel",
    "zink": "WisdomTree Zinc",
    "aardgas": "WisdomTree Natural Gas",
    "wti-olie": "WisdomTree WTI Crude Oil",
    "benzine": "WisdomTree Gasoline",
    "stookolie": "WisdomTree Heating Oil",
    "tarwe": "WisdomTree Wheat",
    "mais": "WisdomTree Corn",
    "sojabonen": "WisdomTree Soybeans",
    "sojaolie": "WisdomTree Soybean Oil",
    "suiker": "WisdomTree Sugar",
    "katoen": "WisdomTree Cotton",
    "koffie": "WisdomTree Coffee",
    "rundvee": "WisdomTree Live Cattle",
    "varkens": "WisdomTree Lean Hogs",
}


def wisdomtree_groep(map_: str | Path, namen: Iterable[str] = tuple(WISDOMTREE_GROEP)) -> list[Koers]:
    """De groep in euro. Weigert een bestand waarin een ander product staat dan de naam zegt."""
    map_ = Path(map_)
    eurusd = ecb_reeks(map_ / "ecb" / "eurusd.csv", "eurusd")
    koersen = []
    for naam in namen:
        product, nav = wisdomtree_nav(map_ / "wisdomtree" / "groep" / f"{naam}.xlsx")
        if product != WISDOMTREE_GROEP[naam]:
            raise ValueError(f"{naam}.xlsx bevat {product!r}, verwacht {WISDOMTREE_GROEP[naam]!r}")
        koersen += in_euro(naam, nav, eurusd)
    return koersen


def wisdomtree_dagkoersen(map_: str | Path, instrumenten: Iterable[str] = ("goud", "zilver")) -> list[Koers]:
    """Goud en zilver in euro uit ``map_/wisdomtree``, omgerekend met ``map_/ecb/eurusd.csv``."""
    map_ = Path(map_)
    eurusd = ecb_reeks(map_ / "ecb" / "eurusd.csv", "eurusd")
    koersen = []
    for instrument in instrumenten:
        _, nav = wisdomtree_nav(map_ / "wisdomtree" / WISDOMTREE_BESTANDEN[instrument])
        koersen += in_euro(instrument, nav, eurusd)
    return koersen


# ---------------------------------------------------------------------- ophalen


def _haal(url: str, bereik: tuple[int, int] | None = None) -> bytes:
    kop = dict(_KOP)
    if bereik:
        kop["Range"] = f"bytes={bereik[0]}-{bereik[1]}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=kop), timeout=120) as antwoord:
        data = antwoord.read()
    if bereik and len(data) != bereik[1] - bereik[0] + 1:
        raise IOError(f"{url}: deelaanvraag gaf {len(data)} bytes in plaats van {bereik[1] - bereik[0] + 1}")
    return data


class _ZipOpAfstand(io.RawIOBase):
    """Een zip die in delen op een server staat, gelezen met deelaanvragen alsof het één bestand is."""

    def __init__(self, urls: list[str]):
        self.urls, self.pos = urls, 0
        self.groottes = []
        for url in urls:
            kop = urllib.request.Request(url, method="HEAD", headers=_KOP)
            with urllib.request.urlopen(kop, timeout=60) as antwoord:
                self.groottes.append(int(antwoord.headers["Content-Length"]))
        self.totaal = sum(self.groottes)

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, positie, vanaf=0):
        self.pos = positie if vanaf == 0 else self.pos + positie if vanaf == 1 else self.totaal + positie
        return self.pos

    def readinto(self, buffer):
        gelezen = 0
        while gelezen < len(buffer) and self.pos < self.totaal:
            plek, deel = self.pos, 0
            while plek >= self.groottes[deel]:
                plek -= self.groottes[deel]
                deel += 1
            aantal = min(len(buffer) - gelezen, self.groottes[deel] - plek)
            data = _haal(self.urls[deel], (plek, plek + aantal - 1))
            buffer[gelezen : gelezen + len(data)] = data
            gelezen += len(data)
            self.pos += len(data)
        return gelezen


def haal_kraken_archief(doel: Path, paren: Iterable[str]) -> dict:
    """Haal de dagbestanden van ``paren`` en ``MANIFEST.json`` uit het volledige archief."""
    doel.mkdir(parents=True, exist_ok=True)
    zip_ = zipfile.ZipFile(io.BufferedReader(_ZipOpAfstand([KRAKEN_ARCHIEF + d for d in KRAKEN_DELEN]), 1 << 20))
    gewenst = {f"{paar}_1440.csv" for paar in paren} | {"MANIFEST.json"}
    verslag = {}
    for naam in zip_.namelist():
        if Path(naam).name in gewenst:
            data = zip_.read(naam)  # zipfile controleert de CRC
            (doel / Path(naam).name).write_bytes(data)
            verslag[naam] = {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    ontbreekt = gewenst - {Path(n).name for n in verslag}
    if ontbreekt:
        raise IOError(f"niet in het archief: {sorted(ontbreekt)}")
    return verslag


def haal(map_: str | Path) -> dict:
    map_ = Path(map_)
    verslag = {"opgehaald": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")}
    verslag["kraken_archief"] = haal_kraken_archief(map_ / "kraken", KRAKEN_PAREN.values())
    for paar in KRAKEN_PAREN.values():
        data = _haal(f"{KRAKEN_API}?pair={paar}&interval=1440")
        (map_ / "kraken" / f"api_{paar}_1440.json").write_bytes(data)
        verslag[f"kraken_api_{paar}"] = hashlib.sha256(data).hexdigest()
    (map_ / "ecb").mkdir(parents=True, exist_ok=True)
    for reeks, (sleutel, _) in ECB_REEKSEN.items():
        data = _haal(f"{ECB_API}{sleutel}?format=csvdata")
        (map_ / "ecb" / f"{reeks}.csv").write_bytes(data)
        verslag[f"ecb_{reeks}"] = hashlib.sha256(data).hexdigest()
    (map_ / "verslag.json").write_text(json.dumps(verslag, indent=2, sort_keys=True))
    return verslag


if __name__ == "__main__":
    if sys.argv[1:2] != ["haal"]:
        print("gebruik: python -m halal_ebt.laders haal [map, standaard data]")
        sys.exit(2)
    print(json.dumps(haal(sys.argv[2] if len(sys.argv) > 2 else "data"), indent=2, sort_keys=True))
