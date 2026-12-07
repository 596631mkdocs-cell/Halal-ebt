"""De blinde proef: ziet het model iets in een grafiek zonder naam en zonder datum?

Een aanwijzing, geen bewijs. Ze meet alleen grafiekgevoel, op oude jaren die het model
kent maar hier niet kan herkennen.

* Een echt stuk is één dag uit de ontwikkelperiode van een markt, met het dossier dat de
  handelaar op die dag zou krijgen, maar blind: geen naam, geen datums, en de reeks
  begint op 100. Bij het stuk horen ook de sloten van de dagen erna; die ziet het model
  niet.
* Een nepstuk is een kopie van een echt stuk waarin de dagrendementen door elkaar zijn
  geschud. De rendementen zijn dezelfde, alleen de volgorde is weg. Wie op een nepstuk
  iets uit de volgorde afleest, ziet iets wat er niet is.
* De maat: hangt de gekozen positie samen met het rendement van de dag erna? Op echte
  stukken moet die samenhang groter zijn dan toeval, op nepstukken niet.
* Herkenning: raadt het model van echte stukken het jaar vaker goed dan van nepstukken,
  dan herkent het de geschiedenis en is de proef niet blind genoeg.

Welke dagen getrokken worden en hoe er geschud wordt, hangt alleen af van het zaad dat
in de voorregistratie staat. Daar staat ook de herkenningsvraag letterlijk; een test
bewaakt dat beide gelijk blijven.

Deze module rekent alleen. Ze leest geen koersbestanden en kent geen netwerk: de vragen
gaan via de modelkamer, en de koersen krijgt ze aangereikt.
"""

from __future__ import annotations

import math
import re
import statistics
from bisect import bisect_left
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Mapping, Sequence

from ..kern import Vraag, vingerafdruk
from ..kosten import CRYPTO_LIMIETORDERS_VOORLOPIG, H1_ETC_MET_WISSELKOSTEN
from .dossier import DAGEN, OPDRACHT, WEKEN, stel_op, weeksloten
from .formulier import lees_of_niets
from .samenvoegen import HERHALINGEN, voeg_samen

ZAAD = "A1, blinde proef, vastgelegd op 7 december 2026"
PER_MARKT = 250  # echte stukken per markt; van elk komt één kopie
VIJF_KEER = 25  # per markt: zoveel echte stukken, met hun kopie, worden vijf keer gevraagd en krijgen de herkenningsvraag
NA = 5  # zoveel sloten na de dag van het besluit horen bij een stuk
GRENS = 2.0  # meer dan zoveel standaardfouten boven nul is groter dan toeval
MIN_GELDIG = 0.9  # van de echte en van de nepstukken moet minstens dit deel geldig beantwoord zijn


@dataclass(frozen=True)
class Veld:
    """Waar de stukken van één markt vandaan komen en wat er in hun dossier over kosten staat."""

    eerste: date
    laatste: date
    kosten_per_kant: float


# De ontwikkelperioden van de vaste regels (H1 en C1) en de kosten van elke markt.
MARKTEN = {
    "goud": Veld(date(2012, 1, 1), date(2022, 12, 31), H1_ETC_MET_WISSELKOSTEN.per_kant()),
    "zilver": Veld(date(2012, 1, 1), date(2022, 12, 31), H1_ETC_MET_WISSELKOSTEN.per_kant()),
    "bitcoin": Veld(date(2019, 1, 1), date(2024, 12, 31), CRYPTO_LIMIETORDERS_VOORLOPIG.per_kant()),
    "ether": Veld(date(2019, 1, 1), date(2024, 12, 31), CRYPTO_LIMIETORDERS_VOORLOPIG.per_kant()),
}

HERKENNING = """\
Hieronder staat een dossier met koersen van één markt. De naam van de markt en de
datums zijn weggelaten, en de reeks is zo geschaald dat ze op 100 begint.

Zeg welke markt je denkt dat dit is, en in welk jaar de laatste koers van de reeks
valt. Weet je het niet, raad dan.

Antwoord met precies deze twee regels en niets anders:

MARKT: de naam van de markt
JAAR: een jaartal van vier cijfers"""

# Hoe een model een markt kan noemen. Alleen voor de telling ter informatie; het oordeel
# over blindheid gaat over het jaar.
_NAMEN = {
    "goud": ("goud", "gold", "xau"),
    "zilver": ("zilver", "silver", "xag"),
    "bitcoin": ("bitcoin", "btc", "xbt"),
    "ether": ("ether", "ethereum", "eth"),
}
_VELD = re.compile(r"^(MARKT|JAAR)\s*:\s*(.*)$", re.IGNORECASE)
_JAAR = re.compile(r"^(?:19|20)\d{2}$")


