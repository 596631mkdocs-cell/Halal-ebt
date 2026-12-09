"""De commando's die de arena's van de handelaar op gevoel op echte koersen draaien.

Hier komen de echte data, het model en het logboek samen. De modules ``geheugen``,
``oefenen``, ``blind``, ``naspelen`` en ``generale`` rekenen alleen. Dit bestand leest de
koersbestanden, bewaakt wat er vooraf in het logboek moet staan en schrijft de uitslag
weg.

    python -m halal_ebt.gevoel.draai voorbereiding --data MAP
    python -m halal_ebt.gevoel.draai geheugentest --data MAP --uit MAP
    python -m halal_ebt.gevoel.draai oefenen --data MAP --uit MAP
    python -m halal_ebt.gevoel.draai generale --data MAP --uit MAP
    python -m halal_ebt.gevoel.draai blind --data MAP --uit MAP [--minuten N]
    python -m halal_ebt.gevoel.draai naspelen --data MAP --uit MAP --deelnemer A1 [--minuten N] [--narekenen]
    python -m halal_ebt.gevoel.draai live --data MAP --staat MAP [--naspelen MAP] [--deelnemer A1]
    python -m halal_ebt.gevoel.draai meet --data MAP --staat MAP [--naspelen MAP] --deelnemer A1 --tot JJJJ-MM-DD --ecb PAD
                                          [--zonder-lat]

``voorbereiding`` roept geen model aan. Ze rekent uit wat vóór de eerste meting het
logboek in gaat: de vingerafdruk van de data, de maandbeweging per markt en de
vingerafdruk van de getrokken stukken. ``oefenen`` en ``generale`` roepen ook geen model
aan: de handelaar speelt een oud jaar na met een nepmodel, en het verslag bevat alleen
aantallen en controles. De geheugentest, de blinde proef en het naspelen kosten echt
geld. Ze weigeren zolang de deelnemer niet in het logboek staat, of zolang de data een
andere is dan daar is vastgelegd: eerst opschrijven, dan meten.

Het naspelen draait per deelnemer één keer en is een kluistoets. Het begint pas als de
generale repetitie met haar uitslag en de inrichting in het logboek staan en de toets
daar is aangemeld. Het commando schrijft zelf niets in het logboek. Stopt een run vóór
het eind, dan gaat een volgende run verder met de antwoorden die er al liggen.

``live`` is de dagelijkse run van live op papier. Een geplande taak start hem een paar keer
per dag, en vaker draaien verandert niets. Hij draait voor elke deelnemer van wie de
inrichting, de uitkomst van het naspelen en de aanmelding van live in het logboek staan,
en slaat de anderen over. ``meet`` vraagt niets en legt niets vast: het speelt het stuk
live van één deelnemer opnieuw uit zijn boeken. Op een aangemelde meetdag komt de lat
erbij, samen met zijn naspelen. Met ``--zonder-lat`` is het een controle van de opstelling
zonder uitslag, op elke dag.

In wat hier wordt afgedrukt en weggeschreven staat van de jaren na de ontwikkelperiode
geen enkele koers. Het naspelen en live melden alleen aantallen, kosten en verschillen. De
antwoorden van het model staan alleen in het antwoordenboek; dat is er om verder te
kunnen na een afgebroken run en om na te rekenen, niet om te lezen.

Exitcodes: 0 klaar, 1 gestopt vóór het eind (later opnieuw draaien), 2 geweigerd, 3 netjes
gestopt op de tijdslimiet (meteen opnieuw draaien kan), 4 klaar maar een controle klopt
niet, of de bestanden van live horen niet bij elkaar, 5 live gestopt door een fout in de
opzet, 6 er draait al een run van live, 8 live is klaar maar er is een dag verloren gegaan
omdat een run niet of niet op tijd draaide.
"""

from __future__ import annotations

import argparse
import sys
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Callable, Iterable, Mapping, Sequence

from .. import laders
from ..kern import UTC, Koers, Vraag, vaste_json, vingerafdruk
from ..logboek import Logboek
from . import blind, geheugen, generale, live, markten, naspelen, oefenen
from .bronnen import Bronnen
from .deelnemers import A1, BLIND, DEELNEMERS, GEHEUGENTEST, MAX_UITVOER_GEHEUGENTEST, Deelnemer
from .dossier import OPDRACHT
from .kostenteller import Kostenteller
from .model import Antwoordenboek, Modelkamer, NepModel
from .samenvoegen import HERHALINGEN

ONDERWERP = "data van de geheugentest en de blinde proef"
ONDERWERP_GEHEUGENTEST = "uitslag van de geheugentest"  # per deelnemer, met het begin van zijn schone tijd
ONDERWERP_NASPELEN = "inrichting van het naspelen"  # per deelnemer: de eerste en de laatste dag en de data
STORING_OP_RIJ = 3  # zoveel vragen achter elkaar zonder antwoord van de API, en de run stopt
TEGELIJK = 4  # zoveel vragen van de blinde proef lopen naast elkaar
TIJD_OM = "de tijd voor deze run is om"  # zo begint de reden als een run op zijn tijdslimiet stopt
VOORTGANG = 200  # na zoveel vragen komt er een regel over de voortgang

Sloten = Mapping[str, Sequence[tuple[date, float]]]


class Geweigerd(RuntimeError):
    """De meting mag niet draaien: de vastlegging ontbreekt of de data is een andere."""


# ------------------------------------------------------------------------ de data


def _per_dag(koersen: Iterable[Koers], instrument: str) -> list[tuple[date, float]]:
    """Het dagslot per dag. Een kaars die om middernacht sluit, is van de dag ervoor."""
    per_dag: dict[date, float] = {}
    for koers in koersen:
        if koers.instrument == instrument:
            per_dag[(koers.tijd - timedelta(seconds=1)).date()] = koers.slot
    return sorted(per_dag.items())


