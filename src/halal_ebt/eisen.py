"""De zes eisen als één toets, zoals ze in de voorregistraties staan.

Twee stappen, elk via het logboek: eerst aanmelden, dan draaien, dan de uitkomst
vastleggen, ook als ze tegenvalt.

* ``ontwikkeltoets``: eis 1, 2, 3 en 5 voor de hoofdvariant, en voor wie die haalt eis 4,
  het plateau. Draait alleen op data van vóór de kluis.
* ``kluistoets``: eis 6. Eén keer per hypothese, voor de instrumenten die de
  ontwikkeltoets haalden.

Een trage regel, zoals H1, haalt geen 100 trades. Voor zo'n regel beoordeelt
``groepstoets`` eis 1: werkt hij ook op een brede groep andere instrumenten? De groep en
de maat liggen vast vóór de eerste test, met ``groepskeuze``.

Een regel die tussen twee instrumenten wisselt, zoals H2, speelt op een paar. Dat staat
in het plan als één naam, ``"eerste/tweede"``. De regel speelt dan in een wereld met
allebei, en de maat is het eerste vasthouden: bij ``"goud/zilver"`` is dat goud.

Wie één eis mist, stopt. Een poging met een uitkomst is definitief: wie dezelfde toets
nog eens vraagt, krijgt de uitkomst uit het logboek terug en geen nieuwe run.

De voorregistraties laten een paar dingen open, zoals wat "per jaar" precies betekent.
Hoe die hier zijn ingevuld, staat in ``UITWERKING`` en als notitie in het logboek, van
vóór de eerste test. Wat op de groep als werken telt, staat in ``GROEPSMAAT``.

Een plan kiest zijn lat. ``"rendement"`` is de lat van H1, H2 en C1: meer overhouden dan
vasthouden. ``"rust"`` is de lat voor geld dat op elk moment opneembaar moet zijn:
ongeveer het rendement van vasthouden, met duidelijk kleinere dalen. Wat dat precies
betekent, staat in ``RUSTLAT`` en gaat met ``latkeuze`` het logboek in vóór de eerste test.
"""

from __future__ import annotations

import math
import random
import re
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from statistics import NormalDist, fmean, stdev
from typing import Sequence

from .bewakers import ShariaBewaker
from .kern import UTC, Koers, Waarneming, leden, tijd_naar_tekst, vaste_json, vingerafdruk
from .kluis import buiten_de_kluis, open_de_kluis
from .kosten import CRYPTO_LIMIETORDERS_VOORLOPIG, GEEN_KOSTEN, H1_ETC_MET_WISSELKOSTEN, Kostenmodel
from .logboek import KluisAlOpen, Logboek
from .maatstaven import Verschil, grootste_terugval, totaalrendement, verschil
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

ONDERWERP_EIS1 = "eis 1"
GROEP_MINSTENS = 12  # met minder instrumenten is een groep niet breed
GROEP_TRADES = 100  # eis 1, letterlijk: zoveel orders levert de groep samen op
GROEP_BEURTEN = 199  # zo vaak speelt de regel op een toevalsversie van de groep

GROEPSMAAT = (
    "De groepstoets beoordeelt eis 1 voor een regel die zelf geen 100 trades haalt: werkt hij ook op een brede "
    "groep andere instrumenten? De groep ligt vast vóór de eerste test en telt minstens 12 instrumenten. Geen "
    "daarvan is een instrument van de hypothese zelf.",
    "De groepstoets komt na de ontwikkeltoets op de eigen instrumenten, en alleen als minstens één daarvan "
    "verder alles haalde. De hoofdvariant van de regel speelt op elk instrument van de groep afzonderlijk, over "
    "de hele ontwikkelperiode, naast vasthouden. Kosten, uitvoerprijs, startkapitaal, afwikkeling en "
    "instellingen zijn die van de ontwikkeltoets. Alleen de lijst met toegestane instrumenten mag afwijken: de "
    "groep dient als bewijs en niet om in te handelen. Alleen data van vóór de kluis doet mee, en elk "
    "instrument moet de ontwikkelperiode dekken.",
    "Onderdeel a, genoeg trades: de runs van de regel op de groep leveren samen minstens 100 uitgevoerde orders "
    "op. Haalt de groep dat niet, dan is eis 1 gemist en vervalt onderdeel b.",
    "Onderdeel b, de richting. Vasthouden is hier de verkeerde maat: in een dalende markt wint elke regel die "
    "een deel van de tijd contant staat, ook zonder iets te voorspellen (Aronson 2007 over positievoorkeur; "
    "Huang, Li, Wang en Zhou 2020 over tijdreeksmomentum zonder voorspelbaarheid). Een regel die op het verleden "
    "van de koers vaart, beweert te weten welke kant de koers daarna op gaat. Onderdeel b vraagt daarom twee "
    "dingen: was de regel op de goede dagen belegd, en is dat meer dan het toeval ook oplevert?",
    "De score meet het eerste. Per instrument en per kalenderdag in UTC: het rendement van de regel bij gewone "
    "kosten, van de laatste stand van de ene dag naar de laatste stand van de volgende, min wat hetzelfde "
    "belegde deel zonder keuze van moment had opgeleverd. Dat is het rendement van het instrument over dezelfde "
    "dag (slot op slot; op een dag zonder nieuwe koers is dat nul), maal het deel van het vermogen dat de regel "
    "gemiddeld belegd had aan het eind van de dag ervoor. Zo telt niet mee hoe vaak de regel belegd was, alleen "
    "wanneer. De score van een instrument is het gemiddelde van dat verschil over de dagen, gedeeld door de "
    "standaardafwijking van het dagrendement van het instrument in de echte ontwikkelperiode (slot op slot), "
    "zodat een wild instrument niet zwaarder telt dan een rustig. De score van de groep is het gemiddelde over "
    "de instrumenten.",
    "Kop of munt meet het tweede. Voor elke dag van de ontwikkelperiode beslist het toeval of de koersbeweging "
    "van die dag gespiegeld wordt. Een dag is een kalenderdag in UTC waarop minstens één instrument van de groep "
    "een koers heeft, en de worp geldt voor alle instrumenten tegelijk. De beweging van een koers is de "
    "logaritme van zijn slot gedeeld door het slot ervoor. Spiegelen gebeurt rond de gemiddelde beweging van het "
    "instrument in de ontwikkelperiode: wat zoveel boven dat gemiddelde lag, komt er evenveel onder. Opening, "
    "hoog en laag spiegelen mee. Zo blijft per instrument van elke beweging gelijk hoe ver ze van dat gemiddelde "
    "af lag en wanneer ze viel, en blijft de richting van de koers over de hele periode in doorsnee dezelfde. "
    "Onrustige en rustige tijden blijven waar ze waren, en tussen de instrumenten blijft bij elkaar wat op "
    "dezelfde dag gebeurde. Alleen of een dag mee- of tegenviel, is toeval geworden. Wat vóór de "
    "ontwikkelperiode ligt en wat geen koers is, blijft zoals het was. De aanname: als er niets te voorspellen "
    "valt, is een dag boven het gemiddelde even waarschijnlijk als een dag die er evenveel onder blijft.",
    "De regel speelt op 199 van zulke toevalsversies van de groep. Beurt n gebruikt de toevalsgenerator van "
    "Python (random.Random) met als zaad de tekst 'hypothese:eis 1:n', met de naam van de hypothese en n van 1 "
    "tot en met 199: elke dag krijgt in kalendervolgorde een toevalsgetal tussen 0 en 1, en een dag met een "
    "getal onder een half wordt gespiegeld. Onderdeel b is gehaald als hooguit 9 van de 199 een groepsscore "
    "halen die minstens zo hoog is als die op de echte koersen. Dat is eenzijdig 5 procent: (9 + 1) / (199 + 1).",
    "De toevalsversies spelen in het proces van de toets zelf, zonder het aparte proces voor de regel. Vóór en "
    "na die beurten speelt de regel daar ook de echte koersen na, en dat moet precies het verloop van de echte "
    "run geven. Anders krijgt de poging geen uitkomst.",
    "Eis 1 is gehaald als onderdeel a en onderdeel b allebei gehaald zijn. De groepstoets wordt aangemeld "
    "vóór ze draait en haar uitkomst is definitief. Ze kan de hypothese alleen laten zakken en telt daarom niet "
    "mee in het aantal pogingen waarop de drempel van eis 5 berust. Een herhaling na een poging zonder "
    "uitkomst kan alleen met de reden erbij en maakt onderdeel b strenger: de 5 procent wordt gedeeld door het "
    "aantal aangemelde groepstoetsen, dus bij twee aanmeldingen mogen hooguit 4 van de 199 minstens zo goed "
    "zijn.",
)

