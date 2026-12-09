"""De koersbronnen van live op papier: Kraken voor de munten, de oefenrekening van Trading 212 voor de metalen.

Hier wordt alleen gelezen. Er gaat geen order uit, er wordt niets gewijzigd en er staat
geen sleutel in deze code: de openbare API van Kraken vraagt er geen, en voor Trading 212
zet de omgeving waarin de run draait de inlog zelf op de aanvraag. Deze module zet
daarom nooit een ``Authorization``-kop.

* Kraken, dagkaarsen: ``GET /0/public/OHLC?pair=..&interval=1440``. De laatste rij is de
  lopende kaars en valt weg; ``last`` is het begin van de laatste kaars die vastligt.
* Kraken, de koers van nu: ``GET /0/public/Ticker?pair=..``. Genomen wordt het midden
  van de beste bied- en laatprijs.
* Trading 212, de koers van nu: ``GET /equity/positions``. Per positie staat er een
  ``currentPrice`` in de valuta van het instrument, zonder tijdstempel. De rekening
  houdt daarom één stuk van elke ETC aan, alleen als koersbron.

Wat er misgaat bij het ophalen, wordt een ``BronFout``: dan is er op dat moment geen
koers. In een melding staat nooit een koers en nooit iets uit het antwoord zelf.

Nagaan of de bronnen te bereiken zijn vanaf de plek waar de run draait::

    python -m halal_ebt.gevoel.bronnen

Dat vraagt elke bron één keer en drukt per markt af of er een antwoord kwam, zonder koers.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime
from typing import Callable, Mapping, Sequence

from .. import laders
from ..kern import UTC, Koers

KRAKEN = "https://api.kraken.com/0/public/"
TRADING212 = "https://demo.trading212.com/api/v0/"
# De notering in euro op Euronext Amsterdam van de twee ETC's van WisdomTree, met hun ISIN.
TRADING212_TICKERS = {"goud": ("PHAUa_EQ", "JE00B1VS3770"), "zilver": ("PHAGa_EQ", "JE00B1VS3333")}
POGINGEN = 3  # zo vaak wordt een aanvraag gedaan voordat het zonder koers verder moet
PAUZE = 2.0  # seconden tussen twee pogingen
TUSSENPOOS = 1.2  # seconden tussen twee aanvragen bij dezelfde bron: Trading 212 staat er één per seconde toe
WACHTTIJD = 30.0  # seconden waarna een aanvraag wordt opgegeven

_KOP = {"User-Agent": "koersen-lezer/0.1", "Accept": "application/json"}  # een algemene naam: niets over het project


class BronFout(RuntimeError):
    """De bron gaf op dit moment geen bruikbare koers."""

    def __init__(self, reden: str, *, opnieuw: bool = False):
        super().__init__(reden)
        self.opnieuw = opnieuw  # een storing die bij een volgende poging over kan zijn


@dataclass(frozen=True)
class Meting:
    """De koers van nu van een paar markten, in euro."""

    tijd: datetime  # het moment waarop het antwoord binnen was
    prijzen: Mapping[str, float]
    problemen: Mapping[str, str]  # per markt zonder koers: waarom niet
    bron: Mapping[str, str]  # per markt met koers: waar hij vandaan komt


def _haal(url: str) -> bytes:
    """Eén aanvraag, alleen lezen. De inlog voor Trading 212 komt van de omgeving, niet van hier."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=_KOP), timeout=WACHTTIJD) as antwoord:
            return antwoord.read()
    except urllib.error.HTTPError as fout:
        # 429 en 5xx kunnen overgaan. Al het andere (ook een weigering van de omgeving) niet: niet opnieuw proberen.
        raise BronFout(f"de bron antwoordde met status {fout.code}", opnieuw=fout.code == 429 or fout.code >= 500) from None
    except (urllib.error.URLError, TimeoutError, OSError) as fout:
        raise BronFout(f"de bron was niet te bereiken ({type(fout).__name__})", opnieuw=True) from None