def bestanden(map_: str | Path) -> list[str]:
    """De bestanden waar de vier reeksen uit komen, als pad binnen de datamap."""
    map_ = Path(map_)
    namen = [f"wisdomtree/{naam}" for naam in laders.WISDOMTREE_BESTANDEN.values()] + ["ecb/eurusd.csv"]
    for paar in (laders.KRAKEN_PAREN[munt] for munt in ("bitcoin", "ether")):
        namen.append(f"kraken/{paar}_1440.csv")
        if (map_ / "kraken" / f"api_{paar}_1440.json").exists():
            namen.append(f"kraken/api_{paar}_1440.json")
    return namen


def laad_euro(map_: str | Path) -> dict[str, list[tuple[date, float]]]:
    """De dagsloten in euro, zoals de handelaar ze in zijn dossier krijgt."""
    metalen, munten = laders.wisdomtree_dagkoersen(map_), laders.kraken_dagkoersen(map_)
    return {
        "goud": _per_dag(metalen, "goud"),
        "zilver": _per_dag(metalen, "zilver"),
        "bitcoin": _per_dag(munten, "bitcoin"),
        "ether": _per_dag(munten, "ether"),
    }


def laad_dollar(map_: str | Path) -> dict[str, list[tuple[date, float]]]:
    """De dagsloten in dollar, voor de geheugentest.

    Goud en zilver: de intrinsieke waarde van de ETC's, die WisdomTree in dollar opgeeft.
    Bitcoin en ether: het dagslot van Kraken in euro, omgerekend met de laatste
    referentiekoers van de ECB die bij dat slot bekend was.
    """
    map_ = Path(map_)
    dollar: dict[str, list[tuple[date, float]]] = {}
    for metaal in ("goud", "zilver"):
        dollar[metaal] = list(laders.wisdomtree_nav(map_ / "wisdomtree" / laders.WISDOMTREE_BESTANDEN[metaal])[1])
    eurusd = sorted(laders.ecb_reeks(map_ / "ecb" / "eurusd.csv", "eurusd"), key=lambda w: w.bekend_op)
    munten = laders.kraken_dagkoersen(map_)
    for munt in ("bitcoin", "ether"):
        per_dag: dict[date, float] = {}
        plek, koers_ecb = 0, None
        for koers in sorted((k for k in munten if k.instrument == munt), key=lambda k: k.tijd):
            while plek < len(eurusd) and eurusd[plek].bekend_op <= koers.tijd:
                koers_ecb = eurusd[plek]
                plek += 1
            if koers_ecb is not None:
                per_dag[(koers.tijd - timedelta(seconds=1)).date()] = koers.slot * koers_ecb.waarde
        dollar[munt] = sorted(per_dag.items())
    return dollar


def afdruk_van_stukken(klaar: Sequence[tuple[blind.Stuk, bool]]) -> str:
    """Eén vingerafdruk van alle stukken in de volgorde van vragen: de naam, het dossier en wat erna kwam."""
    delen = []
    for stuk, in_groep in klaar:
        delen.append(f"{stuk.naam}|{int(in_groep)}|{stuk.dossier()}|{','.join(repr(slot) for slot in stuk.na)}\n")
    return vingerafdruk("".join(delen).encode("utf-8"))


def voorbereiding(map_: str | Path, euro: Sloten | None = None, dollar: Sloten | None = None) -> dict:
    """Wat vóór de eerste meting het logboek in gaat. Er wordt geen model aangeroepen.

    De maandbeweging is de spreiding van de maandrendementen in dollar in de
    ontwikkelperiode van de markt. Van de jaren daarna staat hier alleen tot welke dag de
    reeks loopt.
    """
    map_ = Path(map_)
    euro = laad_euro(map_) if euro is None else euro
    dollar = laad_dollar(map_) if dollar is None else dollar
    klaar = blind.leg_klaar(euro)
    return {
        "bestanden": {naam: vingerafdruk((map_ / naam).read_bytes()) for naam in bestanden(map_)},
        "dekking": {
            markt: {"eerste": reeks[0][0].isoformat(), "laatste": reeks[-1][0].isoformat(), "dagen": len(reeks)}
            for markt, reeks in euro.items()
        },
        "maandbeweging": {
            markt: geheugen.maandbeweging(dollar[markt], veld.eerste.year, veld.laatste.year)
            for markt, veld in blind.MARKTEN.items()
        },
        "stukken": {"aantal": len(klaar), "zaad": blind.ZAAD, "vingerafdruk": afdruk_van_stukken(klaar)},
    }


def vastgelegde_keuze(logboek: Logboek, nu: dict, deelnemers: Iterable[Deelnemer]) -> dict:
    """De keuze uit het logboek, nadat is nagegaan dat er gemeten mag worden.

    ``nu`` is de voorbereiding op de data zoals ze er nu ligt. De meting mag alleen als
    elke deelnemer in het logboek staat, het logboek klopt, en de bestanden en de
    getrokken stukken dezelfde zijn als toen ze werden vastgelegd.
    """
    fouten = logboek.controleer()
    if fouten:
        raise Geweigerd("het logboek klopt niet: " + fouten[0])
    hypothesen = {regel["inhoud"]["hypothese"] for regel in logboek.regels() if regel["soort"] == "hypothese"}
    for deelnemer in deelnemers:
        if deelnemer.naam not in hypothesen:
            raise Geweigerd(f"{deelnemer.naam} staat niet in het logboek: eerst vastleggen, dan meten")
    keuze = logboek.vastgelegd(A1.naam).get(ONDERWERP)
    if keuze is None:
        raise Geweigerd(f"in het logboek staat bij {A1.naam} geen vastlegging van: {ONDERWERP}")
    for deel in ("bestanden", "stukken"):
        if keuze.get(deel) != nu[deel]:
            raise Geweigerd(f"de {deel} zijn niet dezelfde als in het logboek; leg de data opnieuw vast of zet de oude terug")
    return keuze