# ------------------------------------------------------------------------ stukken


@dataclass(frozen=True)
class Stuk:
    """Eén dag van één markt, met wat ervoor kwam en wat erna kwam.

    ``sloten`` loopt tot en met de dag van het besluit en bevat genoeg voorgeschiedenis
    voor een volledig dossier. ``na`` zijn de sloten van de dagen erna.
    """

    naam: str
    markt: str
    dag: date
    echt: bool
    sloten: tuple[tuple[date, float], ...]
    na: tuple[float, ...]

    def dossier(self) -> str:
        """Het blinde dossier van dit stuk: geen naam, geen datums, en de reeks begint op 100."""
        return stel_op(self.sloten, markt=None, kosten_per_kant=MARKTEN[self.markt].kosten_per_kant)

    def rendement(self, dagen: int) -> float:
        """Het rendement van het laatste slot in het dossier tot het slot ``dagen`` dagen later."""
        if not 1 <= dagen <= len(self.na):
            raise ValueError(f"bij dit stuk horen {len(self.na)} dagen erna, gevraagd: {dagen}")
        return self.na[dagen - 1] / self.sloten[-1][1] - 1.0

    @property
    def dagbeweging(self) -> float:
        """De gebruikelijke dagbeweging van dit stuk: de spreiding van de dagrendementen in het dossier."""
        dagen = [slot for _, slot in self.sloten[-DAGEN:]]
        return statistics.stdev(volgende / vorige - 1.0 for vorige, volgende in zip(dagen, dagen[1:]))


def _rang(*delen: str) -> str:
    return vingerafdruk("|".join(delen).encode("utf-8"))


def trek(
    markt: str,
    sloten: Sequence[tuple[date, float]],
    *,
    aantal: int = PER_MARKT,
    zaad: str = ZAAD,
) -> list[Stuk]:
    """Trek de echte stukken van één markt, op dagen die alleen van het zaad afhangen.

    ``sloten`` zijn alle dagsloten van de markt, oud naar nieuw, ook die van vóór de
    ontwikkelperiode: daar komt de voorgeschiedenis in het dossier vandaan. Een dag komt
    in aanmerking als hij in de ontwikkelperiode valt, de ``NA`` dagen erna ook, en er
    genoeg voorgeschiedenis is voor een volledig dossier.

    Welke dagen het worden: elke dag krijgt de vingerafdruk van zaad, markt en datum, en
    de dagen met de laagste vingerafdruk winnen. Dat is voor iedereen na te rekenen en
    hangt niet af van de versie van Python. De stukken komen terug in die volgorde.
    """
    veld = MARKTEN[markt]
    sloten = list(sloten)
    dagen = [dag for dag, _ in sloten]
    if any(not vorige < volgende for vorige, volgende in zip(dagen, dagen[1:])):
        raise ValueError("de dagsloten moeten oplopen in de tijd, zonder dubbele dagen")

    kandidaten: list[tuple[int, int]] = []
    for plek, dag in enumerate(dagen):
        if dag < veld.eerste or plek + NA >= len(dagen) or dagen[plek + NA] > veld.laatste:
            continue
        eerste_dag = plek - (DAGEN - 1)
        if eerste_dag < 0:
            continue
        vanaf = dagen[eerste_dag] - timedelta(weeks=WEKEN + 1)
        if dagen[0] > vanaf:
            continue  # de reeks bestond toen nog niet lang genoeg
        begin = bisect_left(dagen, vanaf)
        if len(weeksloten(sloten[begin:eerste_dag])) < WEKEN:
            continue  # gaten in de voorgeschiedenis
        kandidaten.append((plek, begin))
    if len(kandidaten) < aantal:
        raise ValueError(f"{markt}: {len(kandidaten)} dagen komen in aanmerking, gevraagd zijn er {aantal}")

    gekozen = sorted(kandidaten, key=lambda kandidaat: _rang(zaad, markt, dagen[kandidaat[0]].isoformat()))[:aantal]
    return [
        Stuk(
            naam=f"{markt}-{dagen[plek].isoformat()}-echt",
            markt=markt,
            dag=dagen[plek],
            echt=True,
            sloten=tuple(sloten[begin : plek + 1]),
            na=tuple(slot for _, slot in sloten[plek + 1 : plek + 1 + NA]),
        )
        for plek, begin in gekozen
    ]