class _Bron:
    """Aanvragen bij één bron: met een tussenpoos, en met een paar pogingen als de storing over kan gaan."""

    def __init__(
        self,
        haal: Callable[[str], bytes] | None = None,
        *,
        klok: Callable[[], datetime] | None = None,
        slaap: Callable[[float], None] = time.sleep,
        tik: Callable[[], float] = time.monotonic,
    ):
        self._haal = haal if haal is not None else _haal
        self._klok = klok if klok is not None else (lambda: datetime.now(UTC))
        self._slaap = slaap
        self._tik = tik
        self._vorige: float | None = None

    def _json(self, url: str):
        """Het antwoord als JSON, en het moment waarop het binnen was."""
        laatste: BronFout | None = None
        for poging in range(POGINGEN):
            if poging:
                self._slaap(PAUZE)
            if self._vorige is not None:
                wacht = TUSSENPOOS - (self._tik() - self._vorige)
                if wacht > 0:
                    self._slaap(wacht)
            try:
                try:
                    ruw = self._haal(url)
                finally:
                    self._vorige = self._tik()
                binnen = self._klok()
                try:
                    return json.loads(ruw), binnen
                except ValueError:
                    raise BronFout("het antwoord van de bron is geen JSON", opnieuw=True) from None
            except BronFout as fout:
                laatste = fout
                if not fout.opnieuw:
                    break
        raise laatste  # type: ignore[misc]


def _prijs(waarde) -> float:
    """Een koers uit een antwoord: een positief, eindig getal. Anders een ``ValueError``."""
    getal = float(waarde)
    if not getal > 0 or getal != getal or getal == float("inf"):
        raise ValueError("geen positieve koers")
    return getal


class Kraken(_Bron):
    """De openbare API van Kraken, voor bitcoin en ether in euro."""

    def kaarsen(self, markt: str) -> list[Koers]:
        """De afgesloten dagkaarsen van deze markt, oud naar nieuw. Hooguit de laatste 720."""
        paar = laders.KRAKEN_PAREN[markt]
        antwoord, _ = self._json(f"{KRAKEN}OHLC?pair={paar}&interval=1440")
        try:
            return laders.kraken_kaarsen(antwoord, markt, "de API van Kraken")
        except (KeyError, TypeError, IndexError, StopIteration, AttributeError):
            raise BronFout(f"het antwoord van Kraken voor {markt} heeft niet de vorm van dagkaarsen") from None
        except ValueError as fout:
            # Een fout die Kraken zelf meldt, of een kaars die niet om middernacht begint. Geen koers in de melding.
            soort = "Kraken meldde een fout" if "gaf een fout" in str(fout) else "de dagkaarsen kloppen niet"
            raise BronFout(f"{soort} voor {markt}") from None

    def nu(self, markten: Sequence[str]) -> Meting:
        """Het midden van de beste bied- en laatprijs, per markt."""
        prijzen, problemen, bron, binnen = {}, {}, {}, self._klok()
        for markt in markten:
            paar = laders.KRAKEN_PAREN[markt]
            try:
                antwoord, binnen = self._json(f"{KRAKEN}Ticker?pair={paar}")
                if not isinstance(antwoord, dict) or antwoord.get("error"):
                    raise BronFout("Kraken meldde een fout")
                try:
                    (regel,) = antwoord["result"].values()  # precies één paar gevraagd
                    laat, bied = _prijs(regel["a"][0]), _prijs(regel["b"][0])
                except (KeyError, TypeError, IndexError, ValueError, AttributeError):
                    raise BronFout("het antwoord van Kraken heeft niet de vorm van een koers") from None
                if laat < bied:
                    raise BronFout("de laatprijs van Kraken ligt onder de biedprijs")
            except BronFout as fout:
                problemen[markt] = str(fout)
                continue
            prijzen[markt] = (laat + bied) / 2.0
            bron[markt] = f"kraken:{paar}:midden van bied en laat"
        return Meting(binnen, prijzen, problemen, bron)