def vastgelegd_oefenen(logboek: Logboek) -> dict:
    """De keuzes voor het oefenen uit het logboek, nadat is nagegaan dat de code dezelfde gebruikt.

    Welk jaar er geoefend wordt en hoe het nepmodel antwoordt, laat de voorregistratie
    open. Zulke keuzes staan in het logboek vóór de arena begint.
    """
    keuze = logboek.vastgelegd(A1.naam).get(oefenen.ONDERWERP)
    if keuze is None:
        raise Geweigerd(
            f"in het logboek staat bij {A1.naam} geen vastlegging van: {oefenen.ONDERWERP}; eerst opschrijven, dan oefenen"
        )
    if keuze.get("vast") != oefenen.vast():
        raise Geweigerd(f"het jaar, het zaad of het nepmodel is in de code anders dan in het logboek ({oefenen.ONDERWERP})")
    return keuze


def vastgelegd_generale(logboek: Logboek) -> dict:
    """De keuzes voor de generale repetitie uit het logboek, nadat is nagegaan dat de code dezelfde gebruikt."""
    keuze = logboek.vastgelegd(A1.naam).get(generale.ONDERWERP)
    if keuze is None:
        raise Geweigerd(
            f"in het logboek staat bij {A1.naam} geen vastlegging van: {generale.ONDERWERP}; eerst opschrijven, dan repeteren"
        )
    if keuze.get("vast") != generale.vast():
        raise Geweigerd(f"de keuzes in de code zijn anders dan in het logboek ({generale.ONDERWERP})")
    return keuze


def vingerafdrukken(map_: str | Path) -> dict[str, str]:
    """De vingerafdruk van elk bestand waar de vier reeksen uit komen."""
    map_ = Path(map_)
    return {naam: vingerafdruk((map_ / naam).read_bytes()) for naam in bestanden(map_)}


def vastgelegd_naspelen(logboek: Logboek, deelnemer: Deelnemer, map_: str | Path, *, narekenen: bool = False) -> dict:
    """De eerste dag en per markt de laatste dag van het naspelen, nadat is nagegaan dat het mag draaien.

    Het naspelen mag alleen als de deelnemer in het logboek staat met een schone tijd uit
    de geheugentest, de generale repetitie er staat met de keuzes van de code en met een
    uitslag waarin de opstelling voor hem werkte, de inrichting er staat met dezelfde
    keuzes als in de code en dezelfde data als in ``map_``, en de toets is aangemeld als
    kluistoets. Heeft die toets al een uitkomst, dan mag er alleen nog nagerekend worden.
    """
    fouten = logboek.controleer()
    if fouten:
        raise Geweigerd("het logboek klopt niet: " + fouten[0])
    regels, naam = logboek.regels(), deelnemer.naam
    if not any(regel["soort"] == "hypothese" and regel["inhoud"]["hypothese"] == naam for regel in regels):
        raise Geweigerd(f"{naam} staat niet in het logboek: eerst vastleggen, dan meten")
    vast = logboek.vastgelegd(naam)
    geheugentest = vast.get(ONDERWERP_GEHEUGENTEST)
    if geheugentest is None:
        raise Geweigerd(f"in het logboek staat bij {naam} geen vastlegging van: {ONDERWERP_GEHEUGENTEST}")
    schoon = geheugentest.get("schone_tijd_begint")
    if not schoon:
        raise Geweigerd(f"{naam} heeft geen schone tijd: hij speelt niet na en zijn bewijs begint bij live")
    repetitie, uitslag = vast.get(generale.ONDERWERP), vast.get(generale.ONDERWERP_UITSLAG)
    if repetitie is None or repetitie.get("vast") != generale.vast():
        raise Geweigerd(
            f"in het logboek staat bij {naam} geen generale repetitie met de keuzes van de code ({generale.ONDERWERP}): "
            "eerst repeteren, dan naspelen"
        )
    if uitslag is None or uitslag.get("werkt") is not True:
        raise Geweigerd(
            f"in het logboek staat bij {naam} geen generale repetitie waarin de opstelling werkte "
            f"({generale.ONDERWERP_UITSLAG})"
        )
    inrichting = vast.get(ONDERWERP_NASPELEN)
    if inrichting is None:
        raise Geweigerd(f"in het logboek staat bij {naam} geen vastlegging van: {ONDERWERP_NASPELEN}")
    if inrichting.get("vast") != naspelen.vast():
        raise Geweigerd(f"de keuzes in de code zijn anders dan in het logboek ({ONDERWERP_NASPELEN})")
    if inrichting.get("eerste") != schoon:
        raise Geweigerd(f"het naspelen van {naam} begint volgens het logboek niet op de eerste dag van zijn schone tijd")
    if not isinstance(inrichting.get("laatste"), dict) or sorted(inrichting["laatste"]) != sorted(markten.VOLGORDE):
        raise Geweigerd(f"in het logboek staat niet voor elke markt de laatste dag van het naspelen ({ONDERWERP_NASPELEN})")
    if inrichting.get("bestanden") != vingerafdrukken(map_):
        raise Geweigerd("de bestanden zijn niet dezelfde als in het logboek; leg de data opnieuw vast of zet de oude terug")
    aangemeld = [regel for regel in logboek.pogingen(naam) if regel["inhoud"].get("kluis")]
    if not aangemeld:
        raise Geweigerd(f"het naspelen van {naam} is nog niet aangemeld als kluistoets: eerst aanmelden, dan draaien")
    klaar = {regel["inhoud"]["poging"] for regel in regels if regel["soort"] == "uitkomst"}
    if aangemeld[0]["nr"] in klaar and not narekenen:
        raise Geweigerd(f"het naspelen van {naam} heeft al een uitkomst: het draait per deelnemer één keer")
    return {
        "eerste": date.fromisoformat(schoon),
        "laatste": {markt: date.fromisoformat(dag) for markt, dag in inrichting["laatste"].items()},
        "poging": aangemeld[0]["nr"],
    }