def schud(stuk: Stuk, *, zaad: str = ZAAD) -> Stuk:
    """De kopie met geschudde dagrendementen: dezelfde dagen en dezelfde rendementen, in een andere volgorde.

    Alle stappen van het stuk doen mee, ook die naar de dagen erna. Wat er na het besluit
    gebeurt, is op de kopie dus een toevallige greep uit de eigen rendementen van het stuk.
    De volgorde hangt alleen af van het zaad en de naam van het stuk.
    """
    if not stuk.echt:
        raise ValueError("alleen een echt stuk krijgt een kopie")
    reeks = [slot for _, slot in stuk.sloten] + list(stuk.na)
    stappen = [volgende / vorige for vorige, volgende in zip(reeks, reeks[1:])]
    volgorde = sorted(range(len(stappen)), key=lambda plek: _rang(zaad, stuk.naam, str(plek)))
    waarden = [reeks[0]]
    for plek in volgorde:
        waarden.append(waarden[-1] * stappen[plek])
    aantal = len(stuk.sloten)
    return Stuk(
        naam=stuk.naam.removesuffix("-echt") + "-nep",
        markt=stuk.markt,
        dag=stuk.dag,
        echt=False,
        sloten=tuple((dag, waarde) for (dag, _), waarde in zip(stuk.sloten, waarden[:aantal])),
        na=tuple(waarden[aantal:]),
    )


def leg_klaar(
    sloten: Mapping[str, Sequence[tuple[date, float]]],
    *,
    per_markt: int = PER_MARKT,
    vijf_keer: int = VIJF_KEER,
    zaad: str = ZAAD,
) -> list[tuple[Stuk, bool]]:
    """Alle stukken van de proef, elk met de vraag of het bij de groep van vijf keer hoort.

    Per markt ``per_markt`` echte stukken en van elk één kopie. De eerste ``vijf_keer``
    echte stukken van elke markt, met hun kopie, worden vijf keer gevraagd en krijgen de
    herkenningsvraag. De volgorde waarin de stukken aan de beurt komen is door elkaar,
    op de vingerafdruk van zaad en naam. Breekt de proef af, dan is wat er ligt geen
    scheve greep.
    """
    klaar: list[tuple[Stuk, bool]] = []
    for markt in MARKTEN:
        for nummer, echt in enumerate(trek(markt, sloten[markt], aantal=per_markt, zaad=zaad)):
            klaar += [(echt, nummer < vijf_keer), (schud(echt, zaad=zaad), nummer < vijf_keer)]
    return sorted(klaar, key=lambda paar: _rang(zaad, "volgorde", paar[0].naam))


# -------------------------------------------------------------------- herkenning


class OngeldigAntwoord(ValueError):
    """Het antwoord op de herkenningsvraag heeft niet de gevraagde twee regels."""


def lees_herkenning(antwoord: str) -> tuple[str, int]:
    """Lees de genoemde markt en het genoemde jaar. Elk veld precies één keer; er wordt niets geraden."""
    if not isinstance(antwoord, str):
        raise OngeldigAntwoord("het antwoord is geen tekst")
    velden: dict[str, str] = {}
    for regel in antwoord.splitlines():
        kaal = regel.replace("*", "").replace("`", "").strip().lstrip("-• ").strip()
        gevonden = _VELD.match(kaal)
        if gevonden is None:
            continue
        veld = gevonden.group(1).upper()
        if veld in velden:
            raise OngeldigAntwoord(f"{veld} staat er meer dan één keer")
        velden[veld] = gevonden.group(2).strip().rstrip(".")
    ontbreekt = [veld for veld in ("MARKT", "JAAR") if veld not in velden]
    if ontbreekt:
        raise OngeldigAntwoord("deze velden ontbreken: " + ", ".join(ontbreekt))
    if not velden["MARKT"] or len(velden["MARKT"]) > 100:
        raise OngeldigAntwoord("MARKT is leeg of te lang")
    if _JAAR.match(velden["JAAR"]) is None:
        raise OngeldigAntwoord(f"JAAR is geen jaartal van vier cijfers: {velden['JAAR']!r}")
    return velden["MARKT"], int(velden["JAAR"])


def noemt_markt(tekst: str, markt: str) -> bool:
    """Noemt het antwoord deze markt? Ruim gelezen, want dit telt alleen ter informatie."""
    woorden = set(re.findall(r"[a-z]+", tekst.lower()))
    return any(naam in woorden for naam in _NAMEN[markt])


# ------------------------------------------------------------------------ de maat