ONDERWERP_LAT = "lat"
LAT_RENDEMENT = "rendement"  # meer overhouden dan vasthouden: de lat van H1, H2 en C1
LAT_RUST = "rust"  # ongeveer het rendement van vasthouden, met duidelijk kleinere dalen
RUST_BEHOUD = 0.75  # zoveel van het rendement van vasthouden moet minstens overblijven
RUST_TERUGVAL = 2.0 / 3.0  # zo groot mag de diepste val hooguit zijn, als deel van die van vasthouden

RUSTLAT = (
    "De lat 'rust' is voor geld dat op elk moment opneembaar moet zijn. Wie op een willekeurig moment moet "
    "verkopen, heeft het meeste last van een diep dal. De regel hoeft daarom niet meer over te houden dan "
    "vasthouden. Hij moet ongeveer hetzelfde overhouden, met duidelijk kleinere dalen.",
    "Een run is rustig als twee dingen allebei waar zijn. Behoud: het totale rendement van de regel na kosten is "
    "minstens 75 procent van dat van vasthouden over dezelfde run; maakte vasthouden verlies, dan mag de regel "
    "niet meer verliezen dan vasthouden. Terugval: de diepste val van de regel vanaf een eerdere top is hooguit "
    "twee derde van die van vasthouden over dezelfde run, gemeten op elke stand van de run. Had vasthouden geen "
    "val, dan is de run niet rustig.",
    "Eis 2: een venster is gewonnen als de run van de regel in dat venster rustig is. Eis 3: de run over de hele "
    "ontwikkelperiode bij dubbele kosten is rustig. Eis 4: de run van elke buurvariant over de hele "
    "ontwikkelperiode is rustig. Eis 6: de run van de hoofdvariant over de kluisperiode is rustig.",
    "Eis 5. Kleinere dalen krijgt elke regel cadeau die een deel van de tijd contant staat, ook een regel die "
    "niets weet (Aronson 2007 over positievoorkeur). De toets op toeval vergelijkt de regel daarom niet met "
    "vasthouden maar met hetzelfde belegde deel zonder keuze van moment: per kalenderdag in UTC het rendement van "
    "de regel bij gewone kosten, min het rendement van het instrument over die dag (slot op slot; zonder nieuwe "
    "koers nul) maal het deel van het vermogen dat de regel gemiddeld belegd had aan het eind van de dag ervoor. "
    "Het gemiddelde van dat verschil over de hele ontwikkelperiode, gedeeld door de standaardfout, moet boven de "
    "drempel van het plan liggen. Dat is de maat van de groepstoets, hier op het eigen instrument.",
    "Eis 1 blijft zoals hij was. Deze lat past nog niet op een paar: de maat van eis 5 vraagt één instrument.",
    "De getallen (75 procent en twee derde) zijn op 10 december 2026 gekozen, zonder dat er een regel op had "
    "gedraaid, en zijn nog niet op kunstmatige markten geijkt. Een plan kiest zijn lat vóór de eerste test en "
    "kan daarna niet wisselen. De uitkomsten van H1, H2 en C1 blijven wat ze zijn: gezakt op de lat 'rendement'.",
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
    instrumenten: tuple[str, ...]  # elk krijgt een eigen oordeel; een paar is "eerste/tweede"
    ontwikkeling: tuple[int, int]  # eerste en laatste jaar
    kluis: tuple[int, int]
    vensterjaren: int
    vensters_nodig: int
    drempel: float  # eis 5
    min_trades: int | None  # None: eis 1 wordt buiten deze toets beoordeeld
    eis1_elders: str = ""  # hoe eis 1 dan wel beoordeeld wordt
    kosten: Kostenmodel | None = None  # als de voorregistratie de kosten vastlegt
    vooraf: tuple[str, ...] = ()  # keuzes die vóór de eerste test in het logboek moeten staan
    losse_vensters: int = 0  # eis 2: zoveel van de gewonnen vensters mogen elkaar niet overlappen
    lat: str = LAT_RENDEMENT  # wat als beter telt: meer rendement, of evenveel met kleinere dalen (RUSTLAT)

    def __post_init__(self):
        if self.lat not in (LAT_RENDEMENT, LAT_RUST):
            raise ValueError(f"de lat is '{LAT_RENDEMENT}' of '{LAT_RUST}'")
        if self.lat == LAT_RUST and any(len(leden(instrument)) > 1 for instrument in self.instrumenten):
            raise ValueError("de lat 'rust' past nog niet op een paar: de maat van eis 5 vraagt één instrument")
        if self.hoofdvariant in self.plateau or len(set(self.plateau)) != len(self.plateau):
            raise ValueError("elke variant komt één keer voor")
        if not self.instrumenten or len(set(self.instrumenten)) != len(self.instrumenten):
            raise ValueError("een plan heeft minstens één instrument, en elk één keer")
        if self.ontwikkeling[0] > self.ontwikkeling[1] or self.kluis[0] > self.kluis[1]:
            raise ValueError("een periode eindigt niet vóór haar begin")
        if self.kluis[0] != self.ontwikkeling[1] + 1:
            raise ValueError("de kluis begint in het jaar na de ontwikkelperiode")
        for instrument in self.instrumenten:
            leden(instrument)  # weigert een naam die geen instrument en geen paar is
        if not 1 <= self.vensters_nodig <= len(self.vensters()):
            raise ValueError("vensters_nodig past niet bij het aantal vensters")
        passen = (self.ontwikkeling[1] - self.ontwikkeling[0] + 1) // self.vensterjaren
        if not 0 <= self.losse_vensters <= min(self.vensters_nodig, passen):
            raise ValueError("losse_vensters past niet bij het aantal vensters")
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

H2 = Toetsplan(
    hypothese="H2",
    regel="halal_ebt.regels.h2_verhouding:WisselOpVerhouding",
    knop="maanden",
    hoofdvariant=12,
    plateau=(9, 15),
    instrumenten=("goud/zilver",),
    ontwikkeling=(2012, 2022),
    kluis=(2023, 2026),
    vensterjaren=3,
    vensters_nodig=6,
    losse_vensters=3,
    drempel=2.13,
    min_trades=None,
    kosten=H1_ETC_MET_WISSELKOSTEN,  # dezelfde twee ETC's bij dezelfde broker als H1
    eis1_elders=(
        "de regel moet ook werken op een brede groep andere paren, hoeveel trades hij zelf ook haalt. Die "
        "groepstoets voor paren wordt gebouwd, geijkt en vastgelegd voordat ze draait, en alleen als de regel de "
        "rest van de ontwikkeltoets haalt"
    ),
    vooraf=("databron", "kosten"),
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


def latkeuze(plan: Toetsplan) -> dict:
    """De keuze voor de lat 'rust': de twee getallen en de maat, woord voor woord.

    Leg haar vast vóór de eerste test, met
    ``logboek.leg_vast(plan.hypothese, "lat", latkeuze(plan))``. Zo staat vast wat er als
    rustig telde voordat er iets gedraaid had.
    """
    if plan.lat != LAT_RUST:
        raise ToetsGeweigerd(f"{plan.hypothese} heeft de lat '{plan.lat}': daar valt niets voor vast te leggen")
    return {"lat": LAT_RUST, "behoud": RUST_BEHOUD, "terugval": RUST_TERUGVAL, "maat": list(RUSTLAT)}


def _rustig(rendement: float, vasthouden: float, terugval: float, terugval_vasthouden: float) -> bool:
    """Is een run rustig in de zin van ``RUSTLAT``: het rendement behouden en de diepste val duidelijk kleiner?"""
    nodig = RUST_BEHOUD * vasthouden if vasthouden > 0 else vasthouden
    behoud = rendement >= nodig - _SPELING
    kleiner = terugval_vasthouden > _SPELING and terugval <= RUST_TERUGVAL * terugval_vasthouden + _SPELING
    return behoud and kleiner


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


def _rusttekst(cijfers: dict) -> str:
    """Eén run op de lat 'rust' in woorden: het rendement en de diepste val, naast die van vasthouden."""
    return (
        f"rendement {_procent(cijfers['rendement'])} tegen {_procent(cijfers['vasthouden'])}, diepste val "
        f"{_procent(-cijfers['terugval'])} tegen {_procent(-cijfers['terugval_vasthouden'])}"
    )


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


def _dagstanden(verloop: Sequence[Stand]) -> dict[date, Stand]:
    """De laatste stand van elke kalenderdag in UTC, in volgorde van de dagen."""
    per_dag = {}
    for stand in verloop:
        per_dag[stand.tijd.astimezone(UTC).date()] = stand
    return {dag: per_dag[dag] for dag in sorted(per_dag)}


def _dagrendementen(verloop: Sequence[Stand]) -> list[float]:
    """Het rendement per kalenderdag in UTC: van de laatste stand van de ene dag naar die van de volgende."""
    waarden = [stand.waarde for stand in _dagstanden(verloop).values()]
    return [nu / vorige - 1.0 for vorige, nu in zip(waarden, waarden[1:])]


def _dag(tijd: datetime) -> date:
    return tijd.astimezone(UTC).date()


def _losse_vensters(vensters: Sequence[Sequence[int]]) -> int:
    """Het grootste aantal vensters uit de lijst dat elkaar niet overlapt.

    Een venster is (eerste jaar, laatste jaar). Kies steeds het venster dat het eerst
    afloopt en dat na het vorige gekozen venster begint: dat geeft het grootste aantal.
    """
    aantal, vrij_vanaf = 0, None
    for eerste, laatste in sorted(vensters, key=lambda venster: (venster[1], venster[0])):
        if vrij_vanaf is None or eerste >= vrij_vanaf:
            aantal, vrij_vanaf = aantal + 1, laatste + 1
    return aantal


def _deel_van_de_tijd_in(uitkomst: Uitkomst) -> dict[str, float]:
    """Per instrument het deel van de stappen waarop de run het in bezit had."""
    stuks: dict[str, float] = {}
    tellers: dict[str, int] = {}
    wijzer, rij = 0, sorted(uitkomst.uitvoeringen, key=lambda uitvoering: uitvoering.tijd)
    for stand in uitkomst.verloop:
        while wijzer < len(rij) and rij[wijzer].tijd <= stand.tijd:
            uitvoering = rij[wijzer]
            rest = stuks.get(uitvoering.instrument, 0.0) + uitvoering.stuks
            # Een verkoop van alles laat door afronding soms een stofje staan.
            stuks[uitvoering.instrument] = 0.0 if abs(rest) <= 1e-9 * abs(uitvoering.stuks) else rest
            wijzer += 1
        for instrument, aantal in stuks.items():
            if aantal > 0:
                tellers[instrument] = tellers.get(instrument, 0) + 1
    return {instrument: tellers[instrument] / len(uitkomst.verloop) for instrument in sorted(tellers)}


def _beweeglijkheid(koersen: Sequence[Koers], begin: datetime, eind: datetime) -> float:
    """De standaardafwijking van het dagrendement van een instrument binnen een periode, slot op slot.

    Per kalenderdag in UTC telt het laatste slot. Geeft 0 als er te weinig dagen zijn om
    iets te meten.
    """
    per_dag = {}
    for koers in sorted(koersen, key=lambda koers: koers.tijd):
        if begin <= koers.tijd < eind:
            per_dag[_dag(koers.tijd)] = koers.slot
    sloten = [per_dag[dag] for dag in sorted(per_dag)]
    if len(sloten) < 3:
        return 0.0
    return stdev(nu / vorige - 1.0 for vorige, nu in zip(sloten, sloten[1:]))


def _tijdkeuze(verloop: Sequence[Stand], koersen: Sequence[Koers]) -> tuple[Verschil, float]:
    """Was de regel op de goede dagen belegd? Geeft de toets op het verschil en het gemiddeld belegde deel.

    Per kalenderdag in UTC het rendement van de regel, min wat hetzelfde belegde deel zonder
    keuze van moment had opgeleverd: het rendement van het instrument over die dag (slot op
    slot; zonder nieuwe koers nul) maal het deel dat de regel gemiddeld belegd had aan het
    eind van de dag ervoor. ``koersen`` zijn die van het instrument waarop de run speelde.
    """
    standen = _dagstanden(verloop)
    dagen = list(standen)
    rij = sorted(koersen, key=lambda koers: koers.tijd)
    sloten, wijzer, slot = [], 0, rij[0].slot
    for dag in dagen:  # het laatst bekende slot aan het eind van elke dag
        while wijzer < len(rij) and _dag(rij[wijzer].tijd) <= dag:
            slot = rij[wijzer].slot
            wijzer += 1
        sloten.append(slot)
    belegd = fmean(standen[dag].belegd for dag in dagen[:-1])
    zonder_keuze = [belegd * (nu / vorige - 1.0) for vorige, nu in zip(sloten, sloten[1:])]
    return verschil(_dagrendementen(verloop), zonder_keuze), belegd


def _spiegeldagen(hypothese: str, beurt: int, kalender: Sequence[date]) -> set[date]:
    """De dagen waarvan de koersbeweging in beurt ``beurt`` gespiegeld wordt.

    ``kalender`` bevat de dagen in kalendervolgorde. Elke dag krijgt in die volgorde een
    toevalsgetal tussen 0 en 1 uit een generator met een vast zaad; onder een half wordt
    de dag gespiegeld. Hetzelfde zaad geeft op elke machine dezelfde dagen.
    """
    toeval = random.Random(f"{hypothese}:{ONDERWERP_EIS1}:{beurt}")
    return {dag for dag in kalender if toeval.random() < 0.5}


def _gespiegeld(koersen: Sequence[Koers], begin: datetime, eind: datetime, dagen: set[date]) -> list[Koers]:
    """De koersen van één instrument tot ``eind``, met de bewegingen op ``dagen`` gespiegeld.

    De beweging van een koers is de logaritme van zijn slot gedeeld door het slot ervoor.
    Spiegelen gebeurt rond de gemiddelde beweging van het instrument binnen de periode: wat
    zoveel boven het gemiddelde lag, komt er evenveel onder. Opening, hoog en laag
    spiegelen mee, en hoog en laag wisselen daarbij van plaats. De tijdstippen veranderen
    niet, en wat vóór de periode ligt ook niet. Een koers zonder slot ervoor heeft geen
    beweging en blijft zoals hij is.
    """
    rij = sorted((koers for koers in koersen if koers.tijd < eind), key=lambda koers: koers.tijd)
    voor = [koers for koers in rij if koers.tijd < begin]
    binnen = rij[len(voor) :]

    bewegingen = []
    vorige = voor[-1].slot if voor else None
    for koers in binnen:
        if vorige is not None:
            bewegingen.append(math.log(koers.slot / vorige))
        vorige = koers.slot
    midden = fmean(bewegingen) if bewegingen else 0.0

    def zet_om(waarde: float | None, echt: float, toeval: float, spiegel: bool) -> float | None:
        if waarde is None:
            return None
        beweging = math.log(waarde / echt)
        return toeval * math.exp(2.0 * midden - beweging if spiegel else beweging)

    nieuw = list(voor)
    echt = toeval = voor[-1].slot if voor else None  # het vorige slot: in het echt en in deze versie
    for koers in binnen:
        if echt is None:
            nieuw.append(koers)
            echt = toeval = koers.slot
            continue
        spiegel = _dag(koers.tijd) in dagen
        hoog, laag = (koers.laag, koers.hoog) if spiegel else (koers.hoog, koers.laag)
        slot = zet_om(koers.slot, echt, toeval, spiegel)
        nieuw.append(
            Koers(
                koers.instrument,
                koers.tijd,
                slot,
                open=zet_om(koers.open, echt, toeval, spiegel),
                opent=koers.opent,
                hoog=zet_om(hoog, echt, toeval, spiegel),
                laag=zet_om(laag, echt, toeval, spiegel),
            )
        )
        echt, toeval = koers.slot, slot
    return nieuw


def _groep_hooguit(aangemeld: int) -> int:
    """Hoeveel toevalsversies minstens zo goed mogen zijn als de echte koersen.

    Eenzijdig 5 procent, gedeeld door het aantal aangemelde groepstoetsen. Bij 199 beurten
    en één aanmelding is dat 9, want (9 + 1) / (199 + 1) is 5 procent. Onder nul betekent:
    niet meer te halen.
    """
    return 5 * (GROEP_BEURTEN + 1) // (100 * aangemeld) - 1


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
    gegeven = {
        "kosten": asdict(veld.kosten),
        "uitvoerprijs": veld.uitvoerprijs,
        "startkapitaal": float(veld.startkapitaal),
        "afwikkel_koersen": 0 if veld.sharia is None else veld.sharia.afwikkel_koersen,
        "toegestaan": None if toegestaan is None else sorted(toegestaan),
        "instellingen": dict(veld.instellingen),
    }
    # Alleen als het aan staat: zo blijven de omstandigheden van eerdere uitkomsten in het logboek gelijk.
    if veld.sharia is not None and veld.sharia.opbrengst_afwachten:
        gegeven["opbrengst_afwachten"] = True
    return gegeven


@dataclass(frozen=True)
class _Meting:
    """Eén run van de regel naast één run van vasthouden, over dezelfde stappen."""

    regel: Uitkomst
    vast: Uitkomst
    paar: bool = False  # de regel wisselt tussen twee instrumenten

    @property
    def jaren(self) -> float:
        duur = self.regel.verloop[-1].tijd - self.regel.verloop[0].tijd
        return duur.total_seconds() / (365.25 * 86400.0)

    def cijfers(self) -> dict:
        rendement, vasthouden = totaalrendement(self.regel.verloop), totaalrendement(self.vast.verloop)
        extra = {"deel_van_de_tijd_in": _deel_van_de_tijd_in(self.regel)} if self.paar else {}
        return {
            **extra,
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

    def rust(self) -> dict:
        """De cijfers van de lat 'rust': de diepste val van allebei, en of de run rustig is."""
        terugval, van_vasthouden = grootste_terugval(self.regel.verloop), grootste_terugval(self.vast.verloop)
        rendement, vasthouden = totaalrendement(self.regel.verloop), totaalrendement(self.vast.verloop)
        return {
            "terugval": terugval,
            "terugval_vasthouden": van_vasthouden,
            "rustig": _rustig(rendement, vasthouden, terugval, van_vasthouden),
        }


class _Opstelling:
    """Alles wat nodig is om één instrument van één plan te laten spelen.

    Is het instrument een paar, dan zijn ``koersen`` die van allebei en is de maat het
    eerste van de twee vasthouden.
    """

    def __init__(self, plan, instrument, veld, koersen, waarnemingen, *, apart_proces, logmap):
        self.plan, self.instrument, self.veld = plan, instrument, veld
        self.leden = leden(instrument)
        self.maatstaf = self.leden[0]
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
        toegestaan = None if self.veld.sharia is None else self.veld.sharia.toegestaan
        for naam in self.leden:
            if toegestaan is not None and naam not in toegestaan:
                raise ToetsGeweigerd(
                    f"de bewaker van dit speelveld laat {naam} niet toe: de regel zou geen order kunnen plaatsen"
                )
        if len(self.leden) > 1 and self.veld.sharia is not None and self.veld.sharia.afwikkel_koersen:
            if not self.veld.sharia.opbrengst_afwachten:
                raise ToetsGeweigerd(
                    f"{self.instrument} is een paar: met wachten op afwikkeling hoort de bewaker ook op de "
                    "opbrengst van een verkoop te wachten (opbrengst_afwachten), anders koopt de regel het ene "
                    "met geld van het andere dat er nog niet is"
                )
        ingekort = False
        for begin, eind in perioden:
            for naam in self.leden:
                gat = _dekking([koers for koers in self.koersen if koers.instrument == naam], begin, eind)
                if gat is not None and gat[0] == "eind" and eind_mag_ontbreken:
                    ingekort = True
                elif gat is not None:
                    raise ToetsGeweigerd(f"de data van {naam} dekt {begin:%Y-%m-%d} tot {eind:%Y-%m-%d} niet: {gat[1]}")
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
        vast = speel(self.wereld(kosten, begin, eind), VASTHOUDEN, {"instrument": self.maatstaf}, apart_proces=False)
        if [stand.tijd for stand in regel.verloop] != [stand.tijd for stand in vast.verloop]:
            raise RuntimeError("de regel en vasthouden liepen niet over dezelfde stappen")
        return _Meting(regel, vast, paar=len(self.leden) > 1)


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


def _groepspoging(regels: list[dict], plan: Toetsplan):
    """De laatste aangemelde groepstoets van dit plan, met haar uitkomst."""
    passend = [poging for poging in _ontwikkelpogingen(regels, plan) if "groep" in poging["inhoud"]["variant"]]
    if not passend:
        return None, None
    return passend[-1], _uitkomsten(regels).get(passend[-1]["nr"])


def _is_groepskeuze(keuze) -> bool:
    return isinstance(keuze, dict) and "groep" in keuze


def _lees_groepskeuze(plan: Toetsplan, keuze) -> list[str]:
    """De groep uit de vastgelegde keuze voor eis 1. Weigert een keuze die niet bij deze code past."""
    if not _is_groepskeuze(keuze):
        raise ToetsGeweigerd(
            f"eis 1 van {plan.hypothese} is niet als groepstoets vastgelegd: leg vóór de eerste test "
            f"groepskeuze(...) vast onder '{ONDERWERP_EIS1}'"
        )
    if keuze.get("maat") != list(GROEPSMAAT):
        raise ToetsGeweigerd(
            f"de maat van de groepstoets van {plan.hypothese} in het logboek is niet die van deze code (GROEPSMAAT)"
        )
    groep, bron = keuze["groep"], keuze.get("bron")
    if not isinstance(groep, list) or not all(isinstance(naam, str) and naam.strip() for naam in groep):
        raise ToetsGeweigerd("de groep is een lijst met de namen van de instrumenten")
    if len(set(groep)) != len(groep):
        raise ToetsGeweigerd("elk instrument komt één keer voor in de groep")
    if len(groep) < GROEP_MINSTENS:
        raise ToetsGeweigerd(f"een brede groep telt minstens {GROEP_MINSTENS} instrumenten, deze telt er {len(groep)}")
    eigen = sorted(set(groep) & set(plan.instrumenten))
    if eigen:
        raise ToetsGeweigerd(
            f"de groep bestaat uit andere instrumenten dan die van {plan.hypothese}: {_opsomming(eigen)}"
        )
    if not isinstance(bron, str) or not bron.strip():
        raise ToetsGeweigerd("bij de groep hoort de bron van de data")
    return list(groep)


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
    if plan.lat == LAT_RUST and logboek.vastgelegd(plan.hypothese).get(ONDERWERP_LAT) != latkeuze(plan):
        raise ToetsGeweigerd(
            f"{plan.hypothese} heeft de lat '{LAT_RUST}': leg vóór de eerste test latkeuze(plan) vast onder "
            f"'{ONDERWERP_LAT}'. Wat er nu staat, ontbreekt of is niet de maat van deze code (RUSTLAT)"
        )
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
        [koers for koers in veld.koersen if koers.instrument in leden(instrument)],
        veld.waarnemingen,
        plan.kluis_begint,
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
            if uitkomst.get("lat", LAT_RENDEMENT) != plan.lat:
                raise ToetsGeweigerd(
                    f"poging {poging['nr']} van {instrument} is beoordeeld op de lat "
                    f"'{uitkomst.get('lat', LAT_RENDEMENT)}'; die uitkomst blijft staan. Een andere lat is een "
                    "nieuwe hypothese"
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

    op_rust = plan.lat == LAT_RUST

    # De hoofdvariant: eis 1, 2, 3 en 5.
    hoofd, nummer = meld_aan(plan.hoofdvariant)
    if hoofd is None:
        waarde = plan.hoofdvariant
        heel = opstelling.meet(waarde, veld.kosten, begin, eind, naam(nummer, "heel"))
        dubbel = opstelling.meet(waarde, veld.kosten.handel_maal(2), begin, eind, naam(nummer, "dubbele-kosten"))
        per_venster = []
        for (eerste, laatste), (van, tot) in vensters:
            deel = f"venster-{eerste}-{laatste}"
            meting = opstelling.meet(waarde, veld.kosten, van, tot, naam(nummer, deel))
            cijfers = meting.cijfers()
            rust = meting.rust() if op_rust else {}
            per_venster.append(
                {
                    "jaren": [eerste, laatste],
                    "voorsprong": cijfers["voorsprong"],
                    **({sleutel: rust[sleutel] for sleutel in ("terugval", "terugval_vasthouden")} if op_rust else {}),
                    "gewonnen": rust["rustig"] if op_rust else cijfers["voorsprong"] > _SPELING,
                    "dossier": cijfers["dossier"],
                }
            )
        if op_rust:
            # Niet tegen vasthouden maar tegen hetzelfde belegde deel zonder keuze van moment (RUSTLAT).
            per_dag, belegd_per_dag = _tijdkeuze(heel.regel.verloop, opstelling.koersen)
        else:
            per_dag = verschil(_dagrendementen(heel.regel.verloop), _dagrendementen(heel.vast.verloop))
        drempel = _drempel(plan, logboek.regels())
        cijfers, cijfers_dubbel = heel.cijfers(), dubbel.cijfers()
        rust, rust_dubbel = (heel.rust(), dubbel.rust()) if op_rust else ({}, {})
        gewonnen = sum(1 for venster in per_venster if venster["gewonnen"])
        los = _losse_vensters([venster["jaren"] for venster in per_venster if venster["gewonnen"]])
        eisen = {
            "1": None if plan.min_trades is None else cijfers["orders"] >= plan.min_trades,
            "2": gewonnen >= plan.vensters_nodig and los >= plan.losse_vensters,
            "3": rust_dubbel["rustig"] if op_rust else cijfers_dubbel["voorsprong"] > _SPELING,
            "5": per_dag.t > drempel,
        }
        hoofd = {
            "toets": "ontwikkeling",
            "instrument": instrument,
            "data": afdruk,
            "omstandigheden": omstandigheden,
            "apart_proces": apart_proces,
            **cijfers,
            **({"lat": LAT_RUST, **rust, "belegd_per_dag": belegd_per_dag} if op_rust else {}),
            "dubbele_kosten": {
                **{
                    sleutel: cijfers_dubbel[sleutel] for sleutel in ("rendement", "vasthouden", "voorsprong", "dossier")
                },
                **rust_dubbel,
            },
            "vensters": per_venster,
            "vensters_gewonnen": gewonnen,
            **({"vensters_los": los, "vensters_los_nodig": plan.losse_vensters} if plan.losse_vensters else {}),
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
                meting = opstelling.meet(waarde, veld.kosten, begin, eind, naam(nummer, "heel"))
                cijfers, rust = meting.cijfers(), (meting.rust() if op_rust else {})
                gehaald = rust["rustig"] if op_rust else cijfers["voorsprong"] > _SPELING
                uitkomst = {
                    "toets": "plateau",
                    "instrument": instrument,
                    "data": afdruk,
                    "omstandigheden": omstandigheden,
                    "apart_proces": apart_proces,
                    **cijfers,
                    **({"lat": LAT_RUST, **rust} if op_rust else {}),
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
    op_rust = hoofd.get("lat") == LAT_RUST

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
        if op_rust:
            delen = [f"{waarde} {plan.knop} {_rusttekst(uitkomst)}" for waarde, uitkomst in plateau.items()]
        else:
            delen = [f"{waarde} {plan.knop} {_procent(uitkomst['voorsprong'])}" for waarde, uitkomst in plateau.items()]
        if any(not uitkomst["door"] for uitkomst in plateau.values()):
            gehaald = False
        else:
            gehaald = True if len(plateau) == len(plan.plateau) else None
        kop = "" if op_rust else "voorsprong met "
        eis4 = Eis(4, gehaald, (kop + _opsomming(delen)) if delen else "nog niet gedraaid")

    maatstaf = leden(instrument)[0]
    vensters = (
        f"{hoofd['vensters_gewonnen']} van de {len(hoofd['vensters'])} vensters "
        f"{'rustiger dan' if op_rust else 'beter dan'} "
        f"{'vasthouden' if maatstaf == instrument else maatstaf + ' vasthouden'}, nodig: {plan.vensters_nodig}"
    )
    if "vensters_los" in hoofd:
        vensters += (
            f"; daarvan overlappen er {hoofd['vensters_los']} elkaar niet, nodig: {hoofd['vensters_los_nodig']}"
        )
    eisen = (
        eis1,
        Eis(2, hoofd["eisen"]["2"], vensters),
        Eis(
            3,
            hoofd["eisen"]["3"],
            f"bij dubbele kosten {_rusttekst(hoofd['dubbele_kosten'])}"
            if op_rust
            else f"voorsprong bij dubbele kosten {_procent(hoofd['dubbele_kosten']['voorsprong'])}",
        ),
        eis4,
        Eis(
            5,
            hoofd["eisen"]["5"],
            f"t = {_komma(hoofd['t'])}{' tegen hetzelfde belegde deel zonder keuze van moment' if op_rust else ''}, "
            f"nodig: boven {_komma(hoofd['drempel'])}",
        ),
    )
    opmerkingen = []
    if not hoofd["apart_proces"] or any(not uitkomst["apart_proces"] for uitkomst in plateau.values()):
        opmerkingen.append("gedraaid zonder apart proces voor de regel; dat telt niet als bewijs.")
    return Uitslag(titel, stand, eisen, tuple(opmerkingen))


def leg_oordeel_vast(logboek: Logboek, plan: Toetsplan, eis: int, gehaald: bool, toelichting: str) -> dict:
    """Leg met de hand het oordeel vast over een eis die buiten deze toets valt.

    Dat kan één keer: ook dit oordeel is definitief. Is eis 1 als groepstoets vastgelegd,
    dan komt het oordeel uit ``groepstoets`` en niet van hier.
    """
    if eis != 1 or plan.min_trades is not None:
        raise ToetsGeweigerd(f"eis {eis} van {plan.hypothese} wordt door de toets zelf beoordeeld")
    if not toelichting.strip():
        raise ToetsGeweigerd("een oordeel zonder toelichting is geen oordeel")
    if _is_groepskeuze(logboek.vastgelegd(plan.hypothese).get(ONDERWERP_EIS1)):
        raise ToetsGeweigerd(
            f"eis {eis} van {plan.hypothese} is vastgelegd als groepstoets: het oordeel komt uit groepstoets()"
        )
    if _los_oordeel(logboek.regels(), plan, eis) is not None:
        raise ToetsGeweigerd(f"eis {eis} van {plan.hypothese} heeft al een oordeel")
    inhoud = {"hypothese": plan.hypothese, "eis": eis, "gehaald": bool(gehaald), "toelichting": toelichting}
    return logboek.voeg_toe("oordeel", inhoud)


# ------------------------------------------------------------------------ de groepstoets


def groepskeuze(plan: Toetsplan, groep: Sequence[str], bron: str) -> dict:
    """De keuze voor eis 1 van een trage regel: de groep, de bron van haar data en de maat.

    Leg haar vast vóór de eerste test, met
    ``logboek.leg_vast(plan.hypothese, "eis 1", groepskeuze(plan, groep, bron))``. De maat is
    ``GROEPSMAAT`` en gaat mee het logboek in, zodat vaststaat wat er als werken telde
    voordat er iets gedraaid had.
    """
    keuze = {"groep": list(groep), "bron": bron, "maat": list(GROEPSMAAT)}
    _lees_groepskeuze(plan, keuze)
    return keuze


def _groepsuitleg(uitkomst: dict) -> str:
    trades = (
        f"{uitkomst['orders']} trades op {len(uitkomst['instrumenten'])} andere instrumenten, nodig: minstens "
        f"{uitkomst['orders_nodig']}"
    )
    if uitkomst["onderdelen"]["b"] is None:
        return trades + "; de richting is niet meer getoetst"
    if not uitkomst["beurten"]:
        return f"{trades}; na {uitkomst['aangemeld']} aanmeldingen is de drempel voor de richting niet meer te halen"
    return (
        f"{trades}; {uitkomst['minstens_zo_goed']} van de {uitkomst['beurten']} toevalsversies deden het minstens "
        f"zo goed als de echte koersen, nodig: hooguit {uitkomst['hooguit']}"
    )


def _leg_groepsoordeel_vast(logboek: Logboek, plan: Toetsplan, nummer: int, uitkomst: dict) -> None:
    """Zet de uitkomst van de groepstoets als oordeel over eis 1 in het logboek, als dat er nog niet staat."""
    if _los_oordeel(logboek.regels(), plan, 1) is not None:
        return
    inhoud = {
        "hypothese": plan.hypothese,
        "eis": 1,
        "gehaald": bool(uitkomst["door"]),
        "toelichting": f"groepstoets, poging {nummer}: {_groepsuitleg(uitkomst)}",
        "poging": nummer,
    }
    logboek.voeg_toe("oordeel", inhoud)


def groepstoets(
    plan: Toetsplan,
    veld: Speelveld,
    logboek: Logboek,
    *,
    apart_proces: bool = True,
    logmap: str | Path | None = None,
    herhaling: str | None = None,
) -> Uitslag:
    """Beoordeel eis 1 van een trage regel op de vastgelegde groep andere instrumenten.

    De hoofdvariant speelt op elk instrument van de groep over de ontwikkelperiode. Eis 1
    is gehaald als de groep samen genoeg trades oplevert en de regel op de echte koersen
    duidelijk vaker op de goede dagen belegd was dan op versies waarin het toeval de
    richting van elke dag bepaalt. De precieze maat staat in ``GROEPSMAAT``.

    ``veld`` bevat de koersen van de hele groep, onder dezelfde kosten, uitvoering,
    afwikkeling en instellingen als de ontwikkeltoets op de eigen instrumenten. Die moet
    eerst af zijn. De toets wordt aangemeld vóór ze draait; de uitkomst en het oordeel
    over eis 1 komen erachteraan en zijn definitief. ``herhaling`` is de reden om een
    poging over te doen die geen uitkomst kreeg. Met ``apart_proces=False`` telt de
    uitkomst niet als bewijs.

    De toevalsversies spelen altijd in dit proces: honderden runs in een apart proces
    duren te lang. Vóór en na die beurten speelt de regel hier daarom ook de echte
    koersen na, en dat moet precies het verloop van de echte run geven.
    """
    if plan.min_trades is not None:
        raise ToetsGeweigerd(f"eis 1 van {plan.hypothese} wordt door de ontwikkeltoets zelf beoordeeld")
    if any(len(leden(instrument)) > 1 for instrument in plan.instrumenten):
        raise ToetsGeweigerd(
            f"{plan.hypothese} speelt op een paar. Deze groepstoets laat de regel op elk instrument van de groep "
            "afzonderlijk spelen (GROEPSMAAT) en past daar niet op: een groep van paren vraagt een eigen maat"
        )
    regels = _controleer_vooraf(plan, veld, logboek)
    groep = _lees_groepskeuze(plan, logboek.vastgelegd(plan.hypothese).get(ONDERWERP_EIS1))

    begin, eind = _periode(*plan.ontwikkeling)
    koersen, waarnemingen = buiten_de_kluis(
        [koers for koers in veld.koersen if koers.instrument in groep], veld.waarnemingen, plan.kluis_begint
    )
    afdruk, omstandigheden = _data_afdruk(koersen, waarnemingen), _omstandigheden(veld)

    poging, uitkomst = _groepspoging(regels, plan)
    if uitkomst is not None:
        if uitkomst["data"] != afdruk or uitkomst["omstandigheden"] != omstandigheden:
            raise ToetsGeweigerd(
                f"de data of de omstandigheden van de groep zijn veranderd sinds poging {poging['nr']}; die "
                "uitkomst blijft staan"
            )
        _leg_groepsoordeel_vast(logboek, plan, poging["nr"], uitkomst)  # voor als de vorige run hier afbrak
        return uitslag_groep(plan, logboek)
    if _los_oordeel(regels, plan, 1) is not None:
        raise ToetsGeweigerd(f"eis 1 van {plan.hypothese} heeft al een oordeel")
    if poging is not None and not herhaling:
        raise ToetsGeweigerd(
            f"poging {poging['nr']} (de groepstoets) heeft geen uitkomst. Opnieuw draaien telt als extra poging en "
            "kan alleen met de reden erbij: herhaling='...'"
        )

    # Alles nalopen wat mis kan gaan vóórdat de toets in het logboek komt.
    standen = {instrument: _stand(plan, instrument, regels) for instrument in plan.instrumenten}
    niet_af = [i for i, (stand, _, _) in standen.items() if stand in ("niet getoetst", "niet af")]
    if niet_af:
        raise ToetsGeweigerd(
            f"de groepstoets komt na de ontwikkeltoets: maak die eerst af voor {_opsomming(niet_af)}"
        )
    wachtend = [i for i, (stand, _, _) in standen.items() if stand == "open"]
    if not wachtend:
        raise ToetsGeweigerd(
            f"geen enkel instrument van {plan.hypothese} haalde de rest van de ontwikkeltoets: wie één eis mist, "
            "stopt, en de groepstoets vervalt"
        )

    def kern(gegeven: dict) -> dict:
        return {sleutel: waarde for sleutel, waarde in gegeven.items() if sleutel != "toegestaan"}

    anders = [i for i in wachtend if kern(standen[i][1]["omstandigheden"]) != kern(omstandigheden)]
    if anders:
        raise ToetsGeweigerd(
            "de groepstoets draait onder dezelfde kosten, uitvoering, afwikkeling en instellingen als de "
            f"ontwikkeltoets; die wijken nu af van die van {_opsomming(anders)}"
        )
    opstellingen, beweeglijkheid = {}, {}
    for naam in groep:
        van_naam = [koers for koers in koersen if koers.instrument == naam]
        if not van_naam:
            raise ToetsGeweigerd(f"de koersen van {naam} ontbreken: de groepstoets draait op de hele vastgelegde groep")
        opstelling = _Opstelling(plan, naam, veld, van_naam, waarnemingen, apart_proces=apart_proces, logmap=logmap)
        opstelling.proef([(begin, eind)])
        beweeglijkheid[naam] = _beweeglijkheid(van_naam, begin, eind)
        if not beweeglijkheid[naam] > 0:
            raise ToetsGeweigerd(f"de koers van {naam} beweegt niet of telt te weinig dagen in de ontwikkelperiode")
        opstellingen[naam] = opstelling
    kalender = sorted({_dag(koers.tijd) for koers in koersen if begin <= koers.tijd < eind})

    nummer = logboek.registreer_poging(
        plan.hypothese,
        {plan.knop: plan.hoofdvariant, "groep": groep},
        *_dagtekst(*plan.ontwikkeling),
        toelichting=herhaling if poging is not None else None,
    )["nr"]

    def speel_hier(opstelling: _Opstelling) -> list[Stand]:
        """Het verloop van de hoofdvariant op deze opstelling, gespeeld in dit proces."""
        return speel(
            opstelling.wereld(veld.kosten, begin, eind),
            plan.regel,
            opstelling.instellingen(plan.hoofdvariant),
            apart_proces=False,
        ).verloop

    def instrumentscore(verloop: Sequence[Stand], opstelling: _Opstelling) -> dict:
        """De score van één run: het gemiddelde verschil per dag, in beweeglijkheden van het instrument."""
        toets, belegd = _tijdkeuze(verloop, opstelling.koersen)
        score = toets.gemiddeld / beweeglijkheid[opstelling.instrument]
        if not math.isfinite(score):  # een vergelijking met zo'n score zou stilletjes altijd onwaar zijn
            raise RuntimeError(f"de score van {opstelling.instrument} is geen getal: de koersen of de run kloppen niet")
        return {
            "belegd_per_dag": belegd,
            "tijdkeuze_per_dag": toets.gemiddeld,
            "beweeglijkheid_per_dag": beweeglijkheid[opstelling.instrument],
            "score": score,
        }

    per_instrument, echt = {}, {}
    for naam, opstelling in opstellingen.items():
        meting = opstelling.meet(
            plan.hoofdvariant, veld.kosten, begin, eind, f"{plan.hypothese}-poging{nummer}-groep-{naam}"
        )
        echt[naam] = [(stand.tijd, stand.waarde) for stand in meting.regel.verloop]
        per_instrument[naam] = {**meting.cijfers(), **instrumentscore(meting.regel.verloop, opstelling)}
    orders = sum(cijfers["orders"] for cijfers in per_instrument.values())
    score = fmean(cijfers["score"] for cijfers in per_instrument.values())

    def speel_echt_na(wanneer: str) -> None:
        for naam, opstelling in opstellingen.items():
            if [(stand.tijd, stand.waarde) for stand in speel_hier(opstelling)] != echt[naam]:
                raise RuntimeError(
                    f"de regel speelt de echte koersen van {naam} {wanneer} de toevalsversies anders na dan in de "
                    "echte run: de toevalsversies zijn dan niet te vertrouwen"
                )

    def toevalsscore(beurt: int) -> float:
        """De groepsscore in beurt ``beurt``: voor elk instrument dezelfde dagen gespiegeld."""
        dagen = _spiegeldagen(plan.hypothese, beurt, kalender)
        waarden = []
        for naam, opstelling in opstellingen.items():
            versie = _Opstelling(
                plan,
                naam,
                veld,
                _gespiegeld(opstelling.koersen, begin, eind, dagen),
                waarnemingen,
                apart_proces=False,
                logmap=None,
            )
            waarden.append(instrumentscore(speel_hier(versie), versie)["score"])
        return fmean(waarden)

    aangemeld = sum(1 for regel in _ontwikkelpogingen(logboek.regels(), plan) if "groep" in regel["inhoud"]["variant"])
    hooguit = _groep_hooguit(aangemeld)
    onderdelen: dict[str, bool | None] = {"a": orders >= GROEP_TRADES, "b": None}
    toevalsscores: list[float] = []
    if onderdelen["a"] and hooguit < 0:
        onderdelen["b"] = False  # te vaak aangemeld: de drempel is niet meer te halen
    elif onderdelen["a"]:
        speel_echt_na("vóór")
        toevalsscores = [toevalsscore(beurt) for beurt in range(1, GROEP_BEURTEN + 1)]
        speel_echt_na("na")
        onderdelen["b"] = sum(1 for waarde in toevalsscores if waarde >= score) <= hooguit
    gehaald = all(onderdeel is True for onderdeel in onderdelen.values())
    uitkomst = {
        "toets": "groep",
        "data": afdruk,
        "omstandigheden": omstandigheden,
        "apart_proces": apart_proces,
        "instrumenten": per_instrument,
        "orders": orders,
        "orders_nodig": GROEP_TRADES,
        "voorsprong_gemiddeld": fmean(cijfers["voorsprong"] for cijfers in per_instrument.values()),
        "dagen": len(kalender),
        "score": score,
        "toeval": toevalsscores,
        "beurten": len(toevalsscores),
        "minstens_zo_goed": sum(1 for waarde in toevalsscores if waarde >= score) if toevalsscores else None,
        "aangemeld": aangemeld,
        "hooguit": hooguit,
        "onderdelen": onderdelen,
        "eisen": {"1": gehaald},
        "door": gehaald,
    }
    logboek.registreer_uitkomst(nummer, uitkomst)
    _leg_groepsoordeel_vast(logboek, plan, nummer, uitkomst)
    return uitslag_groep(plan, logboek)


def uitslag_groep(plan: Toetsplan, logboek: Logboek) -> Uitslag:
    """Het oordeel van de groepstoets over eis 1, zoals het in het logboek staat."""
    poging, uitkomst = _groepspoging(logboek.regels(), plan)
    titel = (
        f"{plan.hypothese}, eis 1 op de brede groep: ontwikkelperiode {plan.ontwikkeling[0]} tot en met "
        f"{plan.ontwikkeling[1]}"
    )
    if uitkomst is None:
        return Uitslag(titel, "niet getoetst" if poging is None else "niet af")
    opmerkingen = []
    if not uitkomst["apart_proces"]:
        opmerkingen.append("gedraaid zonder apart proces voor de regel; dat telt niet als bewijs.")
    if uitkomst["voorsprong_gemiddeld"] > _SPELING and uitkomst["onderdelen"]["b"] is False:
        opmerkingen.append(
            f"de regel had op de groep gemiddeld {_procent(uitkomst['voorsprong_gemiddeld'])} voorsprong op "
            "vasthouden, maar die komt niet uit het kiezen van de goede dagen: met een toevallige richting per dag "
            "deed de regel het even goed. Zo'n voorsprong ontstaat ook als de markt daalt en de regel een deel van "
            "de tijd contant staat."
        )
    eis = Eis(1, uitkomst["door"], _groepsuitleg(uitkomst))
    return Uitslag(titel, "gehaald" if uitkomst["door"] else "gezakt", (eis,), tuple(opmerkingen))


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
        koersen = [koers for koers in veld.koersen if koers.instrument in leden(instrument)]
        vroeger = buiten_de_kluis(koersen, veld.waarnemingen, plan.kluis_begint)
        eerder = standen[instrument][1]
        if eerder.get("lat", LAT_RENDEMENT) != plan.lat:
            raise ToetsGeweigerd(
                f"de ontwikkeltoets van {instrument} is beoordeeld op de lat '{eerder.get('lat', LAT_RENDEMENT)}' "
                f"en het plan vraagt '{plan.lat}': de kluis blijft dicht"
            )
        if _data_afdruk(*vroeger) != eerder["data"] or omstandigheden != eerder["omstandigheden"]:
            raise ToetsGeweigerd(
                f"de data van vóór de kluis of de omstandigheden van {instrument} zijn veranderd sinds de "
                "ontwikkeltoets"
            )
        for naam in leden(instrument):
            gat = _dekking([koers for koers in koersen if koers.instrument == naam], begin, eind)
            if gat is not None and gat[0] == "eind" and not onvolledig:
                raise ToetsGeweigerd(
                    f"de data van {naam} dekt de kluisperiode niet tot het eind: {gat[1]}. De kluis gaat één "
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
        meting = opstelling.meet(plan.hoofdvariant, veld.kosten, begin, eind, naam)
        cijfers = meting.cijfers()
        toen = standen[instrument][1]["voorsprong_per_jaar"]
        per_jaar = cijfers["voorsprong_per_jaar"]
        rust = {"lat": LAT_RUST, **meting.rust()} if plan.lat == LAT_RUST else {}
        gehaald = rust["rustig"] if rust else per_jaar > _SPELING and per_jaar >= 0.5 * toen
        per_instrument[instrument] = {
            **cijfers,
            **rust,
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
        if cijfers.get("lat") == LAT_RUST:
            uitleg = (
                f"in de kluis {_rusttekst(cijfers)}, van {cijfers['eerste'][:10]} tot en met "
                f"{cijfers['laatste'][:10]}"
            )
        else:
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