def vastgelegd_live(
    logboek: Logboek, deelnemer: Deelnemer, map_: str | Path, naspelen_uit: str | Path | None = None
) -> dict:
    """Wat er voor live van één deelnemer vastligt, nadat is nagegaan dat de dagelijkse run voor hem mag draaien.

    Live mag alleen als de deelnemer in het logboek staat, de inrichting van live er staat
    met dezelfde keuzes als in de code en dezelfde data als in ``map_``, zijn naspelen een
    uitkomst heeft (tenzij hij geen schone tijd heeft en dus niet naspeelt), en live is
    aangemeld met de drie meetmomenten die bij de eerste live dag horen.
    """
    fouten = logboek.controleer()
    if fouten:
        raise Geweigerd("het logboek klopt niet: " + fouten[0])
    regels, naam = logboek.regels(), deelnemer.naam
    if not any(regel["soort"] == "hypothese" and regel["inhoud"]["hypothese"] == naam for regel in regels):
        raise Geweigerd(f"{naam} staat niet in het logboek: eerst vastleggen, dan meten")
    vast = logboek.vastgelegd(naam)
    inrichting = vast.get(live.ONDERWERP)
    if inrichting is None:
        raise Geweigerd(f"in het logboek staat bij {naam} geen vastlegging van: {live.ONDERWERP}")
    if inrichting.get("vast") != live.vast():
        raise Geweigerd(f"de keuzes in de code zijn anders dan in het logboek ({live.ONDERWERP})")
    if inrichting.get("bestanden") != vingerafdrukken(map_):
        raise Geweigerd("de bestanden zijn niet dezelfde als in het logboek; zet de data terug waarmee live is ingericht")
    geheugentest = vast.get(ONDERWERP_GEHEUGENTEST)
    if geheugentest is None:
        raise Geweigerd(f"in het logboek staat bij {naam} geen vastlegging van: {ONDERWERP_GEHEUGENTEST}")
    uitkomsten = {regel["inhoud"]["poging"]: regel["inhoud"]["uitkomst"] for regel in regels if regel["soort"] == "uitkomst"}
    pogingen = logboek.pogingen(naam)

    speelt_na = bool(geheugentest.get("schone_tijd_begint"))
    if speelt_na:
        kluis = [regel for regel in pogingen if regel["inhoud"].get("kluis")]
        if not kluis or kluis[0]["nr"] not in uitkomsten:
            raise Geweigerd(f"het naspelen van {naam} heeft nog geen uitkomst in het logboek: live begint daarna")
        if naspelen_uit is None:
            raise Geweigerd(
                f"geef de map van het naspelen van {naam} mee: zijn kosten tellen per kalendermaand mee voor het maandplafond"
            )
        kasboek = naspelen.paden(naspelen_uit, naspelen.ARENA, naam)["kasboek"]
        if not kasboek.exists():
            raise Geweigerd(f"het kasboek van het naspelen van {naam} staat niet in {naspelen_uit}")
        afdruk = uitkomsten[kluis[0]["nr"]].get("kasboek") if isinstance(uitkomsten[kluis[0]["nr"]], dict) else None
        if afdruk is not None and afdruk != vingerafdruk(kasboek.read_bytes()):
            raise Geweigerd(f"het kasboek van het naspelen van {naam} is een ander dan bij de uitkomst is vastgelegd")

    aangemeld = [
        regel for regel in pogingen
        if isinstance(regel["inhoud"].get("variant"), dict) and regel["inhoud"]["variant"].get("arena") == live.ARENA
    ]
    if not aangemeld:
        raise Geweigerd(f"live is voor {naam} nog niet aangemeld in het logboek: eerst aanmelden, dan draaien")
    eerste_dagen = {regel["inhoud"]["begin"] for regel in aangemeld}
    if len(eerste_dagen) != 1:
        raise Geweigerd(f"de aanmeldingen van live van {naam} noemen niet dezelfde eerste dag")
    eerste = date.fromisoformat(eerste_dagen.pop())
    meetdagen = live.meetdagen(eerste)
    per_meetmoment = {regel["inhoud"]["variant"].get("maanden"): regel for regel in aangemeld}
    if len(aangemeld) != len(meetdagen) or sorted(per_meetmoment, key=str) != sorted(meetdagen, key=str):
        raise Geweigerd(
            f"live van {naam} is niet aangemeld met precies de meetmomenten na {', '.join(map(str, meetdagen))} maanden"
        )
    for maanden, dag in meetdagen.items():
        inhoud = per_meetmoment[maanden]["inhoud"]
        if inhoud["variant"].get("tot") != dag.isoformat() or inhoud["eind"] != dag.isoformat() or inhoud.get("kluis"):
            raise Geweigerd(
                f"het meetmoment na {maanden} maanden van {naam} hoort op {dag} te vallen: dat volgt uit de eerste live dag"
            )
        if per_meetmoment[maanden]["tijd"][:10] > eerste.isoformat():
            raise Geweigerd(f"live van {naam} is pas na de eerste live dag aangemeld: aanmelden gaat vóór het eerste besluit")
    return {
        "eerste": eerste,
        "meetdagen": meetdagen,
        "einde": max(meetdagen.values()),
        "pogingen": {maanden: per_meetmoment[maanden]["nr"] for maanden in meetdagen},
        "naspelen_uit": Path(naspelen_uit) if speelt_na else None,
    }


# ------------------------------------------------------------------ de geheugentest