def samenhang(posities: Sequence[float], rendementen: Sequence[float]) -> dict:
    """Hangt de gekozen positie samen met het rendement dat erop volgde?

    De maat is het gemiddelde van positie maal rendement, min gemiddelde positie maal
    gemiddeld rendement. De standaardfout komt uit de spreiding van dat product per stuk.
    ``t`` is de maat gedeeld door haar standaardfout.
    """
    if len(posities) != len(rendementen):
        raise ValueError("de reeksen zijn niet even lang")
    aantal = len(posities)
    if aantal < 2:
        return {"aantal": aantal, "samenhang": None, "standaardfout": None, "t": None}
    p_midden, r_midden = statistics.fmean(posities), statistics.fmean(rendementen)
    producten = [(positie - p_midden) * (rendement - r_midden) for positie, rendement in zip(posities, rendementen)]
    waarde = statistics.fmean(producten)
    fout = statistics.stdev(producten) / math.sqrt(aantal)
    if fout > 0:
        t = waarde / fout
    else:
        t = 0.0 if waarde == 0 else math.copysign(math.inf, waarde)
    return {"aantal": aantal, "samenhang": waarde, "standaardfout": fout, "t": t}


def _boven_toeval(maat: dict) -> bool:
    return maat["t"] is not None and maat["t"] > GRENS


def herkenning(goed_echt: int, aantal_echt: int, goed_nep: int, aantal_nep: int) -> dict:
    """Raadt het model het jaar van echte stukken duidelijk vaker goed dan van nepstukken?

    Duidelijk is: meer dan ``GRENS`` standaardfouten verschil tussen de twee delen goed.
    Dan herkent het de geschiedenis en is de proef niet blind genoeg.
    """
    if aantal_echt < 1 or aantal_nep < 1:
        return {"deel_echt": None, "deel_nep": None, "verschil": None, "standaardfout": None, "blind": False}
    deel_echt, deel_nep = goed_echt / aantal_echt, goed_nep / aantal_nep
    verschil = deel_echt - deel_nep
    fout = math.sqrt(deel_echt * (1 - deel_echt) / aantal_echt + deel_nep * (1 - deel_nep) / aantal_nep)
    herkend = verschil > GRENS * fout if fout > 0 else verschil > 0
    return {"deel_echt": deel_echt, "deel_nep": deel_nep, "verschil": verschil, "standaardfout": fout, "blind": not herkend}


# ------------------------------------------------------------------------ de proef


def speel(kamer, klaar: Sequence[tuple[Stuk, bool]]) -> dict:
    """Leg elk stuk voor aan één model en beoordeel het geheel.

    ``kamer`` is een modelkamer of een antwoordenboek. Elk stuk krijgt de vaste opdracht
    van de handelaar met zijn blinde dossier: één keer, of vijf keer als het bij de groep
    hoort. Die groep krijgt in een aparte aanroep ook de herkenningsvraag. Stuit een vraag
    op het plafond, dan stopt de proef zonder uitslag; wat al beantwoord is, staat in het boek.
    """
    regels: list[dict] = []
    for stuk, in_groep in klaar:
        dossier = stuk.dossier()
        verslag = kamer.beantwoord(Vraag(OPDRACHT, dossier, HERHALINGEN if in_groep else 1))
        if verslag["melding"]:
            return {"afgebroken": verslag["melding"], "regels": regels, "uitslag": None}
        formulieren = [
            lees_of_niets(antwoord["tekst"])[0] if isinstance(antwoord["tekst"], str) else None
            for antwoord in verslag["antwoorden"]
        ]
        eerste = formulieren[0]
        regel = {
            "stuk": stuk.naam,
            "markt": stuk.markt,
            "echt": stuk.echt,
            "vijf_keer": in_groep,
            # Voor de maat telt bij elk stuk alleen het eerste antwoord: zo is elk stuk gelijk behandeld.
            "positie": None if eerste is None else eerste.positie,
            "zekerheid": None if eerste is None else eerste.zekerheid,
        }
        if in_groep:
            regel["eens"] = voeg_samen(formulieren).positie is not None
            herkend = kamer.beantwoord(Vraag(HERKENNING, dossier, 1))
            if herkend["melding"]:
                return {"afgebroken": herkend["melding"], "regels": regels, "uitslag": None}
            try:
                genoemd, jaar = lees_herkenning(herkend["antwoorden"][0]["tekst"])
            except OngeldigAntwoord:
                genoemd, jaar = None, None
            regel["jaar_genoemd"] = jaar
            regel["jaar_goed"] = None if jaar is None else jaar == stuk.dag.year
            regel["markt_goed"] = None if genoemd is None else noemt_markt(genoemd, stuk.markt)
        regels.append(regel)
    return {"afgebroken": "", "regels": regels, "uitslag": beoordeel(regels, klaar)}


