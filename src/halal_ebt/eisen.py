"""De zes eisen als één toets, zoals ze in de voorregistraties staan.

Twee stappen, elk via het logboek: eerst aanmelden, dan draaien, dan de uitkomst
vastleggen, ook als ze tegenvalt.

* ``ontwikkeltoets``: eis 1, 2, 3 en 5 voor de hoofdvariant, en voor wie die haalt eis 4,
  het plateau. Draait alleen op data van vóór de kluis.
* ``kluistoets``: eis 6. Eén keer per hypothese, voor de instrumenten die de
  ontwikkeltoets haalden.

Wie één eis mist, stopt. Een poging met een uitkomst is definitief: wie dezelfde toets
nog eens vraagt, krijgt de uitkomst uit het logboek terug en geen nieuwe run.

De voorregistraties laten een paar dingen open, zoals wat "per jaar" precies betekent.
Hoe die hier zijn ingevuld, staat in ``UITWERKING`` en als notitie in het logboek, van
vóór de eerste test.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from statistics import NormalDist, fmean
from typing import Sequence

from .bewakers import ShariaBewaker
from .kern import UTC, Koers, Waarneming, tijd_naar_tekst, vaste_json, vingerafdruk
from .kluis import buiten_de_kluis, open_de_kluis
from .kosten import CRYPTO_LIMIETORDERS_VOORLOPIG, GEEN_KOSTEN, H1_ETC_MET_WISSELKOSTEN, Kostenmodel
from .logboek import KluisAlOpen, Logboek
from .maatstaven import totaalrendement, verschil
from .tijdmachine import Uitkomst, speel
from .wereld import Stand, Wereld
from .werker import laad_strategie

VASTHOUDEN = "halal_ebt.regels.tegenstanders:Vasthouden"
ONDERWERP_UITWERKING = "Uitwerking van de zes eisen"

UITWERKING = (
    "Een periode van jaar A tot en met jaar B loopt van 1 januari A, 00:00 UTC, tot 1 januari B+1, 00:00 UTC. "
    "Het begin telt mee, het eind niet. Een koers hoort bij de periode waarin ze sluit.",
    "De voorsprong is het totale rendement van de regel min dat van vasthouden over dezelfde run. Beide "
    "beginnen met hetzelfde bedrag in contanten op de eerste stap van de periode en zien dezelfde "
    "voorgeschiedenis.",
    "Per jaar: beide rendementen worden meetkundig omgerekend naar een jaar, met als looptijd de tijd tussen "
    "de eerste en de laatste stap gedeeld door 365,25 dagen. De voorsprong per jaar is het verschil.",
    "Een trade is één uitgevoerde order: een koop of een verkoop, geteld in de run over de hele "
    "ontwikkelperiode bij gewone kosten. Dat volgt uit de rekensom in C1, waar een wissel in ongeveer de helft "
    "van de weken genoeg is voor 100 trades.",
    "Een venster is gewonnen als de voorsprong groter is dan nul. Gelijk telt niet.",
    "Dubbele kosten: de kosten van handelen (commissie, spread, wisselkosten en vaste kosten per order) maal "
    "twee, voor de regel en voor vasthouden. De lopende kosten blijven gelijk. Dat is de strenge lezing, want "
    "lopende kosten drukken vasthouden altijd minstens zo hard als de regel.",
    "Eis 5: per kalenderdag in UTC het rendement van de regel min dat van vasthouden, over de hele "
    "ontwikkelperiode bij gewone kosten, gemeten van de laatste stand van de ene dag naar de laatste stand van "
    "de volgende dag waarop iets bekend werd. Het gemiddelde gedeeld door de standaardfout, zonder correctie "
    "voor samenhang tussen dagen.",
    "De volgorde: eerst de hoofdvariant op eis 1, 2, 3 en 5. Alleen wie die haalt, gaat door naar het plateau "
    "(eis 4, bij gewone kosten), en dat stopt bij de eerste variant zonder positieve voorsprong. De drempel van "
    "eis 5 blijft die voor het volle aantal vastgelegde pogingen. Een eis die apart beoordeeld wordt, zoals "
    "eis 1 van H1, houdt het plateau niet tegen maar de kluis wel.",
    "Een poging met een uitkomst is definitief. Opnieuw draaien kan alleen als een poging geen uitkomst kreeg, "
    "met de reden in het logboek. Dat telt als extra poging: de drempel van eis 5 wordt dan eenzijdig 5 procent "
    "gedeeld door het nieuwe aantal pogingen.",
    "De kluis gaat per hypothese één keer open, voor alle instrumenten tegelijk die de ontwikkeltoets haalden, "
    "en pas als elk instrument van de hypothese een oordeel heeft. De run begint met contanten op de eerste "
    "stap van de kluisperiode, met alles van daarvoor als voorgeschiedenis, bij gewone kosten. Eis 6 vergelijkt "
    "de voorsprong per jaar in de kluisperiode met die van de hoofdvariant in de ontwikkelperiode, zoals die in "
    "het logboek staat.",
    "De data moet de periode dekken: de eerste koers hooguit 14 dagen na het begin en de laatste hooguit 14 "
    "dagen voor het eind. Anders weigert de toets. Bij de kluis mag alleen het eind ontbreken, en alleen met de "
    "reden in het logboek.",
    "De data van vóór de kluis en de omstandigheden (kosten, uitvoerprijs, startkapitaal, afwikkeling en de "
    "instellingen van de regel) zijn bij elke variant en bij de kluistoets dezelfde als bij de hoofdvariant. "
    "Bij elke uitkomst staat de vingerafdruk van de data.",
)

_SPELING = 1e-12  # een voorsprong kleiner dan dit is afrondingsruis en telt als gelijk
_MARGE = timedelta(days=14)
_TIK = timedelta(microseconds=1)
_EENZIJDIG = 0.05


class ToetsGeweigerd(RuntimeError):
    """De toets begint niet: er ontbreekt iets dat vooraf geregeld moet zijn."""


# ------------------------------------------------------------------------- het plan


@dataclass(frozen=True)
class Toetsplan:
    """De toetsing van één hypothese, overgenomen uit haar voorregistratie."""

    hypothese: str
    regel: str  # "module:Klasse"
    knop: str  # de instelling waarin de varianten verschillen
    hoofdvariant: int
    plateau: tuple[int, ...]
    instrumenten: tuple[str, ...]
    ontwikkeling: tuple[int, int]  # eerste en laatste jaar
    kluis: tuple[int, int]
    vensterjaren: int
    vensters_nodig: int
    drempel: float  # eis 5
    min_trades: int | None  # None: eis 1 wordt buiten deze toets beoordeeld
    eis1_elders: str = ""  # hoe eis 1 dan wel beoordeeld wordt
    kosten: Kostenmodel | None = None  # als de voorregistratie de kosten vastlegt
    vooraf: tuple[str, ...] = ()  # keuzes die vóór de eerste test in het logboek moeten staan

    def __post_init__(self):
        if self.hoofdvariant in self.plateau or len(set(self.plateau)) != len(self.plateau):
            raise ValueError("elke variant komt één keer voor")
        if not self.instrumenten or len(set(self.instrumenten)) != len(self.instrumenten):
            raise ValueError("een plan heeft minstens één instrument, en elk één keer")
        if self.ontwikkeling[0] > self.ontwikkeling[1] or self.kluis[0] > self.kluis[1]:
            raise ValueError("een periode eindigt niet vóór haar begin")
        if self.kluis[0] != self.ontwikkeling[1] + 1:
            raise ValueError("de kluis begint in het jaar na de ontwikkelperiode")
        if not 1 <= self.vensters_nodig <= len(self.vensters()):
            raise ValueError("vensters_nodig past niet bij het aantal vensters")
        if self.min_trades is None and not self.eis1_elders:
            raise ValueError("zonder min_trades moet vaststaan hoe eis 1 wel beoordeeld wordt")

    @property
    def varianten(self) -> tuple[int, ...]:
        return (self.hoofdvariant, *self.plateau)

    @property
    def pogingen(self) -> int:
        """Het aantal pogingen waarop de drempel van eis 5 is berekend."""
        return len(self.instrumenten) * len(self.varianten)

    @property
    def kluis_begint(self) -> datetime:
        return datetime(self.kluis[0], 1, 1, tzinfo=UTC)

    def vensters(self) -> list[tuple[int, int]]:
        """Vensters van ``vensterjaren`` jaar, telkens een jaar opgeschoven."""
        eerste, laatste = self.ontwikkeling
        return [(jaar, jaar + self.vensterjaren - 1) for jaar in range(eerste, laatste - self.vensterjaren + 2)]


H1 = Toetsplan(
    hypothese="H1",
    regel="halal_ebt.regels.h1_trend:TrendPerMaand",
    knop="maanden",
    hoofdvariant=12,
    plateau=(9, 6),
    instrumenten=("goud", "zilver"),
    ontwikkeling=(2012, 2022),
    kluis=(2023, 2026),
    vensterjaren=3,
    vensters_nodig=6,
    drempel=2.39,
    min_trades=None,
    kosten=H1_ETC_MET_WISSELKOSTEN,
    eis1_elders=(
        "de regel haalt geen 100 trades en moet daarom ook werken op een brede groep andere grondstoffen; "
        "dat oordeel komt apart in het logboek"
    ),
    vooraf=("databron", "kosten", "eis 1"),
)

C1 = Toetsplan(
    hypothese="C1",
    regel="halal_ebt.regels.c1_weekmomentum:WeekMomentum",
    knop="weken",
    hoofdvariant=1,
    plateau=(2, 3, 4),
    instrumenten=("bitcoin", "ether"),
    ontwikkeling=(2019, 2024),
    kluis=(2025, 2026),
    vensterjaren=2,
    vensters_nodig=4,
    drempel=2.50,
    min_trades=100,
    kosten=CRYPTO_LIMIETORDERS_VOORLOPIG,
    vooraf=("databron",),
)


@dataclass(frozen=True)
class Speelveld:
    """De data en de omstandigheden van een toets. Voor de regel en voor vasthouden gelijk."""

    koersen: Sequence[Koers]
    waarnemingen: Sequence[Waarneming] = ()
    kosten: Kostenmodel = GEEN_KOSTEN
    sharia: ShariaBewaker | None = None
    uitvoerprijs: str = "open"
    startkapitaal: float = 1000.0
    instellingen: dict = field(default_factory=dict)  # extra knoppen van de regel
    verboden_paden: Sequence[str] = ()  # de mappen met data, die de regel niet mag openen


# ----------------------------------------------------------------------- de uitslag


@dataclass(frozen=True)
class Eis:
    nummer: int
    gehaald: bool | None  # None: (nog) niet beoordeeld
    uitleg: str


@dataclass(frozen=True)
class Uitslag:
    """Het oordeel over één instrument, opgebouwd uit wat er in het logboek staat."""

    titel: str
    stand: str  # niet getoetst, niet af, open, gezakt of gehaald
    eisen: tuple[Eis, ...] = ()
    opmerkingen: tuple[str, ...] = ()

    @property
    def gehaald(self) -> bool:
        return self.stand == "gehaald"

    @property
    def gezakt_op(self) -> list[int]:
        return [eis.nummer for eis in self.eisen if eis.gehaald is False]

    def als_tekst(self) -> str:
        woord = {True: "gehaald", False: "gezakt", None: "open"}
        regels = [self.titel]
        regels += [f"  eis {eis.nummer}  {woord[eis.gehaald]:<8} {eis.uitleg}" for eis in self.eisen]
        if self.gezakt_op:
            regels.append(f"Oordeel: gezakt op eis {_opsomming(self.gezakt_op)}.")
        else:
            regels.append(f"Oordeel: {self.stand}.")
        regels += [f"Let op: {opmerking}" for opmerking in self.opmerkingen]
        return "\n".join(regels)


def _opsomming(delen) -> str:
    delen = [str(deel) for deel in delen]
    return delen[0] if len(delen) == 1 else ", ".join(delen[:-1]) + " en " + delen[-1]


def _procent(deel: float) -> str:
    return f"{deel * 100:+.2f}".replace(".", ",") + "%"


def _komma(getal, cijfers: int = 2) -> str:
    return getal if isinstance(getal, str) else f"{getal:.{cijfers}f}".replace(".", ",")


# ------------------------------------------------------------------------- meten


def _periode(eerste_jaar: int, laatste_jaar: int) -> tuple[datetime, datetime]:
    """Begin (telt mee) en eind (telt niet mee) van een periode in hele jaren."""
    return datetime(eerste_jaar, 1, 1, tzinfo=UTC), datetime(laatste_jaar + 1, 1, 1, tzinfo=UTC)


def _dagtekst(eerste_jaar: int, laatste_jaar: int) -> tuple[str, str]:
    return f"{eerste_jaar}-01-01", f"{laatste_jaar}-12-31"


def _per_jaar(rendement: float, jaren: float) -> float:
    return (1.0 + rendement) ** (1.0 / jaren) - 1.0 if rendement > -1.0 else -1.0


def _dagrendementen(verloop: Sequence[Stand]) -> list[float]:
    """Het rendement per kalenderdag in UTC: van de laatste stand van de ene dag naar die van de volgende."""
    per_dag = {}
    for stand in verloop:
        per_dag[stand.tijd.astimezone(UTC).date()] = stand.waarde
    waarden = [per_dag[dag] for dag in sorted(per_dag)]
    return [nu / vorige - 1.0 for vorige, nu in zip(waarden, waarden[1:])]


def _getal(waarde: float):
    """Een getal voor het logboek. Oneindig past niet in JSON en gaat erin als tekst."""
    return waarde if abs(waarde) != float("inf") else ("inf" if waarde > 0 else "-inf")


def _data_afdruk(koersen: Sequence[Koers], waarnemingen: Sequence[Waarneming]) -> str:
    """De vingerafdruk van de data waarop een toets draait."""

    def tekst(moment):
        return None if moment is None else tijd_naar_tekst(moment)

    return vingerafdruk(
        vaste_json(
            {
                "koersen": [
                    [k.instrument, tekst(k.tijd), k.slot, k.open, tekst(k.opent), k.hoog, k.laag]
                    for k in sorted(koersen, key=lambda koers: (koers.instrument, koers.tijd))
                ],
                "waarnemingen": [
                    w.als_dict() for w in sorted(waarnemingen, key=lambda w: (w.bekend_op, w.reeks, w.periode))
                ],
            }
        )
    )


def _dekking(koersen: Sequence[Koers], begin: datetime, eind: datetime) -> tuple[str, str] | None:
    """Wat er aan de dekking van een periode ontbreekt, als (plek, uitleg), of ``None``."""
    binnen = [koers.tijd for koers in koersen if begin <= koers.tijd < eind]
    if len(binnen) < 3:
        return "leeg", f"{len(binnen)} koersen"
    if min(binnen) > begin + _MARGE:
        return "begin", f"de eerste koers is van {min(binnen):%Y-%m-%d}"
    if max(binnen) < eind - _MARGE:
        return "eind", f"de laatste koers is van {max(binnen):%Y-%m-%d}"
    return None


def _omstandigheden(veld: Speelveld) -> dict:
    """Alles behalve de data waaronder een toets draait. Moet tussen de stappen van een toets gelijk blijven."""
    toegestaan = None if veld.sharia is None else veld.sharia.toegestaan
    return {
        "kosten": asdict(veld.kosten),
        "uitvoerprijs": veld.uitvoerprijs,
        "startkapitaal": float(veld.startkapitaal),
        "afwikkel_koersen": 0 if veld.sharia is None else veld.sharia.afwikkel_koersen,
        "toegestaan": None if toegestaan is None else sorted(toegestaan),
        "instellingen": dict(veld.instellingen),
    }


@dataclass(frozen=True)
class _Meting:
    """Eén run van de regel naast één run van vasthouden, over dezelfde stappen."""

    regel: Uitkomst
    vast: Uitkomst

    @property
    def jaren(self) -> float:
        duur = self.regel.verloop[-1].tijd - self.regel.verloop[0].tijd
        return duur.total_seconds() / (365.25 * 86400.0)

    def cijfers(self) -> dict:
        rendement, vasthouden = totaalrendement(self.regel.verloop), totaalrendement(self.vast.verloop)
        return {
            "eerste": tijd_naar_tekst(self.regel.verloop[0].tijd),
            "laatste": tijd_naar_tekst(self.regel.verloop[-1].tijd),
            "rendement": rendement,
            "vasthouden": vasthouden,
            "voorsprong": rendement - vasthouden,
            "voorsprong_per_jaar": _per_jaar(rendement, self.jaren) - _per_jaar(vasthouden, self.jaren),
            "orders": len(self.regel.uitvoeringen),
            "retourtjes": sum(1 for uitvoering in self.regel.uitvoeringen if uitvoering.stuks < 0),
            "deel_van_de_tijd_belegd": fmean(stand.belegd for stand in self.regel.verloop),
            "dossier": self.regel.stappen[-1]["dossier"],
        }


class _Opstelling:
    """Alles wat nodig is om één instrument van één plan te laten spelen."""

    def __init__(self, plan, instrument, veld, koersen, waarnemingen, *, apart_proces, logmap):
        self.plan, self.instrument, self.veld = plan, instrument, veld
        self.koersen, self.waarnemingen = list(koersen), list(waarnemingen)
        self.apart_proces = apart_proces
        self.logmap = None if logmap is None else Path(logmap)

    def instellingen(self, waarde: int) -> dict:
        return {**self.veld.instellingen, "instrument": self.instrument, self.plan.knop: waarde}

    def wereld(self, kosten: Kostenmodel, begin: datetime, eind: datetime) -> Wereld:
        return Wereld(
            self.koersen,
            self.waarnemingen,
            startkapitaal=self.veld.startkapitaal,
            kosten=kosten,
            sharia=self.veld.sharia,
            uitvoerprijs=self.veld.uitvoerprijs,
            begin=begin,
            eind=eind - _TIK,
        )

    def proef(self, perioden, *, eind_mag_ontbreken: bool = False) -> bool:
        """Loop alles na wat mis kan gaan vóórdat er een poging in het logboek komt.

        Geeft terug of de data vóór het eind van een periode ophoudt. Dat mag alleen als
        ``eind_mag_ontbreken`` aan staat.
        """
        ingekort = False
        for begin, eind in perioden:
            gat = _dekking(self.koersen, begin, eind)
            if gat is not None and gat[0] == "eind" and eind_mag_ontbreken:
                ingekort = True
            elif gat is not None:
                raise ToetsGeweigerd(
                    f"de data van {self.instrument} dekt {begin:%Y-%m-%d} tot {eind:%Y-%m-%d} niet: {gat[1]}"
                )
            self.wereld(self.veld.kosten, begin, eind)  # weigert onbruikbare koersen
        for waarde in self.plan.varianten:
            laad_strategie(self.plan.regel)(**self.instellingen(waarde))  # weigert ongeldige instellingen
        return ingekort

    def meet(self, waarde: int, kosten: Kostenmodel, begin: datetime, eind: datetime, naam: str) -> _Meting:
        logpad = None
        if self.logmap is not None:
            self.logmap.mkdir(parents=True, exist_ok=True)
            logpad = self.logmap / (re.sub(r"[^A-Za-z0-9_.-]", "_", naam) + ".jsonl")
        regel = speel(
            self.wereld(kosten, begin, eind),
            self.plan.regel,
            self.instellingen(waarde),
            apart_proces=self.apart_proces,
            logpad=logpad,
            verboden_paden=self.veld.verboden_paden,
        )
        vast = speel(
            self.wereld(kosten, begin, eind), VASTHOUDEN, {"instrument": self.instrument}, apart_proces=False
        )
        if [stand.tijd for stand in regel.verloop] != [stand.tijd for stand in vast.verloop]:
            raise RuntimeError("de regel en vasthouden liepen niet over dezelfde stappen")
        return _Meting(regel, vast)


# ---------------------------------------------------------------- lezen in het logboek


def _ontwikkelpogingen(regels: list[dict], plan: Toetsplan) -> list[dict]:
    return [
        regel
        for regel in regels
        if regel["soort"] == "poging"
        and regel["inhoud"]["hypothese"] == plan.hypothese
        and not regel["inhoud"].get("kluis")
    ]


def _uitkomsten(regels: list[dict]) -> dict[int, dict]:
    return {r["inhoud"]["poging"]: r["inhoud"]["uitkomst"] for r in regels if r["soort"] == "uitkomst"}


def _laatste(regels: list[dict], plan: Toetsplan, instrument: str, waarde: int):
    """De laatste aangemelde poging voor deze variant van dit instrument, met haar uitkomst."""
    passend = [
        poging
        for poging in _ontwikkelpogingen(regels, plan)
        if poging["inhoud"]["variant"].get("instrument") == instrument
        and poging["inhoud"]["variant"].get(plan.knop) == waarde
    ]
    if not passend:
        return None, None
    return passend[-1], _uitkomsten(regels).get(passend[-1]["nr"])


def _los_oordeel(regels: list[dict], plan: Toetsplan, eis: int) -> dict | None:
    for regel in regels:
        inhoud = regel["inhoud"]
        if regel["soort"] == "oordeel" and inhoud["hypothese"] == plan.hypothese and inhoud["eis"] == eis:
            return inhoud
    return None


def _stand(plan: Toetsplan, instrument: str, regels: list[dict]):
    """Waar staat dit instrument? Geeft (stand, uitkomst hoofdvariant, uitkomsten plateau)."""
    poging, hoofd = _laatste(regels, plan, instrument, plan.hoofdvariant)
    plateau: dict[int, dict] = {}
    if poging is None:
        return "niet getoetst", None, plateau
    if hoofd is None:
        return "niet af", None, plateau
    if not hoofd["door"]:
        return "gezakt", hoofd, plateau
    for waarde in plan.plateau:
        _, uitkomst = _laatste(regels, plan, instrument, waarde)
        if uitkomst is None:
            return "niet af", hoofd, plateau
        plateau[waarde] = uitkomst
        if not uitkomst["door"]:
            return "gezakt", hoofd, plateau
    if hoofd["eisen"]["1"] is None:
        los = _los_oordeel(regels, plan, 1)
        if los is None:
            return "open", hoofd, plateau
        if not los["gehaald"]:
            return "gezakt", hoofd, plateau
    return "gehaald", hoofd, plateau


def _drempel(plan: Toetsplan, regels: list[dict]) -> float:
    """De drempel van eis 5. Elke herhaalde poging telt mee en maakt hem strenger."""
    extra = sum(1 for poging in _ontwikkelpogingen(regels, plan) if poging["inhoud"].get("toelichting"))
    if not extra:
        return plan.drempel
    return max(plan.drempel, NormalDist().inv_cdf(1.0 - _EENZIJDIG / (plan.pogingen + extra)))


def _controleer_vooraf(plan: Toetsplan, veld: Speelveld, logboek: Logboek) -> list[dict]:
    problemen = logboek.controleer()
    if problemen:
        raise ToetsGeweigerd("het logboek klopt niet: " + "; ".join(problemen))
    regels = logboek.regels()
    if not any(r["soort"] == "hypothese" and r["inhoud"]["hypothese"] == plan.hypothese for r in regels):
        raise ToetsGeweigerd(f"{plan.hypothese} staat niet in het logboek: eerst opschrijven, dan testen")
    ontbreekt = [onderwerp for onderwerp in plan.vooraf if onderwerp not in logboek.vastgelegd(plan.hypothese)]
    if ontbreekt:
        raise ToetsGeweigerd(
            f"vóór de eerste test van {plan.hypothese} moet in het logboek staan: {_opsomming(ontbreekt)}"
        )
    if plan.kosten is not None and veld.kosten != plan.kosten:
        raise ToetsGeweigerd(f"de voorregistratie van {plan.hypothese} legt de kosten vast op: {plan.kosten.naam}")
    return regels


# -------------------------------------------------------------------- de ontwikkeltoets


def ontwikkeltoets(
    plan: Toetsplan,
    instrument: str,
    veld: Speelveld,
    logboek: Logboek,
    *,
    apart_proces: bool = True,
    logmap: str | Path | None = None,
    herhaling: str | None = None,
) -> Uitslag:
    """Toets één instrument op de ontwikkelperiode: eis 1, 2, 3 en 5, en daarna het plateau.

    Elke variant wordt aangemeld in het logboek vóórdat ze draait, en haar uitkomst komt
    erachteraan. Varianten die al een uitkomst hebben, draaien niet opnieuw. ``herhaling``
    is de reden om een poging over te doen die geen uitkomst kreeg; zonder reden weigert
    de toets. ``logmap`` is de map waar van elke run van de regel het logbestand komt.
    Met ``apart_proces=False`` telt de uitkomst niet als bewijs.
    """
    if instrument not in plan.instrumenten:
        raise ToetsGeweigerd(f"{instrument} hoort niet bij {plan.hypothese}: {_opsomming(plan.instrumenten)}")
    _controleer_vooraf(plan, veld, logboek)

    begin, eind = _periode(*plan.ontwikkeling)
    koersen, waarnemingen = buiten_de_kluis(
        [koers for koers in veld.koersen if koers.instrument == instrument], veld.waarnemingen, plan.kluis_begint
    )
    afdruk, omstandigheden = _data_afdruk(koersen, waarnemingen), _omstandigheden(veld)
    opstelling = _Opstelling(plan, instrument, veld, koersen, waarnemingen, apart_proces=apart_proces, logmap=logmap)
    vensters = [(jaren, _periode(*jaren)) for jaren in plan.vensters()]
    opstelling.proef([(begin, eind)] + [periode for _, periode in vensters])

    def meld_aan(waarde: int) -> tuple[dict | None, int]:
        """De uitkomst die er al is, of anders ``None`` met het nummer van een nieuw aangemelde poging."""
        poging, uitkomst = _laatste(logboek.regels(), plan, instrument, waarde)
        if uitkomst is not None:
            if uitkomst["data"] != afdruk or uitkomst["omstandigheden"] != omstandigheden:
                raise ToetsGeweigerd(
                    f"de data of de omstandigheden van {instrument} zijn veranderd sinds poging {poging['nr']}; "
                    "die uitkomst blijft staan"
                )
            return uitkomst, poging["nr"]
        if poging is not None and not herhaling:
            raise ToetsGeweigerd(
                f"poging {poging['nr']} ({plan.knop} {waarde}, {instrument}) heeft geen uitkomst. Opnieuw draaien "
                "telt als extra poging en kan alleen met de reden erbij: herhaling='...'"
            )
        nieuw = logboek.registreer_poging(
            plan.hypothese,
            {plan.knop: waarde, "instrument": instrument},
            *_dagtekst(*plan.ontwikkeling),
            toelichting=herhaling if poging is not None else None,
        )
        return None, nieuw["nr"]

    def naam(nummer: int, deel: str) -> str:
        return f"{plan.hypothese}-poging{nummer}-{instrument}-{deel}"

    # De hoofdvariant: eis 1, 2, 3 en 5.
    hoofd, nummer = meld_aan(plan.hoofdvariant)
    if hoofd is None:
        waarde = plan.hoofdvariant
        heel = opstelling.meet(waarde, veld.kosten, begin, eind, naam(nummer, "heel"))
        dubbel = opstelling.meet(waarde, veld.kosten.handel_maal(2), begin, eind, naam(nummer, "dubbele-kosten"))
        per_venster = []
        for (eerste, laatste), (van, tot) in vensters:
            deel = f"venster-{eerste}-{laatste}"
            cijfers = opstelling.meet(waarde, veld.kosten, van, tot, naam(nummer, deel)).cijfers()
            per_venster.append(
                {
                    "jaren": [eerste, laatste],
                    "voorsprong": cijfers["voorsprong"],
                    "gewonnen": cijfers["voorsprong"] > _SPELING,
                    "dossier": cijfers["dossier"],
                }
            )
        per_dag = verschil(_dagrendementen(heel.regel.verloop), _dagrendementen(heel.vast.verloop))
        drempel = _drempel(plan, logboek.regels())
        cijfers, cijfers_dubbel = heel.cijfers(), dubbel.cijfers()
        gewonnen = sum(1 for venster in per_venster if venster["gewonnen"])
        eisen = {
            "1": None if plan.min_trades is None else cijfers["orders"] >= plan.min_trades,
            "2": gewonnen >= plan.vensters_nodig,
            "3": cijfers_dubbel["voorsprong"] > _SPELING,
            "5": per_dag.t > drempel,
        }
        hoofd = {
            "toets": "ontwikkeling",
            "instrument": instrument,
            "data": afdruk,
            "omstandigheden": omstandigheden,
            "apart_proces": apart_proces,
            **cijfers,
            "dubbele_kosten": {
                sleutel: cijfers_dubbel[sleutel] for sleutel in ("rendement", "vasthouden", "voorsprong", "dossier")
            },
            "vensters": per_venster,
            "vensters_gewonnen": gewonnen,
            "dagen": per_dag.aantal,
            "gemiddeld_per_dag": per_dag.gemiddeld,
            "standaardfout": per_dag.standaardfout,
            "t": _getal(per_dag.t),
            "drempel": drempel,
            "eisen": eisen,
            "door": all(gehaald is not False for gehaald in eisen.values()),
        }
        logboek.registreer_uitkomst(nummer, hoofd)

    # Het plateau: eis 4. Alleen voor wie tot hier alles haalde, en tot de eerste misser.
    if hoofd["door"]:
        for waarde in plan.plateau:
            uitkomst, nummer = meld_aan(waarde)
            if uitkomst is None:
                cijfers = opstelling.meet(waarde, veld.kosten, begin, eind, naam(nummer, "heel")).cijfers()
                gehaald = cijfers["voorsprong"] > _SPELING
                uitkomst = {
                    "toets": "plateau",
                    "instrument": instrument,
                    "data": afdruk,
                    "omstandigheden": omstandigheden,
                    "apart_proces": apart_proces,
                    **cijfers,
                    "eisen": {"4": gehaald},
                    "door": gehaald,
                }
                logboek.registreer_uitkomst(nummer, uitkomst)
            if not uitkomst["door"]:
                break

    return uitslag_ontwikkeling(plan, instrument, logboek)


def uitslag_ontwikkeling(plan: Toetsplan, instrument: str, logboek: Logboek) -> Uitslag:
    """Het oordeel over de ontwikkeltoets van één instrument, zoals het in het logboek staat."""
    regels = logboek.regels()
    stand, hoofd, plateau = _stand(plan, instrument, regels)
    titel = f"{plan.hypothese}, {instrument}: ontwikkelperiode {plan.ontwikkeling[0]} tot en met {plan.ontwikkeling[1]}"
    if hoofd is None:
        return Uitslag(titel, stand)

    if hoofd["eisen"]["1"] is not None:
        eis1 = Eis(1, hoofd["eisen"]["1"], f"{hoofd['orders']} trades, nodig: minstens {plan.min_trades}")
    else:
        los = _los_oordeel(regels, plan, 1)
        if los is None:
            eis1 = Eis(1, None, f"{hoofd['orders']} trades; {plan.eis1_elders}")
        else:
            eis1 = Eis(1, los["gehaald"], f"{hoofd['orders']} trades; apart beoordeeld: {los['toelichting']}")

    if not hoofd["door"]:
        eis4 = Eis(4, None, "niet meer getoetst: wie één eis mist, stopt")
    else:
        delen = [f"{waarde} {plan.knop} {_procent(uitkomst['voorsprong'])}" for waarde, uitkomst in plateau.items()]
        if any(not uitkomst["door"] for uitkomst in plateau.values()):
            gehaald = False
        else:
            gehaald = True if len(plateau) == len(plan.plateau) else None
        eis4 = Eis(4, gehaald, ("voorsprong met " + _opsomming(delen)) if delen else "nog niet gedraaid")

    eisen = (
        eis1,
        Eis(
            2,
            hoofd["eisen"]["2"],
            f"{hoofd['vensters_gewonnen']} van de {len(hoofd['vensters'])} vensters beter dan vasthouden, "
            f"nodig: {plan.vensters_nodig}",
        ),
        Eis(3, hoofd["eisen"]["3"], f"voorsprong bij dubbele kosten {_procent(hoofd['dubbele_kosten']['voorsprong'])}"),
        eis4,
        Eis(5, hoofd["eisen"]["5"], f"t = {_komma(hoofd['t'])}, nodig: boven {_komma(hoofd['drempel'])}"),
    )
    opmerkingen = []
    if not hoofd["apart_proces"] or any(not uitkomst["apart_proces"] for uitkomst in plateau.values()):
        opmerkingen.append("gedraaid zonder apart proces voor de regel; dat telt niet als bewijs.")
    return Uitslag(titel, stand, eisen, tuple(opmerkingen))


def leg_oordeel_vast(logboek: Logboek, plan: Toetsplan, eis: int, gehaald: bool, toelichting: str) -> dict:
    """Leg het oordeel vast over een eis die buiten deze toets valt, zoals eis 1 van H1.

    Dat kan één keer: ook dit oordeel is definitief.
    """
    if eis != 1 or plan.min_trades is not None:
        raise ToetsGeweigerd(f"eis {eis} van {plan.hypothese} wordt door de toets zelf beoordeeld")
    if not toelichting.strip():
        raise ToetsGeweigerd("een oordeel zonder toelichting is geen oordeel")
    if _los_oordeel(logboek.regels(), plan, eis) is not None:
        raise ToetsGeweigerd(f"eis {eis} van {plan.hypothese} heeft al een oordeel")
    inhoud = {"hypothese": plan.hypothese, "eis": eis, "gehaald": bool(gehaald), "toelichting": toelichting}
    return logboek.voeg_toe("oordeel", inhoud)


# ------------------------------------------------------------------------ de kluistoets


def kluistoets(
    plan: Toetsplan,
    veld: Speelveld,
    logboek: Logboek,
    *,
    apart_proces: bool = True,
    logmap: str | Path | None = None,
    onvolledig: str | None = None,
) -> dict[str, Uitslag]:
    """Open de kluis voor deze hypothese en toets eis 6. Dat kan één keer.

    De toets begint pas als elk instrument van het plan een oordeel heeft over de
    ontwikkelperiode, en draait alleen voor de instrumenten die daar alles haalden.
    ``onvolledig`` is de reden om te toetsen terwijl de data de kluisperiode nog niet tot
    het eind dekt; zonder reden weigert de toets dan.
    """
    regels = _controleer_vooraf(plan, veld, logboek)
    eerdere = [poging for poging in logboek.pogingen(plan.hypothese) if poging["inhoud"].get("kluis")]
    if eerdere:
        if eerdere[0]["nr"] in _uitkomsten(regels):
            return uitslag_kluis(plan, logboek)
        raise KluisAlOpen(
            f"de kluis van {plan.hypothese} is geopend in poging {eerdere[0]['nr']}, maar die heeft geen "
            "uitkomst. Een tweede keer openen kan niet vanuit de code: leg eerst in het logboek vast wat er "
            "gebeurd is."
        )

    standen = {instrument: _stand(plan, instrument, regels) for instrument in plan.instrumenten}
    niet_af = [i for i, (stand, _, _) in standen.items() if stand in ("niet getoetst", "niet af")]
    if niet_af:
        raise ToetsGeweigerd(
            f"de kluis gaat maar één keer open: maak eerst de ontwikkeltoets af voor {_opsomming(niet_af)}"
        )
    nog_open = [i for i, (stand, _, _) in standen.items() if stand == "open"]
    if nog_open:
        raise ToetsGeweigerd(f"eis 1 van {plan.hypothese} heeft nog geen oordeel: {plan.eis1_elders}")
    door = [i for i, (stand, _, _) in standen.items() if stand == "gehaald"]
    if not door:
        raise ToetsGeweigerd(
            f"geen enkel instrument van {plan.hypothese} haalde de ontwikkeltoets: de kluis blijft dicht"
        )

    begin, eind = _periode(*plan.kluis)
    omstandigheden = _omstandigheden(veld)
    opstellingen, ingekort = {}, False
    for instrument in door:
        koersen = [koers for koers in veld.koersen if koers.instrument == instrument]
        vroeger = buiten_de_kluis(koersen, veld.waarnemingen, plan.kluis_begint)
        eerder = standen[instrument][1]
        if _data_afdruk(*vroeger) != eerder["data"] or omstandigheden != eerder["omstandigheden"]:
            raise ToetsGeweigerd(
                f"de data van vóór de kluis of de omstandigheden van {instrument} zijn veranderd sinds de "
                "ontwikkeltoets"
            )
        gat = _dekking(koersen, begin, eind)
        if gat is not None and gat[0] == "eind" and not onvolledig:
            raise ToetsGeweigerd(
                f"de data van {instrument} dekt de kluisperiode niet tot het eind: {gat[1]}. De kluis gaat één "
                "keer open: wacht tot de periode af is, of geef de reden mee met onvolledig='...'"
            )
        opstelling = _Opstelling(
            plan, instrument, veld, koersen, veld.waarnemingen, apart_proces=apart_proces, logmap=logmap
        )
        ingekort = opstelling.proef([(begin, eind)], eind_mag_ontbreken=True) or ingekort
        opstellingen[instrument] = opstelling

    poging = open_de_kluis(
        logboek,
        plan.hypothese,
        {plan.knop: plan.hoofdvariant, "instrumenten": door},
        *_dagtekst(*plan.kluis),
        toelichting=onvolledig if ingekort else None,
    )
    per_instrument = {}
    for instrument, opstelling in opstellingen.items():
        naam = f"{plan.hypothese}-poging{poging['nr']}-{instrument}-kluis"
        cijfers = opstelling.meet(plan.hoofdvariant, veld.kosten, begin, eind, naam).cijfers()
        toen = standen[instrument][1]["voorsprong_per_jaar"]
        per_jaar = cijfers["voorsprong_per_jaar"]
        gehaald = per_jaar > _SPELING and per_jaar >= 0.5 * toen
        per_instrument[instrument] = {
            **cijfers,
            "data": _data_afdruk(opstelling.koersen, opstelling.waarnemingen),
            "ontwikkeling_per_jaar": toen,
            "eisen": {"6": gehaald},
            "door": gehaald,
        }
    uitkomst = {
        "toets": "kluis",
        "omstandigheden": omstandigheden,
        "apart_proces": apart_proces,
        "instrumenten": per_instrument,
        "niet_getoetst": [instrument for instrument in plan.instrumenten if instrument not in door],
    }
    logboek.registreer_uitkomst(poging["nr"], uitkomst)
    return uitslag_kluis(plan, logboek)


def uitslag_kluis(plan: Toetsplan, logboek: Logboek) -> dict[str, Uitslag]:
    """Het oordeel over eis 6 per instrument, zoals het in het logboek staat."""
    regels = logboek.regels()
    pogingen = [poging for poging in logboek.pogingen(plan.hypothese) if poging["inhoud"].get("kluis")]
    uitkomst = _uitkomsten(regels).get(pogingen[0]["nr"]) if pogingen else None
    uitslagen = {}
    for instrument in plan.instrumenten:
        titel = f"{plan.hypothese}, {instrument}: de kluis, {plan.kluis[0]} tot en met {plan.kluis[1]}"
        if uitkomst is None:
            uitslagen[instrument] = Uitslag(titel, "niet af" if pogingen else "niet getoetst")
            continue
        cijfers = uitkomst["instrumenten"].get(instrument)
        if cijfers is None:
            uitslagen[instrument] = Uitslag(
                titel, "gezakt", opmerkingen=("niet in de kluis getoetst: gezakt in de ontwikkelperiode.",)
            )
            continue
        uitleg = (
            f"voorsprong per jaar {_procent(cijfers['voorsprong_per_jaar'])} in de kluis tegen "
            f"{_procent(cijfers['ontwikkeling_per_jaar'])} in de ontwikkelperiode, van {cijfers['eerste'][:10]} "
            f"tot en met {cijfers['laatste'][:10]}"
        )
        opmerkingen = []
        if not uitkomst["apart_proces"]:
            opmerkingen.append("gedraaid zonder apart proces voor de regel; dat telt niet als bewijs.")
        if pogingen[0]["inhoud"].get("toelichting"):
            opmerkingen.append(f"de kluisperiode was niet af: {pogingen[0]['inhoud']['toelichting']}")
        uitslagen[instrument] = Uitslag(
            titel, "gehaald" if cijfers["door"] else "gezakt", (Eis(6, cijfers["door"], uitleg),), tuple(opmerkingen)
        )
    return uitslagen