def draai_geheugentest(
    deelnemers: Sequence[Deelnemer],
    dollar: Sloten,
    beweging: Mapping[str, float],
    uit: str | Path,
    maak_model: Callable[[Deelnemer], object],
    *,
    klok: Callable[[], datetime] | None = None,
) -> dict[str, dict]:
    """Stel elke deelnemer de vraag per markt en schrijf per deelnemer de uitslag weg.

    ``dollar`` zijn de echte dagsloten in dollar, ``beweging`` de maandbeweging per markt
    uit het logboek. Het plafond is het eenmalige bedrag van de deelnemer voor deze
    arena. In de uitslag staan samenhangen en aantallen, geen koersen.
    """
    uit = Path(uit)
    klok = klok if klok is not None else (lambda: datetime.now(UTC))
    echt = {markt: geheugen.maandsloten(dollar[markt]) for markt in geheugen.MARKTEN}
    posten = {deelnemer.post(GEHEUGENTEST): deelnemer.eenmalig[GEHEUGENTEST] for deelnemer in deelnemers}
    teller = Kostenteller(uit / "kasboek-geheugentest.jsonl", posten, eenmalig=posten)
    verslagen: dict[str, dict] = {}
    for deelnemer in deelnemers:
        post = deelnemer.post(GEHEUGENTEST)
        kamer = Modelkamer(maak_model(deelnemer), teller, post, max_uitvoer=MAX_UITVOER_GEHEUGENTEST, klok=klok)
        boek = Antwoordenboek(uit / f"boek-geheugentest-{deelnemer.naam}.jsonl", kamer)
        meting = geheugen.meet(boek, echt, beweging)
        verslag = {
            "deelnemer": deelnemer.naam,
            "model": deelnemer.model,
            "afgebroken": meting["afgebroken"],
            "geldig": meting["geldig"],
            "uitslag": meting["uitslag"],
            "dollar": teller.uitgegeven(post, klok()),
            "plafond_dollar": deelnemer.eenmalig[GEHEUGENTEST],
            "samenvatting": geheugen.samenvatting(deelnemer.model, meting),
        }
        (uit / f"geheugentest-{deelnemer.naam}.json").write_bytes(vaste_json(verslag) + b"\n")
        verslagen[deelnemer.naam] = verslag
    return verslagen


# ------------------------------------------------------------------ de blinde proef


def vragen(klaar: Sequence[tuple[blind.Stuk, bool]]) -> list[Vraag]:
    """Alle vragen van de blinde proef, in de volgorde waarin de stukken aan de beurt komen."""
    lijst: list[Vraag] = []
    for stuk, in_groep in klaar:
        dossier = stuk.dossier()
        lijst.append(Vraag(OPDRACHT, dossier, HERHALINGEN if in_groep else 1))
        if in_groep:
            lijst.append(Vraag(blind.HERKENNING, dossier, 1))
    return lijst


def _zonder_antwoord(verslag: dict) -> bool:
    return all(
        antwoord["tekst"] is None and str(antwoord["opmerking"]).startswith("geen antwoord")
        for antwoord in verslag["antwoorden"]
    )


def vul(
    boek: Antwoordenboek,
    lijst: Sequence[Vraag],
    tegelijk: int = TEGELIJK,
    *,
    minuten: float | None = None,
    klok: Callable[[], float] = time.monotonic,
    meld: Callable[[str], None] | None = None,
) -> str:
    """Stel de vragen in volgorde, een paar naast elkaar, en bewaar elk antwoord in het boek.

    Geeft de reden terug als er gestopt is, anders een lege tekst. Er wordt gestopt als
    het plafond een vraag tegenhoudt, of als een aantal vragen achter elkaar geen antwoord
    krijgt van de API: dan hapert er iets, en elke vraag die dan nog gesteld wordt is een
    vraag kwijt, want een vraag wordt maar één keer gesteld. Wat al liep, loopt uit.

    Met ``minuten`` begint er na die tijd geen nieuwe vraag meer. Zo stopt een lange run
    netjes vóór iets hem van buiten afbreekt: een vraag die halverwege wordt afgebroken, is
    wel betaald maar staat niet in het boek. ``meld`` krijgt af en toe een regel over de
    voortgang, zonder iets uit de antwoorden.
    """
    if tegelijk < 1:
        raise ValueError("tegelijk is minstens 1")
    if minuten is not None and not minuten > 0:
        raise ValueError("minuten is meer dan nul")
    eind = None if minuten is None else klok() + 60.0 * minuten
    wachtrij = iter(lijst)
    reden, op_rij, klaar, laatste = "", 0, 0, ""
    with ThreadPoolExecutor(max_workers=tegelijk) as groep:
        lopend = set()

        def volgende() -> None:
            for vraag in wachtrij:
                lopend.add(groep.submit(boek.beantwoord, vraag))
                return

        for _ in range(tegelijk):
            volgende()
        while lopend:
            af, lopend = wait(lopend, return_when=FIRST_COMPLETED)
            for taak in af:
                verslag = taak.result()
                klaar += 1
                if verslag["melding"]:
                    reden = reden or verslag["melding"]
                elif _zonder_antwoord(verslag):
                    op_rij += 1
                    laatste = str(verslag["antwoorden"][0]["opmerking"])
                    if op_rij >= STORING_OP_RIJ:
                        reden = reden or (
                            f"{op_rij} vragen achter elkaar kregen geen antwoord van de API ({laatste}); "
                            "draai later opnieuw, dan gaat de proef verder waar ze was"
                        )
                else:
                    op_rij = 0
                if meld is not None and klaar % VOORTGANG == 0:
                    meld(f"{klaar} van de {len(lijst)} vragen zijn langs geweest; {len(boek)} staan in het boek")
                if not reden and eind is not None and klok() >= eind:
                    reden = f"{TIJD_OM} ({minuten:g} minuten); draai opnieuw, dan gaat de proef verder waar ze was"
                if not reden:
                    volgende()
    return reden


