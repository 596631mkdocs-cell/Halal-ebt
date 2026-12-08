"""De commando's die de arena's van de handelaar op gevoel op echte koersen draaien.

Hier komen de echte data, het model en het logboek samen. De modules ``geheugen``,
``oefenen`` en ``blind`` rekenen alleen. Dit bestand leest de koersbestanden, bewaakt de
eenmalige plafonds en schrijft de uitslag weg.

    python -m halal_ebt.gevoel.draai voorbereiding --data MAP
    python -m halal_ebt.gevoel.draai geheugentest --data MAP --uit MAP
    python -m halal_ebt.gevoel.draai oefenen --data MAP --uit MAP
    python -m halal_ebt.gevoel.draai blind --data MAP --uit MAP [--minuten N]

``voorbereiding`` roept geen model aan. Ze rekent uit wat vóór de eerste meting het
logboek in gaat: de vingerafdruk van de data, de maandbeweging per markt en de
vingerafdruk van de getrokken stukken. ``oefenen`` roept ook geen model aan: de handelaar
speelt een oud jaar na met een nepmodel, en het verslag bevat alleen aantallen en
controles. De geheugentest en de blinde proef kosten echt geld. Alle drie weigeren zolang
de deelnemer niet in het logboek staat, of zolang de data een andere is dan daar is
vastgelegd: eerst opschrijven, dan meten.

In wat hier wordt afgedrukt en weggeschreven staat van de jaren na de ontwikkelperiode
geen enkele koers. De antwoorden van het model staan alleen in het antwoordenboek; dat
is er om verder te kunnen na een afgebroken run, niet om te lezen.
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
from . import blind, geheugen, markten, oefenen
from .deelnemers import A1, BLIND, DEELNEMERS, GEHEUGENTEST, MAX_UITVOER_GEHEUGENTEST, Deelnemer
from .dossier import OPDRACHT
from .kostenteller import Kostenteller
from .model import Antwoordenboek, Modelkamer
from .samenvoegen import HERHALINGEN

ONDERWERP = "data van de geheugentest en de blinde proef"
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


# ------------------------------------------------------------------------ het commando


def _echt_model(deelnemer: Deelnemer):
    from .claude import ClaudeModel  # pas hier: de SDK is alleen nodig voor wie echt vraagt

    return ClaudeModel(deelnemer.model, inspanning=deelnemer.inspanning)


def _hoofd(argumenten: list[str] | None = None) -> int:
    lezer = argparse.ArgumentParser(
        prog="python -m halal_ebt.gevoel.draai",
        description="Draai de geheugentest, het oefenen of de blinde proef van de handelaar op gevoel op echte koersen.",
    )
    lezer.add_argument("arena", choices=("voorbereiding", "geheugentest", "oefenen", "blind"))
    lezer.add_argument("--data", required=True, help="de map met wisdomtree/, kraken/ en ecb/")
    lezer.add_argument("--uit", help="de map voor het kasboek, het antwoordenboek en de uitslag")
    lezer.add_argument("--logboek", default="logboek/logboek.jsonl")
    lezer.add_argument("--deelnemer", action="append", choices=sorted(DEELNEMERS), help="standaard allebei")
    lezer.add_argument("--tegelijk", type=int, default=TEGELIJK, help="vragen van de blinde proef naast elkaar")
    lezer.add_argument(
        "--minuten", type=float, help="blinde proef: na zoveel minuten begint er geen nieuwe vraag meer (exitcode 3)"
    )
    keuze = lezer.parse_args(argumenten)

    euro, dollar = laad_euro(keuze.data), laad_dollar(keuze.data)
    nu = voorbereiding(keuze.data, euro, dollar)
    if keuze.arena == "voorbereiding":
        print(vaste_json(nu).decode("utf-8"))
        return 0
    if not keuze.uit:
        lezer.error("--uit is nodig voor een meting")

    if keuze.arena in ("geheugentest", "oefenen"):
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