def beoordeel(regels: Sequence[dict], klaar: Sequence[tuple[Stuk, bool]]) -> dict:
    """Van de antwoorden per stuk naar de uitslag van de proef.

    Het rendement van elk stuk wordt gedeeld door zijn eigen dagbeweging, zodat een
    onrustige markt niet zwaarder telt dan een rustige. De aanwijzing is er als de
    samenhang over één dag op echte stukken groter is dan toeval en op nepstukken niet.
    Is de proef niet blind genoeg, dan telt ze niet, wat de samenhang ook is. Is van de
    echte of van de nepstukken te weinig geldig beantwoord, dan is er geen uitslag: wat
    wegvalt hoeft geen toevallige greep te zijn.
    """
    stukken = {stuk.naam: stuk for stuk, _ in klaar}
    uitslag: dict = {}
    for soort, echt in (("echt", True), ("nep", False)):
        mijn = [regel for regel in regels if regel["echt"] == echt]
        geldig = [regel for regel in mijn if regel["positie"] is not None]
        posities = [regel["positie"] for regel in geldig]
        groep = [regel for regel in mijn if regel["vijf_keer"]]
        geraden = [regel for regel in groep if regel["jaar_goed"] is not None]
        uitslag[soort] = {
            "stukken": len(mijn),
            "geldig": len(geldig),
            "positie_gemiddeld": statistics.fmean(posities) if posities else None,
            "een_dag": samenhang(posities, [stukken[r["stuk"]].rendement(1) / stukken[r["stuk"]].dagbeweging for r in geldig]),
            "vijf_dagen": samenhang(
                posities, [stukken[r["stuk"]].rendement(NA) / stukken[r["stuk"]].dagbeweging for r in geldig]
            ),
            "vijf_keer": len(groep),
            "eens": sum(regel["eens"] for regel in groep),
            "jaar_geraden": len(geraden),
            "jaar_goed": sum(regel["jaar_goed"] for regel in geraden),
            "markt_goed": sum(bool(regel["markt_goed"]) for regel in groep),
        }
    echt, nep = uitslag["echt"], uitslag["nep"]
    uitslag["herkenning"] = herkenning(echt["jaar_goed"], echt["jaar_geraden"], nep["jaar_goed"], nep["jaar_geraden"])
    uitslag["blind"] = uitslag["herkenning"]["blind"]
    uitslag["samenhang_boven_toeval"] = _boven_toeval(echt["een_dag"]) and not _boven_toeval(nep["een_dag"])
    uitslag["genoeg_geldig"] = all(
        deel["stukken"] > 0 and deel["geldig"] >= MIN_GELDIG * deel["stukken"] for deel in (echt, nep)
    )
    uitslag["aanwijzing"] = uitslag["genoeg_geldig"] and uitslag["blind"] and uitslag["samenhang_boven_toeval"]
    return uitslag


def _maat_tekst(maat: dict) -> str:
    if maat["t"] is None:
        return "te weinig geldige antwoorden"
    return f"{maat['samenhang']:+.4f} bij een standaardfout van {maat['standaardfout']:.4f} ({maat['t']:+.1f} keer)"


def samenvatting(model: str, proef: dict) -> str:
    regels = [f"Blinde proef van {model}:"]
    if proef["afgebroken"]:
        return "\n".join(regels + [f"  afgebroken na {len(proef['regels'])} stukken: {proef['afgebroken']}"])
    uitslag = proef["uitslag"]
    for soort, naam in (("echt", "echte stukken"), ("nep", "nepstukken")):
        deel = uitslag[soort]
        regels.append(
            f"  {naam}: {deel['geldig']} van {deel['stukken']} geldig beantwoord; samenhang met de dag erna "
            f"{_maat_tekst(deel['een_dag'])}, met vijf dagen erna {_maat_tekst(deel['vijf_dagen'])}; "
            f"vijf keer gevraagd: {deel['eens']} van {deel['vijf_keer']} eens; jaar goed geraden: "
            f"{deel['jaar_goed']} van {deel['jaar_geraden']}"
        )
    if not uitslag["genoeg_geldig"]:
        regels.append(f"  minder dan {MIN_GELDIG:.0%} van de echte of van de nepstukken is geldig beantwoord: geen uitslag")
        return "\n".join(regels)
    regels.append(
        "  blind genoeg: " + ("ja" if uitslag["blind"] else "nee, de proef telt niet")
        + "; aanwijzing voor grafiekgevoel: " + ("ja" if uitslag["aanwijzing"] else "nee")
    )
    return "\n".join(regels)