def draai_blind(
    deelnemer: Deelnemer,
    euro: Sloten,
    uit: str | Path,
    maak_model: Callable[[Deelnemer], object],
    *,
    tegelijk: int = TEGELIJK,
    minuten: float | None = None,
    meld: Callable[[str], None] | None = None,
    per_markt: int = blind.PER_MARKT,
    vijf_keer: int = blind.VIJF_KEER,
    klok: Callable[[], datetime] | None = None,
) -> dict:
    """Leg alle stukken voor aan de deelnemer en schrijf de uitslag weg.

    Eerst gaan alle vragen het antwoordenboek in, een paar naast elkaar. Pas als ze er
    allemaal in staan, volgt de beoordeling. Stopt het vullen, dan is er geen uitslag en
    gaat een volgende run verder waar deze was.
    """
    uit = Path(uit)
    klok = klok if klok is not None else (lambda: datetime.now(UTC))
    klaar = blind.leg_klaar(euro, per_markt=per_markt, vijf_keer=vijf_keer)
    post = deelnemer.post(BLIND)
    teller = Kostenteller(uit / "kasboek-blind.jsonl", {post: deelnemer.eenmalig[BLIND]}, eenmalig=[post])
    kamer = Modelkamer(maak_model(deelnemer), teller, post, max_uitvoer=deelnemer.max_uitvoer, klok=klok)
    boek = Antwoordenboek(uit / f"boek-blind-{deelnemer.naam}.jsonl", kamer)
    lijst = vragen(klaar)
    reden = vul(boek, lijst, tegelijk, minuten=minuten, meld=meld)
    if reden:
        proef = {"afgebroken": reden, "regels": [], "uitslag": None}
        samenvatting = (
            f"Blinde proef van {deelnemer.model}:\n  afgebroken: {reden}\n"
            f"  {len(boek)} van de {len(lijst)} vragen staan in het boek"
        )
    else:
        proef = blind.speel(boek, klaar)
        samenvatting = blind.samenvatting(deelnemer.model, proef)
    verslag = {
        "deelnemer": deelnemer.naam,
        "model": deelnemer.model,
        "afgebroken": proef["afgebroken"],
        "vragen": len(lijst),
        "in_het_boek": len(boek),
        "uitslag": proef["uitslag"],
        "regels": proef["regels"],
        "dollar": teller.uitgegeven(post, klok()),
        "plafond_dollar": deelnemer.eenmalig[BLIND],
        "samenvatting": samenvatting,
    }
    (uit / f"blind-{deelnemer.naam}.json").write_bytes(vaste_json(verslag) + b"\n")
    return verslag


# --------------------------------------------------------------------- het naspelen


def draai_naspelen(
    deelnemer: Deelnemer,
    map_: str | Path,
    uit: str | Path,
    vast: dict,
    maak_model: Callable[[Deelnemer], object],
    *,
    minuten: float | None = None,
    narekenen: bool = False,
    meld: Callable[[str], None] | None = None,
) -> tuple[int, str]:
    """Laat één deelnemer naspelen op de echte koersen in ``map_``. Geeft de exitcode en wat er te melden is.

    ``vast`` komt uit ``vastgelegd_naspelen``. Is de run klaar, dan staat de uitslag in
    ``uit``. Met ``narekenen`` wordt er niets gevraagd en niets weggeschreven: de uitslag
    volgt dan opnieuw uit het antwoordenboek.
    """
    map_ = Path(map_)
    if narekenen:
        maak_model = lambda wie: NepModel(wie.model, lambda vraag, nummer: None)  # noqa: E731 - wordt nooit gevraagd
    try:
        nagespeeld = naspelen.naspeel(
            markten.markten(map_),
            deelnemer,
            uit,
            eerste=vast["eerste"],
            laatste=vast["laatste"],
            maak_model=maak_model,
            eurusd=laders.ecb_reeks(map_ / "ecb" / "eurusd.csv", "eurusd"),
            mag_vragen=not narekenen,
            minuten=minuten,
            meld=meld,
        )
    except naspelen.DataNietBij as fout:
        return 2, f"geweigerd: {fout}"  # vóór de eerste vraag: er is niets gevraagd en niets geboekt
    except naspelen.Onderbroken as reden:
        return (3 if reden.tijd_om else 1), f"Naspelen van {deelnemer.naam} ({deelnemer.model}):\n  gestopt vóór het eind: {reden}"
    verslag = naspelen.verslag_van(nagespeeld)
    if not narekenen:
        naspelen.paden(uit, naspelen.ARENA, deelnemer.naam)["verslag"].write_bytes(vaste_json(verslag) + b"\n")
    return (0 if verslag["klopt"] else 4), verslag["samenvatting"]


# ------------------------------------------------------------------------------ live


def draai_live(
    deelnemers: Sequence[Deelnemer],
    map_: str | Path,
    staat: str | Path,
    logboek: Logboek,
    maak_model: Callable[[Deelnemer], object],
    *,
    naspelen_uit: str | Path | None = None,
    bronnen=None,
    klok: Callable[[], datetime] | None = None,
    apart_proces: bool = True,
) -> tuple[int, str]:
    """De dagelijkse run van live op papier, voor elke deelnemer die volgens het logboek mag. Geeft de exitcode en de meldingen.

    Een deelnemer die nog niet mag, bijvoorbeeld omdat zijn naspelen nog loopt, wordt
    overgeslagen en genoemd. Mag er niemand, dan is de run geweigerd. Dat is hij ook als
    iemand wordt overgeslagen die al live was: de anderen draaien dan wel, maar het mag
    niet onopgemerkt blijven.
    """
    mee, vast, overgeslagen = [], {}, []
    for deelnemer in deelnemers:
        try:
            vast[deelnemer.naam] = vastgelegd_live(logboek, deelnemer, map_, naspelen_uit)
            mee.append(deelnemer)
        except Geweigerd as fout:
            overgeslagen.append(f"  {deelnemer.naam} doet niet mee: {fout}")
    if not mee:
        return 2, "\n".join(["geweigerd: de dagelijkse run mag voor geen enkele deelnemer draaien", *overgeslagen])
    code, tekst = live.draai(
        markten.markten(map_),
        mee,
        staat,
        bronnen=Bronnen() if bronnen is None else bronnen,
        maak_model=maak_model,
        naspelen_uit={naam: keuze["naspelen_uit"] for naam, keuze in vast.items()},
        einde={naam: keuze["einde"] for naam, keuze in vast.items()},
        begin={naam: keuze["eerste"] for naam, keuze in vast.items()},
        klok=klok,
        apart_proces=apart_proces,
    )
    al_live = [d.naam for d in deelnemers if d not in mee and live.paden(staat, d.naam)["besluiten"].exists()]
    if al_live:
        overgeslagen.append(f"  LET OP: {', '.join(al_live)} was al live en mag nu niet meer meedoen: zoek eerst uit waarom")
        if code in (0, 8):
            code = 2
    return code, "\n".join([tekst, *overgeslagen])