class Trading212(_Bron):
    """De oefenrekening van Trading 212, voor goud en zilver in euro. Alleen de posities worden gelezen."""

    def nu(self, markten: Sequence[str]) -> Meting:
        """De ``currentPrice`` van de aangehouden ETC's, in één aanvraag voor alle markten."""
        try:
            antwoord, binnen = self._json(f"{TRADING212}equity/positions")
        except BronFout as fout:
            return Meting(self._klok(), {}, {markt: str(fout) for markt in markten}, {})
        posities = antwoord.get("items") if isinstance(antwoord, dict) else antwoord
        if not isinstance(posities, list):
            reden = "het antwoord van Trading 212 is geen lijst van posities"
            return Meting(binnen, {}, {markt: reden for markt in markten}, {})
        per_ticker = {}
        for positie in posities:
            if not isinstance(positie, dict):
                continue
            instrument = positie.get("instrument") if isinstance(positie.get("instrument"), dict) else {}
            ticker = instrument.get("ticker") or positie.get("ticker")
            if isinstance(ticker, str):
                per_ticker[ticker] = (positie, instrument)
        prijzen, problemen, bron = {}, {}, {}
        for markt in markten:
            ticker, isin = TRADING212_TICKERS[markt]
            if ticker not in per_ticker:
                problemen[markt] = f"de oefenrekening houdt geen positie in {ticker} aan"
                continue
            positie, instrument = per_ticker[ticker]
            if instrument.get("currency") != "EUR":
                problemen[markt] = f"{ticker} staat op de oefenrekening niet in euro"
            elif instrument.get("isin") not in (None, isin):
                problemen[markt] = f"{ticker} heeft op de oefenrekening een andere ISIN dan {isin}"
            else:
                try:
                    prijzen[markt] = _prijs(positie.get("currentPrice"))
                    bron[markt] = f"trading212:{ticker}:currentPrice"
                except (TypeError, ValueError):
                    problemen[markt] = f"de oefenrekening geeft geen koers voor {ticker}"
        return Meting(binnen, prijzen, problemen, bron)


class Bronnen:
    """De bronnen van de vier markten samen: de munten bij Kraken, de metalen bij Trading 212."""

    def __init__(self, kraken: Kraken | None = None, trading212: Trading212 | None = None):
        self.kraken = kraken if kraken is not None else Kraken()
        self.trading212 = trading212 if trading212 is not None else Trading212()

    def kaarsen(self, markt: str) -> list[Koers]:
        """De afgesloten dagkaarsen van een munt."""
        return self.kraken.kaarsen(markt)

    def nu(self, markten: Sequence[str]) -> Meting:
        """De koers van nu van deze markten. Munten en metalen niet door elkaar: elke groep heeft één bron."""
        munten = [markt for markt in markten if markt in laders.KRAKEN_PAREN]
        metalen = [markt for markt in markten if markt in TRADING212_TICKERS]
        if len(munten) + len(metalen) != len(markten) or (munten and metalen):
            raise ValueError("vraag de koers van nu per groep: alleen munten of alleen metalen")
        return self.kraken.nu(munten) if munten else self.trading212.nu(metalen)


def controleer(bronnen: Bronnen | None = None) -> tuple[bool, list[str]]:
    """Vraag elke bron één keer. Geeft terug of alles lukte, en per markt een regel zonder koers."""
    bronnen = Bronnen() if bronnen is None else bronnen
    goed, regels = True, []
    for munt in laders.KRAKEN_PAREN:
        try:
            kaarsen = bronnen.kaarsen(munt)
        except BronFout as fout:
            goed = False
            regels.append(f"Kraken, dagkaarsen van {munt}: NEE ({fout})")
            continue
        goed = goed and bool(kaarsen)
        laatste = f"de laatste sloot op {kaarsen[-1].tijd:%Y-%m-%d %H:%M} UTC" if kaarsen else "NEE (geen enkele kaars)"
        regels.append(f"Kraken, dagkaarsen van {munt}: {len(kaarsen)} afgesloten, {laatste}")
    for naam, markten in (("Kraken", list(laders.KRAKEN_PAREN)), ("Trading 212", list(TRADING212_TICKERS))):
        meting = bronnen.nu(markten)
        for markt in markten:
            if markt in meting.prijzen:
                regels.append(f"{naam}, koers van nu van {markt}: ja")
            else:
                goed = False
                regels.append(f"{naam}, koers van nu van {markt}: NEE ({meting.problemen.get(markt, 'geen antwoord')})")
    return goed, regels


if __name__ == "__main__":
    _goed, _regels = controleer()
    print("\n".join(_regels), flush=True)
    raise SystemExit(0 if _goed else 1)