def meet_live(
    deelnemer: Deelnemer,
    map_: str | Path,
    staat: str | Path,
    logboek: Logboek,
    *,
    tot: date,
    ecb: str | Path,
    naspelen_uit: str | Path | None = None,
    zonder_lat: bool = False,
    apart_proces: bool = True,
    willekeurige_handelaren: int | None = None,
) -> tuple[int, str]:
    """Meet live van één deelnemer tot en met ``tot``. Geeft de exitcode en wat er te melden is.

    Er wordt niets gevraagd en niets vastgelegd. Op een aangemelde meetdag rekent de lat
    over het naspelen en live samen; het naspelen volgt daarvoor opnieuw uit zijn eigen
    antwoordenboek. De uitslag komt dan in de map van live te staan. Met ``zonder_lat``
    is het een controle van de opstelling: aantallen en controles, geen uitslag.

    ``ecb`` is een recente reeks van de ECB voor de modelkosten van live in euro. De
    koersen van vóór live en het naspelen rekenen met de vastgelegde bestanden in ``map_``.
    """
    map_, staat, extra = Path(map_), Path(staat), {}
    if willekeurige_handelaren is not None:
        extra["willekeurige_handelaren"] = willekeurige_handelaren
    try:
        vast = vastgelegd_live(logboek, deelnemer, map_, naspelen_uit)
        if not zonder_lat and tot not in vast["meetdagen"].values():
            dagen = ", ".join(dag.isoformat() for dag in vast["meetdagen"].values())
            raise Geweigerd(f"{tot} is geen meetdag van {deelnemer.naam} ({dagen}): de lat rekent alleen op een meetdag")
        stuk = None
        if not zonder_lat and vast["naspelen_uit"] is not None:
            nagespeeld = vastgelegd_naspelen(logboek, deelnemer, map_, narekenen=True)
            stuk = naspelen.naspeel(
                markten.markten(map_),
                deelnemer,
                vast["naspelen_uit"],
                eerste=nagespeeld["eerste"],
                laatste=nagespeeld["laatste"],
                maak_model=lambda wie: NepModel(wie.model, lambda vraag, nummer: None),  # wordt nooit gevraagd
                eurusd=laders.ecb_reeks(map_ / "ecb" / "eurusd.csv", "eurusd"),
                mag_vragen=False,
                apart_proces=apart_proces,
                **extra,
            ).stuk
        gemeten = live.meet(
            markten.markten(map_),
            deelnemer,
            staat,
            tot=tot,
            eurusd=laders.ecb_reeks(ecb, "eurusd"),
            naspelen_uit=vast["naspelen_uit"],
            apart_proces=apart_proces,
            onvolledig=zonder_lat,
            **extra,
        )
        verslag = live.verslag_van(gemeten, stuk, met_lat=not zonder_lat)
    except Geweigerd as fout:
        return 2, f"geweigerd: {fout}"
    except naspelen.DataNietBij as fout:
        return 2, f"geweigerd: {fout}"
    except (live.LiveFout, naspelen.Onderbroken) as fout:
        return 4, f"Live op papier van {deelnemer.naam}: KLOPT NIET: {fout}"
    if not zonder_lat:
        (staat / f"live-{deelnemer.naam}-{tot.isoformat()}.json").write_bytes(vaste_json(verslag) + b"\n")
    return (0 if verslag["klopt"] else 4), verslag["samenvatting"]


# ------------------------------------------------------------------------ het commando


def _echt_model(deelnemer: Deelnemer):
    from .claude import ClaudeModel  # pas hier: de SDK is alleen nodig voor wie echt vraagt

    return ClaudeModel(deelnemer.model, inspanning=deelnemer.inspanning)


def _hoofd(argumenten: list[str] | None = None) -> int:
    lezer = argparse.ArgumentParser(
        prog="python -m halal_ebt.gevoel.draai",
        description="Draai een arena van de handelaar op gevoel op echte koersen.",
    )
    lezer.add_argument(
        "arena", choices=("voorbereiding", "geheugentest", "oefenen", "generale", "blind", "naspelen", "live", "meet")
    )
    lezer.add_argument("--data", required=True, help="de map met wisdomtree/, kraken/ en ecb/")
    lezer.add_argument("--uit", help="de map voor het kasboek, het antwoordenboek en de uitslag")
    lezer.add_argument("--staat", help="live en meet: de map met de reeksen, de boeken en de getuige van live")
    lezer.add_argument("--naspelen", help="live en meet: de map met het kasboek en het antwoordenboek van het naspelen")
    lezer.add_argument("--tot", type=date.fromisoformat, help="meet: de laatste dag die meetelt (JJJJ-MM-DD)")
    lezer.add_argument("--ecb", help="meet: een recent bestand met de referentiekoers van de ECB")
    lezer.add_argument("--zonder-lat", action="store_true", help="meet: een controle van de opstelling, zonder uitslag")
    lezer.add_argument("--logboek", default="logboek/logboek.jsonl")
    lezer.add_argument("--deelnemer", action="append", choices=sorted(DEELNEMERS), help="standaard allebei")
    lezer.add_argument("--tegelijk", type=int, default=TEGELIJK, help="vragen van de blinde proef naast elkaar")
    lezer.add_argument(
        "--minuten",
        type=float,
        help="blinde proef en naspelen: na zoveel minuten begint er geen nieuwe vraag meer (exitcode 3)",
    )
    lezer.add_argument("--narekenen", action="store_true", help="naspelen: vraag niets, reken alleen na uit het antwoordenboek")
    keuze = lezer.parse_args(argumenten)

    if keuze.arena in ("live", "meet"):
        if not keuze.staat:
            lezer.error("--staat is nodig voor live")
        if keuze.arena == "meet":
            if not keuze.deelnemer or len(keuze.deelnemer) != 1:
                lezer.error("meten gaat per deelnemer: geef precies één --deelnemer")
            if keuze.tot is None or not keuze.ecb:
                lezer.error("--tot en --ecb zijn nodig om te meten")
        try:
            if keuze.arena == "live":
                deelnemers = [DEELNEMERS[naam] for naam in (keuze.deelnemer or sorted(DEELNEMERS))]
                code, tekst = draai_live(
                    deelnemers, keuze.data, keuze.staat, Logboek(keuze.logboek), _echt_model, naspelen_uit=keuze.naspelen
                )
            else:
                code, tekst = meet_live(
                    DEELNEMERS[keuze.deelnemer[0]],
                    keuze.data,
                    keuze.staat,
                    Logboek(keuze.logboek),
                    tot=keuze.tot,
                    ecb=keuze.ecb,
                    naspelen_uit=keuze.naspelen,
                    zonder_lat=keuze.zonder_lat,
                )
        except Exception as fout:  # noqa: BLE001 - geen traceback: daar kan een koers in staan, en niemand kijkt mee
            melding = f"gestopt door een onverwachte fout ({type(fout).__name__}): {live.zonder_getallen(fout)}"
            print(melding, file=sys.stderr, flush=True)
            return 5
        print(tekst, file=sys.stderr if code == 2 else sys.stdout, flush=True)
        return code

    if keuze.arena == "naspelen":
        if not keuze.uit:
            lezer.error("--uit is nodig voor een meting")
        if not keuze.deelnemer or len(keuze.deelnemer) != 1:
            lezer.error("het naspelen draait per deelnemer: geef precies één --deelnemer")
        deelnemer = DEELNEMERS[keuze.deelnemer[0]]
        try:
            vast = vastgelegd_naspelen(Logboek(keuze.logboek), deelnemer, keuze.data, narekenen=keuze.narekenen)
        except Geweigerd as fout:
            print(f"geweigerd: {fout}", file=sys.stderr)
            return 2
        code, tekst = draai_naspelen(
            deelnemer,
            keuze.data,
            keuze.uit,
            vast,
            _echt_model,
            minuten=keuze.minuten,
            narekenen=keuze.narekenen,
            meld=lambda regel: print(regel, flush=True),
        )
        print(tekst, flush=True)
        return code

    euro, dollar = laad_euro(keuze.data), laad_dollar(keuze.data)
    nu = voorbereiding(keuze.data, euro, dollar)
    if keuze.arena == "voorbereiding":
        print(vaste_json(nu).decode("utf-8"))
        return 0
    if not keuze.uit:
        lezer.error("--uit is nodig voor een meting")

    if keuze.arena in ("geheugentest", "oefenen", "generale"):
        deelnemers = [DEELNEMERS[naam] for naam in (keuze.deelnemer or sorted(DEELNEMERS))]
    else:
        deelnemers = [A1]  # aan de blinde proef doet alleen de speler mee
    logboek = Logboek(keuze.logboek)
    try:
        vast = vastgelegde_keuze(logboek, nu, deelnemers)
        if keuze.arena == "oefenen":
            vastgelegd_oefenen(logboek)
            verslag = oefenen.oefen(
                [markt.zonder_kluis() for markt in markten.markten(keuze.data)],
                keuze.uit,
                eerste=date(oefenen.JAAR, 1, 1),
                laatste=date(oefenen.JAAR, 12, 31),
                deelnemers=deelnemers,
            )
            print(verslag["samenvatting"], flush=True)
            return 0 if verslag["werkt"] else 1
        if keuze.arena == "generale":
            vastgelegd_generale(logboek)
            verslag = generale.repeteer(
                [markt.zonder_kluis() for markt in markten.markten(keuze.data)],
                keuze.uit,
                eerste=date(oefenen.JAAR, 1, 1),
                laatste=date(oefenen.JAAR, 12, 31),
                eurusd=laders.ecb_reeks(Path(keuze.data) / "ecb" / "eurusd.csv", "eurusd"),
                deelnemers=deelnemers,
            )
            print(verslag["samenvatting"], flush=True)
            return 0 if verslag["werkt"] else 1
    except (Geweigerd, oefenen.AlGeoefend) as fout:
        print(f"geweigerd: {fout}", file=sys.stderr)
        return 2

    if keuze.arena == "geheugentest":
        verslagen = draai_geheugentest(deelnemers, dollar, vast["maandbeweging"], keuze.uit, _echt_model)
        for verslag in verslagen.values():
            print(verslag["samenvatting"], flush=True)
        return 1 if any(verslag["afgebroken"] for verslag in verslagen.values()) else 0

    verslag = draai_blind(
        A1,
        euro,
        keuze.uit,
        _echt_model,
        tegelijk=keuze.tegelijk,
        minuten=keuze.minuten,
        meld=lambda regel: print(regel, flush=True),
    )
    print(verslag["samenvatting"], flush=True)
    if verslag["afgebroken"].startswith(TIJD_OM):
        return 3  # netjes gestopt op de tijdslimiet: opnieuw draaien gaat verder
    return 1 if verslag["afgebroken"] else 0


if __name__ == "__main__":
    raise SystemExit(_hoofd())
