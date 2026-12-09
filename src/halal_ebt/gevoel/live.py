"""Arena 5: live op papier.

Elke handelsdag van een markt één besluit, vastgelegd vóór de uitkomst bekend is. De run
draait een paar keer per dag en doet telkens hetzelfde:

1. Hij vult per markt de reeks aan. Voor de munten zijn dat de afgesloten dagkaarsen van
   Kraken. Voor de metalen is het de koers van de oefenrekening van Trading 212 op het
   moment van de run: die geeft geen geschiedenis, dus het dagslot van een beursdag is
   de koers die de run die dag opvroeg.
2. Hij speelt het stuk van elke deelnemer opnieuw vanaf zijn eerste live dag, met de
   tijdmachine en de handelaar van het naspelen. Wat al gevraagd is, komt uit het
   antwoordenboek. Alleen de dag die nu loopt wordt aan het model gevraagd.
3. Hij schrijft het besluit in het besluitenboek en de vingerafdruk daarvan in de
   getuige, en vraagt meteen daarna de koers van dat moment op. Tegen die koers wordt
   het besluit uitgevoerd.

Wat een dag is, is hetzelfde als in het naspelen: een dagkaars die om middernacht sluit,
is van de dag ervoor. Het besluit van een munt valt dus kort na middernacht (UTC) en
hoort bij de dag die net sloot.

Elke run moet bij een oude dag op precies hetzelfde uitkomen als wat er in het
besluitenboek staat. Zo niet, dan stopt hij: de reeks, de koersen, het antwoordenboek en
het besluitenboek horen dan niet meer bij elkaar.

Een dag waarop de run niet op tijd draaide, is een dag zonder besluit. De positie blijft
staan, en voor de lat telt de dag als een besluit waarbij de herhalingen het niet eens
waren. Heeft een metaal op zo'n dag ook geen koers, dan bestaat de dag in de reeks niet;
hij wordt bij het meten geteld uit de kalender van de beurs.

De koersen van nu vallen in de kluisperiode van de vaste regels. Wat de run afdrukt,
bestaat daarom uit aantallen en meldingen. De reeks, de koersen, het antwoordenboek en
het besluitenboek blijven in de map van de run. Op een meetmoment komt de lat erbij, en
die noemt alleen verschillen.
"""

from __future__ import annotations

import json
import os
import re
import secrets
from dataclasses import dataclass, replace
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Callable, Mapping, Sequence

from .. import laders
from ..kern import UTC, Koers, Vraag, Waarneming, tekst_naar_tijd, tijd_naar_tekst, vaste_json, vingerafdruk
from ..tijdmachine import Partij
from . import lat, naspelen, oefenen
from .bronnen import Bronnen
from .deelnemers import NASPELEN, Deelnemer
from .dossier import OPDRACHT
from .kostenteller import Kostenteller
from .markten import HANDELAAR, Markt, dag_van
from .model import NepModel, bovengrens_tokens
from .naspelen import Loket, Onderbroken, Tegenspel, Wisselkoers, haperde, is_afgebroken
from .oefenen import Spel, beoordeel, is_gevraagd, posten_van, samengevoegd
from .samenvoegen import HERHALINGEN, MIN_EENS

ARENA = "live"
ONDERWERP = "inrichting van live"  # de keuzes, in het logboek vóór de eerste live dag en vóór het naspelen
MUNTEN = ("bitcoin", "ether")
METALEN = ("goud", "zilver")
MEETMOMENTEN = (3, 6, 12)  # maanden na de eerste live dag

LAAT = timedelta(hours=23)  # zo lang na het slot van een dagkaars kan het besluit van die dag nog vallen
MAX_SPRONG = 0.5  # een koers die meer dan de helft afwijkt van het laatste slot, is een meetfout en geen koers
BEURS_OPEN = time(9, 5)  # Amsterdamse tijd: vijf minuten na de opening van Euronext Amsterdam
BEURS_DICHT = time(17, 25)  # en vijf minuten voor het einde van de doorlopende handel
HALVE_DAGEN = ((12, 24), (12, 31))  # op deze dagen sluit de beurs vroeg
HALVE_DAG_DICHT = time(14, 0)
SLOT_VERLOPEN = timedelta(hours=6)  # zo oud mag het slot van een andere run zijn; daarna is die run afgebroken

BEGIN = "begin"  # het soort regel in het besluitenboek waarmee live voor een markt begint
GEVRAAGD = "gevraagd"
MAAND = "maand"  # niet gevraagd: het maandplafond hield de vraag tegen
GEMIST = "gemist"  # niet gevraagd: de run draaide niet op tijd voor deze dag
VERLOPEN = "verlopen"  # wel gevraagd, maar het besluit is niet op tijd vastgelegd: het telt niet
STAPPEN = (GEVRAAGD, MAAND, GEMIST, VERLOPEN)
TEKST_GEMIST = "niet gevraagd: de run draaide niet op tijd voor deze handelsdag; de positie blijft staan"
TEKST_VERLOPEN = (
    "telt niet: het model heeft geantwoord, maar het besluit is niet vastgelegd voordat de dag voorbij was; de "
    "positie blijft staan en de kosten blijven geboekt"
)
GETUIGE = "getuige.jsonl"
GETUIGE_SPELING = timedelta(minutes=5)  # zo snel na de regel zelf moet zijn vingerafdruk in de getuige staan
MELD_VERLOREN = timedelta(hours=2)  # zo lang nadat een verloren dag is vastgelegd, meldt elke run hem nog
MELD_ZONDER_KOERS = timedelta(hours=12)  # zo lang na de sluiting van de beurs meldt een run een dag zonder koers
SLOT = "live.slot"

_SECONDE = timedelta(seconds=1)
_DAG = timedelta(days=1)
_KERN = ("markt", "nu", "dag", "dossier", "besluit", "oordeel", "vraag", "soort", "melding")


def vast() -> dict:
    """De keuzes die de voorregistratie openlaat en die vóór de eerste live dag in het logboek staan."""
    return {
        "waar": (
            "een geplande taak in het project start de run in de cloud, op een omgeving die bij Kraken en bij de "
            "oefenrekening van Trading 212 mag; de run is één vast commando dat alles doet wat op dat moment aan de "
            "beurt is, en dat vaker draaien niets verandert"
        ),
        "wanneer": {
            "vaste_tijden": (
                "elke dag twee runs: om 00:07 UTC, kort na het slot van de dagkaars van de munten, en om 10:10 "
                "Amsterdamse tijd, ruim een uur na de opening van de beurs"
            ),
            "munten": "het besluit van een dag valt bij de run van 00:07 UTC",
            "metalen": "het besluit van een beursdag valt bij de run van 10:10 Amsterdamse tijd",
            "opnieuw": (
                "meldt een run dat er nog iets open staat (een dagkaars die nog niet vastligt, een bron of een model "
                "dat hapert), dan draait hij na 10, na 20 en na 30 minuten opnieuw"
            ),
            "later_kan_nog": (
                f"een besluit kan vallen zolang de dag loopt: voor een munt tot {LAAT // timedelta(hours=1)} uur na "
                f"het slot van de dagkaars, voor een metaal op dezelfde dag (UTC) tussen {BEURS_OPEN:%H:%M} en "
                f"{BEURS_DICHT:%H:%M} Amsterdamse tijd (op 24 en 31 december tot {HALVE_DAG_DICHT:%H:%M}); elke run "
                "haalt in wat nog kan. Een run buiten de vaste tijden is er alleen om in te halen wat een vaste run "
                "door een storing miste, en wordt gestart zonder dat iemand een koers heeft gezien"
            ),
        },
        "handelsdagen_metalen": (
            "de handelsdagen van Euronext Amsterdam volgens een vaste regel: werkdagen, behalve 1 januari, Goede "
            "Vrijdag, Paasmaandag, 1 mei en 25 en 26 december; de Amsterdamse tijd volgt de Europese zomertijd"
        ),
        "koersbron": {
            "munten": (
                "de afgesloten dagkaarsen van Kraken in euro (bitcoin XBTEUR, ether ETHEUR) voor het slot; voor de "
                "koers van het moment het midden van de beste bied- en laatprijs van Kraken"
            ),
            "metalen": (
                "de koers van de oefenrekening van Trading 212 voor de notering in euro op Euronext Amsterdam van "
                "de ETC's van WisdomTree (goud PHAUa_EQ, zilver PHAGa_EQ); de rekening houdt van elk één stuk aan, "
                "alleen als koersbron, en de run plaatst zelf nooit een order"
            ),
            "dagslot_metalen": (
                "de oefenrekening geeft geen geschiedenis: het dagslot van een beursdag is de koers die een run op "
                "die dag als eerste tijdens de handel opvroeg, in de regel dus die van 10:10 Amsterdamse tijd; beide "
                "deelnemers krijgen hetzelfde dagslot"
            ),
            "meetfout": (
                f"een koers die meer dan {round(100 * MAX_SPRONG)} procent afwijkt van het laatste slot van die "
                "markt geldt als meetfout en wordt niet gebruikt"
            ),
        },
        "dossier": (
            "het dossier loopt door op de reeks van vóór live: voor de munten de dagkaarsen van Kraken, zonder gat; "
            "voor de metalen de intrinsieke waarde van WisdomTree in euro tot en met de laatste dag van de "
            "vastgelegde bestanden, en daarna de koers van de beurs in euro. Dagen daartussen zonder koers staan "
            "niet in het dossier. Een beursdag waarop de run geen koers opvroeg, staat er ook niet in"
        ),
        "dag": (
            "een koers hoort bij de kalenderdag (UTC) waarop hij loopt; een dagkaars die om middernacht sluit, is "
            "van de dag ervoor, en het besluit dat kort na middernacht valt hoort bij die dag: daar gaan ook de "
            "modelkosten af en in die kalendermaand tellen ze voor het maandplafond"
        ),
        "begin": (
            "live begint voor een markt op de dag waarvoor de run voor het eerst een vraag stelt; dat wordt "
            "vastgelegd vóór de vraag uitgaat. Vóór de eerste live dag uit de aanmelding stelt de run geen vraag. "
            "Wat er daarvóór aan koersen bijkomt, is alleen voorgeschiedenis"
        ),
        "vastleggen": (
            "het antwoord van het model gaat eerst het antwoordenboek in; daarna schrijft de run het besluit in "
            "het besluitenboek en de vingerafdruk van die regel in een ketting, de getuige. Elke regel van het "
            "besluitenboek draagt een willekeurig getal, zodat uit de vingerafdruk niets terug te rekenen is. De "
            "getuige bevat geen koers en geen besluit. Na elke run gaat ze als commit naar GitHub, naar een tak "
            "waarop de sessie van die run mag schrijven: het moment waarop GitHub die commit ontving, staat in het "
            "overzicht dat GitHub zelf bijhoudt, en bewijst dat de regels er toen lagen. Lukt het sturen niet, dan "
            "stuurt een volgende run het hele bestand alsnog en is het bewijs voor die regels zoveel later. Een "
            "besluit telt alleen als het is vastgelegd terwijl de dag nog liep. Een regel die later dan "
            f"{GETUIGE_SPELING // timedelta(minutes=1)} minuten na zijn eigen tijdstip in de getuige kwam, wordt bij "
            "elke meting gemeld"
        ),
        "uitvoering": (
            "meteen nadat het besluit is vastgelegd, vraagt de run de koers van dat moment op en legt die vast; "
            "het besluit wordt tegen die koers uitgevoerd, met de kosten en de wachttijd van de markt. Een "
            "voorstel dat door de wachttijd moet wachten, wordt uitgevoerd tegen de koers die is vastgelegd op de "
            "eerste dag dat het mag. Is er geen koers vastgelegd, dan geldt het eerstvolgende dagslot van die "
            "markt. Een latere run legt voor een oude dag nooit alsnog een koers vast. De tegenstanders handelen "
            "tegen dezelfde koersen"
        ),
        "gemist": (
            "draaide de run niet op tijd, dan is er die dag geen besluit en blijft de positie staan; voor de lat "
            "is het een handelsdag waarop niets gevraagd is. Voor een metaal zonder koers op die dag wordt de dag "
            "geteld uit de kalender van de beurs"
        ),
        "storing": (
            f"kregen bij een vraag minder dan {MIN_EENS} van de {HERHALINGEN} herhalingen een antwoord van de API, "
            "dan stelt die run voor die deelnemer geen nieuwe vraag meer; een latere run op dezelfde dag vraagt de "
            "markten die nog open staan"
        ),
        "afgebroken_tijdens_een_vraag": naspelen.vast()["afgebroken_tijdens_een_vraag"],
        "niet_op_tijd_vastgelegd": (
            "staat een antwoord in het antwoordenboek maar is het besluit niet vastgelegd terwijl de dag nog liep, "
            "dan telt het niet: geen besluit, de positie blijft staan, de kosten blijven geboekt"
        ),
        "fout_in_de_opzet": naspelen.vast()["fout_in_de_opzet"],
        "maandplafond": (
            "live telt per kalendermaand de kosten van het naspelen van dezelfde maand mee; hield het plafond de "
            "eerste vraag van een markt tegen, dan is live voor die markt nog niet begonnen"
        ),
        "volgorde": "een deelnemer gaat pas live als zijn naspelen een uitkomst heeft, of als hij geen schone tijd heeft",
        "meetmomenten": (
            "bij de aanmelding liggen drie datums vast: de dag vóór 3, 6 en 12 maanden na de eerste live dag. Een "
            "meting telt de dagen tot en met die datum; begint live door een storing later dan aangemeld, dan "
            "blijven de datums staan. Na de laatste datum stelt de run geen vragen meer"
        ),
        "modelkosten_in_euro": naspelen.vast()["modelkosten_in_euro"],
        "dubbele_kosten": naspelen.vast()["dubbele_kosten"],
        "willekeurige_handelaren": lat.WILLEKEURIGE_HANDELAREN,
        "willekeur_zaad": lat.WILLEKEUR_ZAAD,
        "zekerheid": lat.ZEKERHEID,
    }


class LiveFout(RuntimeError):
    """De bestanden van live horen niet bij elkaar, of er klopt iets niet dat eerst moet worden uitgezocht."""


class Bezet(RuntimeError):
    """Er draait al een run op deze map."""


def zonder_getallen(fout: BaseException) -> str:
    """De melding van een onverwachte fout, zonder getallen met cijfers achter de komma: daar kan een koers in staan."""
    return re.sub(r"\d+[.,]\d+", "#", " ".join(str(fout).split()))[:400]


# ----------------------------------------------------------------------- de kalender


def _laatste_zondag(jaar: int, maand: int) -> date:
    dag = date(jaar, maand, 31)  # alleen voor maart en oktober
    return dag - timedelta(days=(dag.weekday() + 1) % 7)


def amsterdam(tijd: datetime) -> datetime:
    """De klok in Amsterdam, zonder tijdzone eraan.

    Wintertijd is UTC plus één uur. Zomertijd, UTC plus twee, loopt van de laatste zondag
    van maart tot de laatste zondag van oktober, met de wissel om 01:00 UTC.
    """
    tijd = tijd.astimezone(UTC)
    begin = datetime.combine(_laatste_zondag(tijd.year, 3), time(1), UTC)
    eind = datetime.combine(_laatste_zondag(tijd.year, 10), time(1), UTC)
    return (tijd + timedelta(hours=2 if begin <= tijd < eind else 1)).replace(tzinfo=None)


def is_handelsdag(dag: date) -> bool:
    """Is dit een handelsdag van Euronext Amsterdam, volgens de vaste regel?"""
    return laders.is_target_werkdag(dag)


def beurs_open(tijd: datetime) -> bool:
    """Loopt op dit moment de handel in Amsterdam, met een rand van vijf minuten aan beide kanten?"""
    plaatselijk = amsterdam(tijd)
    if not is_handelsdag(plaatselijk.date()):
        return False
    dicht = HALVE_DAG_DICHT if (plaatselijk.month, plaatselijk.day) in HALVE_DAGEN else BEURS_DICHT
    return BEURS_OPEN <= plaatselijk.time() < dicht


def net_gesloten(tijd: datetime) -> date | None:
    """De handelsdag waarvan de handel hooguit ``MELD_ZONDER_KOERS`` geleden sloot, of ``None``."""
    plaatselijk = amsterdam(tijd)
    for dag in (plaatselijk.date(), plaatselijk.date() - _DAG):
        if is_handelsdag(dag):
            dicht = HALVE_DAG_DICHT if (dag.month, dag.day) in HALVE_DAGEN else BEURS_DICHT
            if timedelta(0) <= plaatselijk - datetime.combine(dag, dicht) <= MELD_ZONDER_KOERS:
                return dag
    return None


def maanden_later(dag: date, maanden: int) -> date:
    """Dezelfde dag zoveel maanden later; bestaat die dag niet, dan de laatste dag van die maand."""
    jaar, maand = divmod(dag.year * 12 + dag.month - 1 + maanden, 12)
    maand += 1
    volgende = date(jaar + (maand == 12), maand % 12 + 1, 1)
    return date(jaar, maand, min(dag.day, (volgende - _DAG).day))


def meetdagen(eerste_live_dag: date) -> dict[int, date]:
    """Per meetmoment de laatste dag die meetelt: de dag vóór 3, 6 en 12 maanden na de eerste live dag."""
    return {maanden: maanden_later(eerste_live_dag, maanden) - _DAG for maanden in MEETMOMENTEN}


def _dagen_zonder_koers(markt: str, eerste: date, laatste: date, met_koers: set[date]) -> int:
    """Handelsdagen van de markt van ``eerste`` tot en met ``laatste`` waarvan de reeks geen koers heeft."""
    aantal, dag = 0, eerste
    while dag <= laatste:
        if dag not in met_koers and (markt in MUNTEN or is_handelsdag(dag)):
            aantal += 1
        dag += _DAG
    return aantal


# ---------------------------------------------------------------------- de bestanden


def paden(staat: str | Path, naam: str) -> dict[str, Path]:
    """Waar de bestanden van één deelnemer staan."""
    staat = Path(staat)
    return {
        "kasboek": staat / f"kasboek-{ARENA}-{naam}.jsonl",
        "boek": staat / f"boek-{ARENA}-{naam}.jsonl",
        "besluiten": staat / f"besluiten-{naam}.jsonl",
        "uitvoerkoers": staat / f"uitvoerkoers-{naam}.jsonl",
    }


def reekspad(staat: str | Path, markt: str) -> Path:
    return Path(staat) / f"reeks-{markt}.jsonl"


def _schrijf_regel(pad: Path, regel: dict) -> None:
    """Zet één regel achteraan en wacht tot hij op schijf staat."""
    pad.parent.mkdir(parents=True, exist_ok=True)
    with open(pad, "ab") as bestand:
        bestand.write(vaste_json(regel) + b"\n")
        bestand.flush()
        os.fsync(bestand.fileno())


def _lees_regels(pad: Path, wat: str) -> list[dict]:
    if not pad.exists():
        return []
    regels = []
    with open(pad, encoding="utf-8") as bestand:
        for nummer, regel in enumerate(bestand, 1):
            if not regel.strip():
                continue
            try:
                inhoud = json.loads(regel)
            except ValueError as fout:
                raise LiveFout(f"{pad}, regel {nummer}: onleesbare regel in {wat}") from fout
            if not isinstance(inhoud, dict):
                raise LiveFout(f"{pad}, regel {nummer}: onleesbare regel in {wat}")
            regels.append(inhoud)
    return regels


@dataclass(frozen=True)
class Rij:
    """Eén dagslot in de reeks van live."""

    tijd: datetime  # het slot: bij een munt het eind van de dagkaars, bij een metaal het moment van opvragen
    slot: float
    bron: str
    opgehaald: datetime


def lees_reeks(staat: str | Path, markt: str) -> list[Rij]:
    """De reeks van één markt, oud naar nieuw. Weigert een reeks die niet oploopt of twee koersen op één dag heeft."""
    pad, rijen = reekspad(staat, markt), []
    for nummer, regel in enumerate(_lees_regels(pad, "de reeks"), 1):
        try:
            rij = Rij(tekst_naar_tijd(regel["tijd"]), float(regel["slot"]), str(regel["bron"]), tekst_naar_tijd(regel["opgehaald"]))
        except (KeyError, TypeError, ValueError) as fout:
            raise LiveFout(f"{pad}, regel {nummer}: onleesbare koers in de reeks") from fout
        if rijen and not lat.dag_van(rijen[-1].tijd) < lat.dag_van(rij.tijd):
            raise LiveFout(f"{pad}, regel {nummer}: de reeks loopt niet op, of heeft twee koersen op één dag")
        rijen.append(rij)
    return rijen


def _voeg_toe_aan_reeks(staat: Path, markt: str, rij: Rij) -> None:
    _schrijf_regel(
        reekspad(staat, markt),
        {"tijd": tijd_naar_tekst(rij.tijd), "slot": rij.slot, "bron": rij.bron, "opgehaald": tijd_naar_tekst(rij.opgehaald)},
    )


@dataclass(frozen=True)
class Uitvoerkoers:
    """De koers op het moment van een besluit: daartegen wordt het uitgevoerd."""

    markt: str
    stap: datetime  # de stap waarvan het besluit net was vastgelegd
    opent: datetime  # het moment waarop de koers is opgevraagd
    open: float
    bron: str


def lees_uitvoerkoersen(pad: str | Path) -> dict[str, dict[datetime, Uitvoerkoers]]:
    """De vastgelegde koersen van één deelnemer, per markt en per stap."""
    pad = Path(pad)
    per_markt: dict[str, dict[datetime, Uitvoerkoers]] = {}
    for nummer, regel in enumerate(_lees_regels(pad, "de vastgelegde koersen"), 1):
        try:
            koers = Uitvoerkoers(
                str(regel["markt"]), tekst_naar_tijd(regel["stap"]), tekst_naar_tijd(regel["opent"]), float(regel["open"]),
                str(regel["bron"]),
            )
        except (KeyError, TypeError, ValueError) as fout:
            raise LiveFout(f"{pad}, regel {nummer}: onleesbare koers") from fout
        if koers.stap in per_markt.setdefault(koers.markt, {}):
            raise LiveFout(f"{pad}, regel {nummer}: voor deze stap is al een koers vastgelegd")
        per_markt[koers.markt][koers.stap] = koers
    return per_markt


class Besluitenboek:
    """Het besluitenboek van één deelnemer: één regel per handelsdag van elke markt, in de volgorde van vastleggen.

    Een markt begint met een regel van het soort ``begin``, geschreven vóór de eerste
    vraag uitgaat. Daarna komt er per stap één regel: gevraagd, tegengehouden door het
    maandplafond, gemist, of niet op tijd vastgelegd. Het bestand wordt alleen aangevuld.
    """

    def __init__(self, pad: str | Path):
        self.pad = Path(pad)
        self.regels: list[dict] = []
        self._begin: dict[str, dict] = {}
        self._stappen: dict[tuple[str, str], dict] = {}
        for nummer, regel in enumerate(_lees_regels(self.pad, "het besluitenboek"), 1):
            try:
                self._neem_op(regel)
            except (KeyError, TypeError, ValueError) as fout:
                raise LiveFout(f"{self.pad}, regel {nummer}: onleesbare regel in het besluitenboek") from fout

    def _neem_op(self, regel: dict) -> None:
        soort, markt, nu = regel["soort"], regel["markt"], regel["nu"]
        tekst_naar_tijd(regel["vastgelegd"]), date.fromisoformat(regel["dag"])
        if soort == BEGIN:
            if markt in self._begin:
                raise LiveFout(f"{self.pad}: live is voor {markt} al begonnen")
            self._begin[markt] = regel
        elif soort in STAPPEN:
            if markt not in self._begin or nu < self._begin[markt]["nu"]:
                raise LiveFout(f"{self.pad}: een stap van {markt} vóór het begin van live")
            if (markt, nu) in self._stappen:
                raise LiveFout(f"{self.pad}: de stap van {nu} voor {markt} staat er al in")
            self._stappen[(markt, nu)] = regel
        else:
            raise LiveFout(f"{self.pad}: onbekend soort regel {soort!r}")
        self.regels.append(regel)

    def begin(self, markt: str) -> dict | None:
        """De regel waarmee live voor deze markt begon, of ``None``."""
        return self._begin.get(markt)

    def stap(self, markt: str, nu: str) -> dict | None:
        """De regel van deze stap, of ``None`` als hij nog niet is vastgelegd."""
        return self._stappen.get((markt, nu))

    def schrijf(self, regel: dict) -> None:
        self._neem_op(regel)
        _schrijf_regel(self.pad, regel)


class Getuige:
    """Een ketting van vingerafdrukken: van elke regel in een besluitenboek één regel, zonder de inhoud.

    In de getuige staat geen koers en geen besluit, alleen wie, wanneer en de
    vingerafdruk. Elke regel van een besluitenboek bevat een willekeurig getal, zodat
    uit de vingerafdruk niets terug te rekenen is. De getuige kan daarom naar een
    openbare plek. Elke regel bevat de vingerafdruk van de regel ervoor: wie er achteraf
    een verandert of weghaalt, breekt de ketting.
    """

    def __init__(self, pad: str | Path):
        self.pad = Path(pad)
        self.regels = _lees_regels(self.pad, "de getuige")
        problemen = self.problemen()
        if problemen:
            raise LiveFout(f"{self.pad}: {problemen[0]}")

    def problemen(self) -> list[str]:
        problemen, vorige = [], "0" * 64
        for plek, regel in enumerate(self.regels, 1):
            kern = {sleutel: waarde for sleutel, waarde in regel.items() if sleutel != "hash"}
            if regel.get("nr") != plek or regel.get("vorige") != vorige:
                problemen.append(f"regel {plek} van de getuige sluit niet aan op de regel ervoor")
            if regel.get("hash") != vingerafdruk(vaste_json(kern)):
                problemen.append(f"regel {plek} van de getuige is achteraf veranderd")
            vorige = regel.get("hash", "")
        return problemen

    def kent(self, deelnemer: str) -> set[str]:
        """De vingerafdrukken van de regels van deze deelnemer."""
        return {regel["regel"] for regel in self.regels if regel.get("deelnemer") == deelnemer}

    def schrijf(self, deelnemer: str, regel: dict, tijd: datetime) -> None:
        kern = {
            "nr": len(self.regels) + 1,
            "tijd": tijd_naar_tekst(tijd),
            "deelnemer": deelnemer,
            "regel": vingerafdruk(vaste_json(regel)),
            "vorige": self.regels[-1]["hash"] if self.regels else "0" * 64,
        }
        nieuw = {**kern, "hash": vingerafdruk(vaste_json(kern))}
        _schrijf_regel(self.pad, nieuw)
        self.regels.append(nieuw)


class Slot:
    """Houdt een tweede run buiten de map zolang de eerste loopt.

    Een slot dat ouder is dan ``SLOT_VERLOPEN`` is van een run die is afgebroken: dat
    wordt overgenomen.
    """

    def __init__(self, pad: str | Path, klok: Callable[[], datetime]):
        self.pad = Path(pad)
        self._klok = klok

    def _sinds(self) -> datetime:
        try:
            return tekst_naar_tijd(json.loads(self.pad.read_text(encoding="utf-8"))["sinds"])
        except (OSError, ValueError, KeyError, TypeError):
            try:
                return datetime.fromtimestamp(self.pad.stat().st_mtime, UTC)
            except OSError:
                return self._klok()

    def __enter__(self) -> "Slot":
        self.pad.parent.mkdir(parents=True, exist_ok=True)
        for poging in range(2):
            try:
                greep = os.open(self.pad, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                break
            except FileExistsError:
                sinds = self._sinds()
                if poging or self._klok() - sinds < SLOT_VERLOPEN:
                    raise Bezet(f"er draait al een run sinds {tijd_naar_tekst(sinds)}") from None
                self.pad.unlink(missing_ok=True)
        with os.fdopen(greep, "wb") as bestand:
            bestand.write(vaste_json({"sinds": tijd_naar_tekst(self._klok()), "pid": os.getpid()}) + b"\n")
        return self

    def __exit__(self, *fout) -> None:
        self.pad.unlink(missing_ok=True)


# ----------------------------------------------------------------------- de reeksen


def werk_bij(markten: Sequence[Markt], staat: str | Path, bronnen: Bronnen, nu: datetime) -> tuple[dict, dict, dict]:
    """Vul per markt de reeks aan met wat er sinds de vorige run bij is gekomen.

    Geeft per markt de reeks, het aantal nieuwe koersen, en per markt waar het niet
    lukte de reden. Een markt waar het niet lukt, houdt de reeks die ze had: er wordt
    nooit een gat of een twijfelachtige koers in gezet.
    """
    staat = Path(staat)
    reeksen = {markt.naam: lees_reeks(staat, markt.naam) for markt in markten}
    nieuw, problemen = {markt.naam: 0 for markt in markten}, {}

    def laatste(markt: Markt) -> tuple[datetime, float]:
        rijen = reeksen[markt.naam]
        return (rijen[-1].tijd, rijen[-1].slot) if rijen else (markt.koersen[-1].tijd, markt.koersen[-1].slot)

    def erbij(markt: Markt, rij: Rij) -> None:
        _voeg_toe_aan_reeks(staat, markt.naam, rij)
        reeksen[markt.naam].append(rij)
        nieuw[markt.naam] += 1

    middernacht = datetime(nu.year, nu.month, nu.day, tzinfo=UTC)  # het slot van de dagkaars van gisteren
    for markt in markten:
        if markt.naam not in MUNTEN:
            continue
        tijd, slot = laatste(markt)
        if tijd >= middernacht:
            continue  # de reeks is bij
        try:
            kaarsen = bronnen.kaarsen(markt.naam)
        except RuntimeError as fout:  # een BronFout: op dit moment geen kaarsen
            problemen[markt.naam] = str(fout)
            continue
        aansluiting = next((kaars for kaars in kaarsen if kaars.tijd == tijd), None)
        erna = [kaars for kaars in kaarsen if tijd < kaars.tijd <= nu]
        if aansluiting is None:
            problemen[markt.naam] = "de dagkaarsen van Kraken sluiten niet aan op de reeks"
        elif aansluiting.slot != slot:
            problemen[markt.naam] = "Kraken geeft voor de laatste dag van de reeks een ander slot dan in de reeks staat"
        elif any(deze.tijd - vorige.tijd != _DAG for vorige, deze in zip([aansluiting, *erna], erna)):
            problemen[markt.naam] = "in de dagkaarsen van Kraken ontbreekt een dag"
        elif not erna or erna[-1].tijd < middernacht:
            problemen[markt.naam] = "de dagkaars van gisteren ligt bij Kraken nog niet vast"
        else:
            paar = laders.KRAKEN_PAREN[markt.naam]
            for kaars in erna:
                erbij(markt, Rij(kaars.tijd, kaars.slot, f"kraken:{paar}:dagkaars", nu))

    metalen = [markt for markt in markten if markt.naam in METALEN]
    nodig = [
        markt for markt in metalen
        if not (reeksen[markt.naam] and lat.dag_van(reeksen[markt.naam][-1].tijd) == nu.date())
    ]
    if nodig and beurs_open(nu):
        meting = bronnen.nu([markt.naam for markt in nodig])
        moment = meting.tijd.replace(microsecond=0)
        for markt in nodig:
            tijd, slot = laatste(markt)
            if markt.naam in meting.problemen:
                problemen[markt.naam] = meting.problemen[markt.naam]
            elif not beurs_open(meting.tijd) or moment.date() != nu.date():
                problemen[markt.naam] = "het antwoord van de oefenrekening kwam pas na het sluiten van de beurs"
            elif not lat.dag_van(tijd) < lat.dag_van(moment):
                problemen[markt.naam] = "de reeks heeft voor vandaag of later al een koers"
            elif abs(meting.prijzen[markt.naam] / slot - 1.0) > MAX_SPRONG:
                problemen[markt.naam] = (
                    f"de koers van de oefenrekening wijkt meer dan {round(100 * MAX_SPRONG)} procent af van het "
                    "laatste slot: dat geldt als meetfout"
                )
            else:
                erbij(markt, Rij(moment, meting.prijzen[markt.naam], meting.bron[markt.naam], meting.tijd))
    return reeksen, nieuw, problemen


def live_markt(markt: Markt, rijen: Sequence[Rij], koersen: Mapping[datetime, Uitvoerkoers]) -> Markt:
    """De markt zoals één deelnemer haar live speelt: de reeks van vóór live, de reeks van live en zijn koersen.

    Uitvoeren gaat hier tegen de opening van de volgende koers. Die opening is de koers
    die de run vastlegde meteen na het besluit van de dag ervoor. Is er toen geen koers
    vastgelegd, dan is de opening het slot van de dag zelf: het eerstvolgende dagslot.
    """
    oud = [
        koers if koers.open is not None and koers.opent is not None
        else replace(koers, open=koers.slot, opent=koers.tijd - _SECONDE)
        for koers in markt.koersen
    ]
    nieuw, vorige = [], oud[-1].tijd if oud else None
    for rij in rijen:
        if vorige is not None and not vorige < rij.tijd:
            raise LiveFout(f"de reeks van {markt.naam} sluit niet aan op de koersen van vóór live")
        vast = koersen.get(vorige) if vorige is not None else None
        if vast is not None and not vorige <= vast.opent < rij.tijd:
            raise LiveFout(f"een vastgelegde koers van {markt.naam} valt niet tussen zijn besluit en het volgende slot")
        if vast is None:
            nieuw.append(Koers(markt.naam, rij.tijd, rij.slot, open=rij.slot, opent=rij.tijd - _SECONDE))
        else:
            nieuw.append(Koers(markt.naam, rij.tijd, rij.slot, open=vast.open, opent=vast.opent))
        vorige = rij.tijd
    return replace(markt, veld=replace(markt.veld, uitvoerprijs="open"), koersen=tuple(oud + nieuw))


# -------------------------------------------------------------------------- het loket


class _LuiModel:
    """Maakt het echte model pas als er echt iets gevraagd wordt. Een run die niets vraagt, heeft geen sleutel nodig."""

    def __init__(self, naam: str, maak: Callable[[], object]):
        self.naam = naam
        self._maak = maak
        self._model = None

    def prompt_tokens(self, vraag: Vraag) -> int:
        return bovengrens_tokens(vraag)

    def stel(self, vraag: Vraag, max_uitvoer: int):
        if self._model is None:
            self._model = self._maak()
        return self._model.stel(vraag, max_uitvoer)


class LiveLoket(Loket):
    """De modelkamer van één deelnemer in live, voor zijn vier markten samen.

    Het besluitenboek zegt wat er met een oude stap gebeurd is; het loket geeft dan
    precies dat terug. Alleen de stap die nu loopt (``vers``) kan aan het model gevraagd
    worden. De klok van het kasboek loopt mee met de wereld, zoals in het naspelen: de
    kosten vallen op de handelsdag waar het besluit bij hoort.
    """

    def __init__(
        self,
        model,
        teller: Kostenteller,
        post: str,
        boekpad: str | Path,
        *,
        max_uitvoer: int,
        besluiten: Besluitenboek,
        vers: Mapping[str, str],
        leg_vast: Callable[[dict], None] | None = None,
        echte_klok: Callable[[], datetime] | None = None,
        mag_vragen: bool = True,
        meld: Callable[[str], None] | None = None,
    ):
        super().__init__(model, teller, post, boekpad, max_uitvoer=max_uitvoer, mag_vragen=mag_vragen, meld=meld)
        self.besluiten = besluiten
        self.vers = dict(vers)  # per markt het moment van de stap die in deze run gevraagd mag worden
        self.gehaperd = ""  # de storing waarna deze run geen nieuwe vraag meer stelt
        self._leg_vast = leg_vast
        self._echte_klok = echte_klok if echte_klok is not None else (lambda: datetime.now(UTC))

    def is_vers(self, markt: str, nu: str) -> bool:
        return self.vers.get(markt) == nu

    @property
    def afgebroken_bij(self) -> str | None:
        """De markt van de vraag waarin een eerdere run hard afbrak, zolang die niet is afgehandeld."""
        return None if self._afgebroken is None else str(self._afgebroken["markt"])

    def _uit_het_boek(self, vraag: Vraag, markt: str) -> dict:
        if self._afgebroken_is(vraag):
            self._vergeet_merkteken()  # het antwoord haalde het boek nog: er is niets afgebroken
        self.uit_het_boek[markt] = self.uit_het_boek.get(markt, 0) + 1
        return self.boek.beantwoord(vraag)

    def _niet(self, vraag: Vraag, melding: str, soort: str) -> dict:
        verslag = self.kamer.niet_gevraagd(vraag, melding, soort)
        if soort == VERLOPEN:
            # De vraag is wel gesteld en betaald. Het verslag zegt wat er geboekt is, zodat het kasboek na te rekenen blijft.
            bewaard = self.boek.beantwoord(vraag)
            verslag["verlopen_posten"], verslag["verlopen_dollar"] = len(bewaard["antwoorden"]), bewaard["dollar"]
        return verslag

    def beantwoord(self, vraag: Vraag) -> dict:
        markt, nu, dag = self._markt, tijd_naar_tekst(self._wereld.nu), self._nu().date().isoformat()
        regel, kent, vers = self.besluiten.stap(markt, nu), self.boek.kent(vraag), self.is_vers(markt, nu)
        if regel is not None:
            soort = regel["soort"]
            if regel.get("vraag") != vraag.afdruk():
                raise LiveFout(
                    f"de vraag van {dag} voor {markt} is nu een andere dan toen ze werd vastgelegd: de reeks, de koersen "
                    "en het besluitenboek horen niet bij elkaar"
                )
            if kent != (soort in (GEVRAAGD, VERLOPEN)):
                raise LiveFout(
                    f"het besluitenboek en het antwoordenboek spreken elkaar tegen over de vraag van {dag} voor {markt}"
                )
            return self._uit_het_boek(vraag, markt) if soort == GEVRAAGD else self._niet(vraag, regel["melding"], soort)
        if kent:
            # Het antwoord staat in het boek, het besluit is nog niet vastgelegd. Loopt de dag nog, dan gebeurt dat nu.
            return self._uit_het_boek(vraag, markt) if vers else self._niet(vraag, TEKST_VERLOPEN, VERLOPEN)
        if not self.mag_vragen:
            raise Onderbroken(f"het besluitenboek is niet bij: de stap van {dag} voor {markt} staat er niet in")
        if self._afgebroken_is(vraag):
            return self._handel_af(vraag, markt, dag)
        if not vers:
            return self._niet(vraag, TEKST_GEMIST, GEMIST)
        if self.kamer.knelpunt(vraag) == MAAND:
            return self.boek.beantwoord(vraag)  # de modelkamer weigert zelf en zegt waarom; er gaat niets uit
        if self._afgebroken is not None:
            # De run handelt een afgebroken vraag af vóór hij aan iets nieuws begint. Hier komen kan dus niet.
            raise LiveFout(
                f"een eerdere run brak af tijdens de vraag van {self._afgebroken['dag']} voor {self._afgebroken['markt']}, "
                f"maar deze run komt eerst bij een andere nieuwe vraag ({dag}, {markt})"
            )
        if self.gehaperd:
            raise Onderbroken(
                f"een vraag kreeg te weinig antwoorden van de API ({self.gehaperd}); deze run stelt geen nieuwe vraag "
                "meer, een latere run vraagt wat nog open staat"
            )
        if self.besluiten.begin(markt) is None:
            if self._leg_vast is None:
                raise LiveFout(f"live kan voor {markt} niet beginnen: deze run legt niets vast")
            self._leg_vast(
                {"soort": BEGIN, "markt": markt, "nu": nu, "dag": dag, "vastgelegd": tijd_naar_tekst(self._echte_klok())}
            )
        self._leg_merkteken(vraag, markt, dag)
        try:
            verslag = self.boek.beantwoord(vraag)
        except Exception:
            self._merkteken.unlink(missing_ok=True)  # de API nam de vraag niet aan: na het herstel wordt ze alsnog gesteld
            raise
        self._merkteken.unlink(missing_ok=True)
        self.gesteld[markt] = self.gesteld.get(markt, 0) + 1
        if haperde(verslag):
            self.gehaperd = next(
                (str(a["opmerking"]) for a in verslag["antwoorden"] if str(a["opmerking"]).startswith("geen antwoord")),
                "geen antwoord",
            )
        return verslag


# ------------------------------------------------------------------------- spelen


def soort_van(stap: dict) -> str:
    """Wat er bij deze stap met de vraag gebeurde."""
    verslag = stap.get("model")
    if verslag is None:
        raise LiveFout(f"bij de stap van {stap['nu']} is geen vraag opgesteld")
    if not verslag["melding"]:
        return GEVRAAGD
    if verslag.get("plafond") in (MAAND, GEMIST, VERLOPEN):
        return verslag["plafond"]
    raise LiveFout(f"de vraag van {stap['nu']} is niet gesteld, om een onbekende reden ({verslag['melding']})")


def kern_van(markt: str, stap: dict) -> dict:
    """Wat van een stap in het besluitenboek komt, en wat een latere run precies zo moet terugvinden."""
    return {
        "markt": markt,
        "nu": stap["nu"],
        "dag": lat.dag_van(tekst_naar_tijd(stap["nu"])).isoformat(),
        "dossier": stap["dossier"],
        "besluit": stap["besluit"],
        "oordeel": stap["oordeel"],
        "vraag": stap["model"]["vraag"]["afdruk"],
        "soort": soort_van(stap),
        "melding": stap["model"]["melding"],
    }


def _speel(
    markten: Sequence[Markt],
    loket: LiveLoket,
    eerste: Mapping[str, date],
    laatste: Mapping[str, date],
    *,
    apart_proces: bool,
    verboden: Sequence[str],
    na_stap: Callable[[Markt, dict], None],
) -> list[Spel]:
    """Speel de markten van één deelnemer door elkaar in klokvolgorde. Na elke stap volgt ``na_stap``."""
    partijen: list[tuple[Markt, Partij]] = []
    try:
        for markt in markten:
            partij = Partij(
                markt.wereld(eerste[markt.naam], laatste[markt.naam]),
                HANDELAAR,
                markt.instellingen(),
                apart_proces=apart_proces,
                verboden_paden=[*markt.veld.verboden_paden, *verboden],
                model=loket,
            )
            partijen.append((markt, partij))
        while True:
            wachtend = [
                (partij.volgend_moment, nummer)
                for nummer, (_, partij) in enumerate(partijen)
                if partij.volgend_moment is not None
            ]
            if not wachtend:
                break
            markt, partij = partijen[min(wachtend)[1]]
            loket.aan_de_beurt(markt.naam, partij.wereld)
            na_stap(markt, partij.stap())
    finally:
        for _, partij in partijen:
            partij.sluit()
    return [
        Spel(
            markt,
            partij.uitkomst(),
            markt.dagen(eerste[markt.naam], laatste[markt.naam]),
            loket.gesteld.get(markt.naam, 0),
            loket.uit_het_boek.get(markt.naam, 0),
        )
        for markt, partij in partijen
    ]


def _teller(deelnemer: Deelnemer, staat: Path, naspelen_uit: str | Path | None) -> Kostenteller:
    """Het kasboek van live. De kosten van het naspelen van dezelfde kalendermaand tellen mee voor het maandplafond."""
    naam, post = deelnemer.naam, f"{deelnemer.naam}-{naspelen.ARENA}"
    ook = [] if naspelen_uit is None else [naspelen.paden(naspelen_uit, naspelen.ARENA, naam)["kasboek"]]
    return Kostenteller(
        paden(staat, naam)["kasboek"],
        {naam: deelnemer.maandplafond, post: deelnemer.eenmalig[NASPELEN]},
        eenmalig=[post],
        telt_mee={post: naam},
        ook_lezen=ook,
    )


def _verse_stap(
    markt: str, rijen: Sequence[Rij], nu: datetime, einde: date | None, begin: date | None = None
) -> datetime | None:
    """Het moment van de stap die op dit moment nog gevraagd kan worden, of ``None``."""
    if not rijen:
        return None
    tijd = rijen[-1].tijd
    if begin is not None and lat.dag_van(tijd) < begin:
        return None  # live begint niet vóór de dag waarop het is aangemeld
    if einde is not None and lat.dag_van(tijd) > einde:
        return None  # na het laatste meetmoment stelt de run geen vragen meer
    if markt in MUNTEN:
        return tijd if tijd <= nu < tijd + LAAT else None
    return tijd if tijd <= nu and tijd.date() == nu.date() and beurs_open(nu) else None


def _draai_deelnemer(
    markten: Sequence[Markt],
    deelnemer: Deelnemer,
    staat: Path,
    reeksen: Mapping[str, Sequence[Rij]],
    *,
    bronnen: Bronnen,
    maak_model: Callable[[Deelnemer], object],
    naspelen_uit: str | Path | None,
    klok: Callable[[], datetime],
    einde: date | None,
    begin: date | None,
    apart_proces: bool,
) -> tuple[bool, list[str], int]:
    """De run van één deelnemer.

    Geeft terug of later opnieuw draaien nog iets kan opleveren, de meldingen, en hoeveel
    dagen er kort geleden als verloren zijn vastgelegd.
    """
    naam, waar, nu = deelnemer.naam, paden(staat, deelnemer.naam), klok()
    besluiten, getuige = Besluitenboek(waar["besluiten"]), Getuige(staat / GETUIGE)

    def leg_vast(regel: dict) -> None:
        # De getuige gaat naar een openbare plek. Met een willekeurig getal in de regel is uit zijn vingerafdruk
        # niets terug te rekenen, ook niet door wie alle koersen kent en elk mogelijk besluit probeert.
        regel = {**regel, "zout": secrets.token_hex(16)}
        besluiten.schrijf(regel)
        getuige.schrijf(naam, regel, klok())

    # Brak een run af tussen het besluitenboek en de getuige, dan komt de regel er nu alsnog in.
    bekend = getuige.kent(naam)
    alsnog = [regel for regel in besluiten.regels if vingerafdruk(vaste_json(regel)) not in bekend]
    for regel in alsnog:
        getuige.schrijf(naam, regel, klok())

    vers, actief, eerste, laatste = {}, [], {}, {}
    for markt in markten:
        rijen, begonnen = reeksen[markt.naam], besluiten.begin(markt.naam)
        stap = _verse_stap(markt.naam, rijen, nu, einde, begin)
        if stap is not None:
            vers[markt.naam] = tijd_naar_tekst(stap)
        if begonnen is None and stap is None:
            continue  # nog niet begonnen, en nu ook niets te vragen
        actief.append(markt)
        eerste[markt.naam] = date.fromisoformat(begonnen["dag"]) if begonnen is not None else lat.dag_van(stap)
        laatste[markt.naam] = lat.dag_van(rijen[-1].tijd)
        if einde is not None:
            laatste[markt.naam] = min(laatste[markt.naam], einde)  # na het laatste meetmoment komt er niets meer bij
    meldingen: dict[str, str] = {}
    if not actief:
        return False, [f"  {naam}: live is nog voor geen enkele markt begonnen en er is nu niets te vragen"], 0

    def nieuw_loket(gehaperd: str = "") -> LiveLoket:
        loket = LiveLoket(
            _LuiModel(deelnemer.model, lambda: maak_model(deelnemer)),
            _teller(deelnemer, staat, naspelen_uit),
            naam,
            waar["boek"],
            max_uitvoer=deelnemer.max_uitvoer,
            besluiten=besluiten,
            vers=vers,
            leg_vast=leg_vast,
            echte_klok=klok,
        )
        loket.gehaperd = gehaperd
        return loket

    def vang_koers(markt: Markt, stap: dict) -> str:
        """Vraag de koers van dit moment op en leg hem vast. Geeft terug wat er gebeurde, zonder de koers."""
        moment_stap, slot = tekst_naar_tijd(stap["nu"]), reeksen[markt.naam][-1].slot
        meting = bronnen.nu([markt.naam])
        if markt.naam in meting.problemen:
            return f"geen koers vastgelegd ({meting.problemen[markt.naam]}): het eerstvolgende dagslot geldt"
        moment, prijs = meting.tijd.replace(microsecond=0), meting.prijzen[markt.naam]
        op_tijd = (
            moment < moment_stap + _DAG if markt.naam in MUNTEN
            else moment.date() == moment_stap.date() and beurs_open(meting.tijd)
        )
        if moment < moment_stap or not op_tijd:
            return "geen koers vastgelegd (de dag was voorbij): het eerstvolgende dagslot geldt"
        if abs(prijs / slot - 1.0) > MAX_SPRONG:
            return "geen koers vastgelegd (de koers geldt als meetfout): het eerstvolgende dagslot geldt"
        _schrijf_regel(
            waar["uitvoerkoers"],
            {
                "markt": markt.naam,
                "stap": stap["nu"],
                "opent": tijd_naar_tekst(moment),
                "open": prijs,
                "bron": meting.bron[markt.naam],
            },
        )
        return "koers van het moment vastgelegd"

    def na_stap(markt: Markt, stap: dict) -> None:
        kern = kern_van(markt.naam, stap)
        oud = besluiten.stap(markt.naam, stap["nu"])
        if oud is not None:
            anders = [sleutel for sleutel in _KERN if oud.get(sleutel) != kern[sleutel]]
            if anders:
                raise LiveFout(
                    f"de stap van {kern['dag']} voor {markt.naam} komt nu anders uit dan in het besluitenboek staat "
                    f"({', '.join(anders)}): de reeks, de koersen en de boeken horen niet bij elkaar"
                )
            return
        if besluiten.begin(markt.naam) is None:
            if kern["soort"] != MAAND:
                raise LiveFout(f"de stap van {kern['dag']} voor {markt.naam} is gezet vóór live voor die markt begon")
            meldingen[markt.naam] = "het maandplafond hield de eerste vraag tegen: live is hier nog niet begonnen"
            return
        leg_vast({**kern, "vastgelegd": tijd_naar_tekst(klok())})
        if kern["soort"] == GEVRAAGD:
            antwoorden = stap["model"]["antwoorden"]
            van_api = sum(not str(a["opmerking"]).startswith("geen antwoord") for a in antwoorden)
            tekst = f"gevraagd, {van_api} van de {len(antwoorden)} herhalingen kregen een antwoord; besluit vastgelegd"
        elif kern["soort"] == MAAND:
            tekst = "niet gevraagd: het maandplafond is bereikt; vastgelegd"
        elif kern["soort"] == GEMIST:
            tekst = f"de dag {kern['dag']} is gemist: niet gevraagd; vastgelegd"
        else:
            tekst = f"het antwoord van {kern['dag']} is niet op tijd vastgelegd en telt niet"
        if vers.get(markt.naam) == stap["nu"] and kern["soort"] in (GEVRAAGD, MAAND):
            tekst += "; " + vang_koers(markt, stap)
        meldingen[markt.naam] = (meldingen[markt.naam] + "; " if markt.naam in meldingen else "") + tekst

    lokets: list[LiveLoket] = []

    def ronde(spelen: Sequence[Markt], gehaperd: str = "") -> str:
        """Speel deze markten van hun eerste live dag tot nu. Geeft de storing terug waarna niets nieuws meer gevraagd wordt."""
        vaste_koersen = lees_uitvoerkoersen(waar["uitvoerkoers"])
        lokets.append(nieuw_loket(gehaperd))
        _speel(
            [live_markt(markt, reeksen[markt.naam], vaste_koersen.get(markt.naam, {})) for markt in spelen],
            lokets[-1],
            eerste,
            laatste,
            apart_proces=apart_proces,
            verboden=[str(staat.resolve())],
            na_stap=na_stap,
        )
        return lokets[-1].gehaperd

    reden = ""
    try:
        # Brak een eerdere run af terwijl een vraag bij het model lag, dan wordt eerst die vraag afgehandeld, in een
        # ronde met alleen haar markt. In de volgorde van de klok kan ze achter een nieuwe vraag van een andere markt
        # liggen, en er gaat geen vraag uit zolang het lot van een eerdere onbekend is.
        wacht = nieuw_loket().afgebroken_bij
        eerst = [markt for markt in actief if markt.naam == wacht]
        gehaperd = ronde(eerst) if eerst and len(actief) > 1 else ""
        ronde(actief, gehaperd)
    except Onderbroken as fout:
        reden = str(fout)
    afgehandeld = next((loket.afgehandeld for loket in lokets if loket.afgehandeld is not None), None)

    regels, opnieuw = [f"  {naam} ({deelnemer.model}):"], bool(reden)
    if alsnog:
        regels.append(f"    {len(alsnog)} regel{'s' if len(alsnog) > 1 else ''} van het besluitenboek alsnog in de getuige gezet")
    for markt in markten:
        open_ = markt.naam in vers and besluiten.stap(markt.naam, vers[markt.naam]) is None
        if markt.naam in meldingen:
            regels.append(f"    {markt.naam}: {meldingen[markt.naam]}")
        elif open_:
            regels.append(f"    {markt.naam}: de vraag van vandaag staat nog open")
        elif markt.naam in vers:
            regels.append(f"    {markt.naam}: vandaag al gedaan")
        elif besluiten.begin(markt.naam) is None:
            regels.append(f"    {markt.naam}: nog niet begonnen, en nu niet aan de beurt")
        else:
            regels.append(f"    {markt.naam}: nu niet aan de beurt")
        # Een vraag die het maandplafond tegenhield vóór live begon, komt vandaag niet meer: opnieuw draaien helpt niet.
        opnieuw = opnieuw or (open_ and markt.naam not in meldingen)
    if afgehandeld is not None:
        regels.append(
            f"    een eerdere run brak af tijdens de vraag van {afgehandeld['dag']} voor "
            f"{afgehandeld['markt']}: ze telt als geen antwoord en het hoogste bedrag is geboekt"
        )
    if reden:
        regels.append(f"    gestopt vóór het eind: {reden}")
    # Een verloren dag is niet meer goed te maken, maar hij moet wel opvallen: er draaide een run niet of niet op
    # tijd. De melding blijft even staan, zodat ze een nieuwe poging van dezelfde run overleeft.
    verloren = sum(
        regel.get("soort") in (GEMIST, VERLOPEN) and nu - tekst_naar_tijd(regel["vastgelegd"]) <= MELD_VERLOREN
        for regel in besluiten.regels
    )
    if verloren:
        regels.append(
            f"    LET OP: {verloren} keer een dag zonder besluit vastgelegd in de laatste "
            f"{MELD_VERLOREN // timedelta(hours=1)} uur (gemist of niet op tijd)"
        )
    # Een beursdag waarop geen run tijdens de handel draaide, heeft geen koers en dus ook geen regel in het
    # besluitenboek. De eerste run na de sluiting meldt hem.
    beursdag = net_gesloten(nu)
    for markt in markten:
        begonnen = besluiten.begin(markt.naam)
        if beursdag is None or markt.naam in MUNTEN or begonnen is None or beursdag <= date.fromisoformat(begonnen["dag"]):
            continue
        if einde is not None and beursdag > einde:
            continue
        if all(lat.dag_van(rij.tijd) != beursdag for rij in reeksen[markt.naam]):
            verloren += 1
            regels.append(f"    LET OP: {markt.naam} heeft van de handelsdag {beursdag} geen koers: er draaide geen run tijdens de handel")
    return opnieuw, regels, verloren


def draai(
    markten: Sequence[Markt],
    deelnemers: Sequence[Deelnemer],
    staat: str | Path,
    *,
    bronnen: Bronnen,
    maak_model: Callable[[Deelnemer], object],
    naspelen_uit: Mapping[str, str | Path | None] | None = None,
    einde: Mapping[str, date | None] | None = None,
    begin: Mapping[str, date | None] | None = None,
    klok: Callable[[], datetime] | None = None,
    apart_proces: bool = True,
) -> tuple[int, str]:
    """De dagelijkse run: doe voor elke deelnemer alles wat nu aan de beurt is. Geeft de exitcode en de meldingen.

    ``markten`` zijn de markten met de koersen van vóór live. ``naspelen_uit`` is per
    deelnemer de map van zijn naspelen (voor het maandplafond). ``begin`` en ``einde``
    zijn per deelnemer de eerste en de laatste dag waarvoor nog gevraagd wordt.

    Wat bij de ene deelnemer misgaat, houdt de andere niet tegen. Exitcodes: 0 klaar,
    1 er staat nog iets open en later opnieuw draaien kan helpen, 4 de bestanden horen
    niet bij elkaar, 5 gestopt door een fout in de opzet, 6 er draait al een run, 8
    klaar, maar er is kort geleden een dag zonder besluit vastgelegd: een run draaide
    niet of niet op tijd.
    """
    staat = Path(staat)
    klok = klok if klok is not None else (lambda: datetime.now(UTC))
    nu = klok()
    regels = [f"Live op papier, run van {tijd_naar_tekst(nu)}:"]
    try:
        with Slot(staat / SLOT, klok):
            reeksen, nieuw, problemen = werk_bij(markten, staat, bronnen, nu)
            opnieuw, klopt_niet, opzet, verloren = False, False, False, 0
            for markt in markten:
                if markt.naam in problemen:
                    regels.append(f"  {markt.naam}: geen nieuwe koers ({problemen[markt.naam]})")
                    opnieuw = True
                elif nieuw[markt.naam]:
                    regels.append(f"  {markt.naam}: {nieuw[markt.naam]} nieuwe koers{'en' if nieuw[markt.naam] > 1 else ''} in de reeks")
            for deelnemer in deelnemers:
                try:
                    later, meldingen, zonder_besluit = _draai_deelnemer(
                        markten,
                        deelnemer,
                        staat,
                        reeksen,
                        bronnen=bronnen,
                        maak_model=maak_model,
                        naspelen_uit=(naspelen_uit or {}).get(deelnemer.naam),
                        klok=klok,
                        einde=(einde or {}).get(deelnemer.naam),
                        begin=(begin or {}).get(deelnemer.naam),
                        apart_proces=apart_proces,
                    )
                except LiveFout as fout:
                    klopt_niet = True
                    regels.append(f"  {deelnemer.naam}: KLOPT NIET: {fout}")
                except Exception as fout:  # noqa: BLE001 - zoals een verkeerde sleutel: het moet opvallen, niet de rest tegenhouden
                    opzet = True
                    regels.append(f"  {deelnemer.naam}: gestopt door een fout in de opzet ({type(fout).__name__}): {zonder_getallen(fout)}")
                else:
                    opnieuw = opnieuw or later
                    verloren += zonder_besluit
                    regels += meldingen
    except Bezet as fout:
        return 6, "\n".join([*regels, f"  niet gedraaid: {fout}"])
    except LiveFout as fout:
        return 4, "\n".join([*regels, f"  KLOPT NIET: {fout}"])
    if klopt_niet or opzet:
        regels.append("  Niet klaar: zoek eerst uit wat hierboven staat.")
        return (4 if klopt_niet else 5), "\n".join(regels)
    if opnieuw:
        regels.append("  Er staat nog iets open: later opnieuw draaien kan helpen.")
        return 1, "\n".join(regels)
    if verloren:
        regels.append("  Klaar, maar er is een dag verloren gegaan: zoek uit waarom een run niet of niet op tijd draaide.")
        return 8, "\n".join(regels)
    regels.append("  Klaar.")
    return 0, "\n".join(regels)


# --------------------------------------------------------------------------- meten


@dataclass
class Gemeten:
    """Het stuk live van één deelnemer tot en met een dag, opnieuw gespeeld uit zijn boeken, met zijn tegenstanders."""

    deelnemer: Deelnemer
    tot: date
    eerste: dict[str, date]
    spellen: list[Spel]
    tegen: list[Tegenspel]
    stuk: lat.Stuk
    gemist: dict[str, int]  # per markt: handelsdagen zonder koers
    besluiten: Besluitenboek
    koersen: dict[str, dict[datetime, Uitvoerkoers]]
    staat: Path
    naspelen_uit: Path | None
    willekeurige_handelaren: int = lat.WILLEKEURIGE_HANDELAREN
    niet_begonnen: tuple[str, ...] = ()  # de markten waar live op de meetdag nog niet begonnen was


def meet(
    markten: Sequence[Markt],
    deelnemer: Deelnemer,
    staat: str | Path,
    *,
    tot: date,
    eurusd: Sequence[Waarneming],
    naspelen_uit: str | Path | None = None,
    apart_proces: bool = True,
    willekeurige_handelaren: int = lat.WILLEKEURIGE_HANDELAREN,
    onvolledig: bool = False,
) -> Gemeten:
    """Speel het stuk live van één deelnemer opnieuw tot en met ``tot``, zonder iets te vragen of vast te leggen.

    Elke stap moet in het besluitenboek staan en er precies zo uitkomen. De reeks van een
    munt moet tot en met ``tot`` lopen. Daarna spelen de tegenstanders op dezelfde dagen
    tegen dezelfde koersen.

    Op een meetmoment moet live voor elke markt begonnen zijn. Met ``onvolledig`` blijft
    een markt waar dat nog niet zo is erbuiten: dat is voor een controle van de opstelling
    in de eerste dagen, en daar hoort geen lat bij.
    """
    staat, naam, waar = Path(staat), deelnemer.naam, paden(staat, deelnemer.naam)
    besluiten, vaste_koersen = Besluitenboek(waar["besluiten"]), lees_uitvoerkoersen(waar["uitvoerkoers"])
    actief, eerste, gemist, niet_begonnen = [], {}, {}, []
    for markt in markten:
        rijen, begin = lees_reeks(staat, markt.naam), besluiten.begin(markt.naam)
        if begin is None or date.fromisoformat(begin["dag"]) > tot:
            if not onvolledig:
                raise LiveFout(f"live is voor {markt.naam} op {tot} nog niet begonnen: er valt niets te meten")
            niet_begonnen.append(markt.naam)
            continue
        eerste[markt.naam] = date.fromisoformat(begin["dag"])
        dagen = {lat.dag_van(rij.tijd) for rij in rijen}
        if markt.naam in MUNTEN and tot not in dagen:
            raise LiveFout(f"de reeks van {markt.naam} loopt niet tot en met {tot}: draai eerst de dagelijkse run")
        gemist[markt.naam] = _dagen_zonder_koers(markt.naam, eerste[markt.naam], tot, dagen)
        actief.append(live_markt(markt, rijen, vaste_koersen.get(markt.naam, {})))
    if not actief:
        raise LiveFout(f"live is op {tot} voor geen enkele markt begonnen: er valt niets te meten")
    laatste = {markt.naam: tot for markt in markten}

    loket = LiveLoket(
        NepModel(deelnemer.model, lambda vraag, nummer: None),  # wordt nooit gevraagd
        _teller(deelnemer, staat, naspelen_uit),
        naam,
        waar["boek"],
        max_uitvoer=deelnemer.max_uitvoer,
        besluiten=besluiten,
        vers={},
        mag_vragen=False,
    )

    def na_stap(markt: Markt, stap: dict) -> None:
        kern, oud = kern_van(markt.naam, stap), besluiten.stap(markt.naam, stap["nu"])
        if oud is None or any(oud.get(sleutel) != kern[sleutel] for sleutel in _KERN):
            raise LiveFout(
                f"de stap van {kern['dag']} voor {markt.naam} komt nu anders uit dan in het besluitenboek staat: de "
                "reeks, de koersen en de boeken horen niet bij elkaar"
            )

    try:
        spellen = _speel(
            actief, loket, eerste, laatste, apart_proces=apart_proces, verboden=[str(staat.resolve())], na_stap=na_stap
        )
    except Onderbroken as fout:
        raise LiveFout(f"{fout}: draai eerst de dagelijkse run") from fout
    tegen = [
        naspelen.speel_tegenstanders(
            spel, eerste[spel.markt.naam], tot, apart_proces=apart_proces, willekeurige_handelaren=willekeurige_handelaren
        )
        for spel in spellen
    ]
    potjes = tuple(
        lat.Potje(
            markt=spel.markt.naam,
            speler=spel.uitkomst,
            vasthouden=ander.vasthouden,
            spoor_b=ander.spoor_b,
            speler_dubbel=ander.speler_dubbel,
            vasthouden_dubbel=ander.vasthouden_dubbel,
            willekeurig=ander.willekeurig,
            sloten=tuple(koers.slot for koers in spel.koersen),
            eens=sum(samengevoegd(stap).positie is not None for stap in spel.uitkomst.stappen if is_gevraagd(stap)),
            gemist=gemist[spel.markt.naam],
        )
        for spel, ander in zip(spellen, tegen)
    )
    koers = Wisselkoers(eurusd)
    kosten = []
    for post in posten_van(waar["kasboek"], naam):
        tijd = tekst_naar_tijd(post["tijd"])
        if tijd.date() <= tot:
            kosten.append((tijd.date(), post["dollar"] / koers.op(tijd)))
    return Gemeten(
        deelnemer=deelnemer,
        tot=tot,
        eerste=eerste,
        spellen=spellen,
        tegen=tegen,
        stuk=lat.Stuk(ARENA, potjes, tuple(kosten)),
        gemist=gemist,
        besluiten=besluiten,
        koersen=vaste_koersen,
        staat=staat,
        naspelen_uit=None if naspelen_uit is None else Path(naspelen_uit),
        willekeurige_handelaren=willekeurige_handelaren,
        niet_begonnen=tuple(niet_begonnen),
    )


# ------------------------------------------------------------------------ narekenen


def controleer_vragen(spel: Spel) -> list[str]:
    """Bij elke koers van de markt één stap: de vaste opdracht, vijf keer, of niet gevraagd om een reden die mag."""
    stappen = spel.uitkomst.stappen
    if len(stappen) != len(spel.koersen):
        return [f"{len(stappen)} stappen op {len(spel.koersen)} dagen met een koers"]
    problemen = []
    opdracht = vingerafdruk(OPDRACHT.encode("utf-8"))
    for stap, koers in zip(stappen, spel.koersen):
        dag = dag_van(koers).isoformat()
        if stap["nu"] != tijd_naar_tekst(koers.tijd):
            problemen.append(f"{dag}: de stap valt op {stap['nu']} en niet op het slot van die dag")
        elif "model" not in stap:
            problemen.append(f"{dag}: er is geen vraag opgesteld")
        elif stap["model"]["vraag"]["opdracht"] != opdracht or stap["model"]["vraag"]["herhalingen"] != HERHALINGEN:
            problemen.append(f"{dag}: de vraag is niet de vaste opdracht met {HERHALINGEN} herhalingen")
        elif len(stap["model"]["antwoorden"]) != HERHALINGEN:
            problemen.append(f"{dag}: {len(stap['model']['antwoorden'])} antwoorden in plaats van {HERHALINGEN}")
        elif stap["model"]["melding"] and stap["model"].get("plafond") not in (MAAND, GEMIST, VERLOPEN):
            problemen.append(f"{dag}: de vraag is niet gesteld, om een onbekende reden ({stap['model']['melding']})")
        elif stap["model"]["melding"] and (stap["model"]["dollar"] or stap["besluit"]["doel"] is not None):
            problemen.append(f"{dag}: een vraag die niet meetelt, kostte in het verslag geld of gaf toch een voorstel")
    return problemen


def controleer_vastleggen(gemeten: Gemeten) -> list[str]:
    """Elk besluit is vastgelegd terwijl de dag nog liep, en elke vastgelegde koers hoort bij zo'n besluit."""
    problemen = []
    for spel in gemeten.spellen:
        naam, koersen = spel.markt.naam, gemeten.koersen.get(spel.markt.naam, {})
        begin = gemeten.besluiten.begin(naam)
        if begin is None or begin["nu"] != spel.uitkomst.stappen[0]["nu"]:
            problemen.append(f"{naam}: het stuk begint niet bij de stap waarmee live volgens het besluitenboek begon")
        tijden = [koers.tijd for koers in spel.markt.koersen]
        volgende = {tijd: later for tijd, later in zip(tijden, tijden[1:])}
        for stap in spel.uitkomst.stappen:
            regel, moment = gemeten.besluiten.stap(naam, stap["nu"]), tekst_naar_tijd(stap["nu"])
            dag, soort = lat.dag_van(moment).isoformat(), soort_van(stap)
            vastgelegd = tekst_naar_tijd(regel["vastgelegd"])
            op_tijd = soort in (GEMIST, VERLOPEN) or is_afgebroken(stap)  # daar valt geen besluit vast te leggen
            if vastgelegd < moment:
                problemen.append(f"{naam}, {dag}: vastgelegd vóór het slot van de dag")
            elif not op_tijd and moment in volgende and not vastgelegd < volgende[moment]:
                problemen.append(f"{naam}, {dag}: het besluit is pas vastgelegd toen de volgende koers er al was")
            if moment in koersen:
                koers = koersen[moment]
                if soort not in (GEVRAAGD, MAAND) or koers.opent < vastgelegd.replace(microsecond=0):
                    problemen.append(f"{naam}, {dag}: de koers van het moment is niet ná het besluit vastgelegd")
        for moment in koersen:
            if gemeten.besluiten.stap(naam, tijd_naar_tekst(moment)) is None:
                problemen.append(f"{naam}: er is een koers vastgelegd bij een stap die niet in het besluitenboek staat")
    return problemen


def controleer_getuige(gemeten: Gemeten) -> list[str]:
    """De getuige is een hele ketting, en ze kent precies de regels van het besluitenboek, elk op zijn eigen moment.

    Een regel die pas later in de getuige kwam, is een regel waarvan het tijdstip niet te
    bewijzen is. Een regel in de getuige die niet in het besluitenboek staat, is een regel
    die daar achteraf is veranderd of weggehaald.
    """
    try:
        getuige = Getuige(gemeten.staat / GETUIGE)
    except LiveFout as fout:
        return [str(fout)]
    tijden = {regel["regel"]: regel["tijd"] for regel in getuige.regels if regel.get("deelnemer") == gemeten.deelnemer.naam}
    problemen, gezien = [], set()
    for regel in gemeten.besluiten.regels:
        afdruk = vingerafdruk(vaste_json(regel))
        gezien.add(afdruk)
        if afdruk not in tijden:
            problemen.append(f"{regel['markt']}, {regel['dag']}: de regel ({regel['soort']}) staat niet in de getuige")
            continue
        verschil = tekst_naar_tijd(tijden[afdruk]) - tekst_naar_tijd(regel["vastgelegd"])
        if verschil < timedelta(0):
            problemen.append(f"{regel['markt']}, {regel['dag']}: de getuige is ouder dan de regel zelf")
        elif verschil > GETUIGE_SPELING:
            problemen.append(
                f"{regel['markt']}, {regel['dag']}: de regel ({regel['soort']}) kwam pas later in de getuige: het tijdstip "
                "is niet te bewijzen"
            )
    over = len(set(tijden) - gezien)
    if over:
        problemen.append(
            f"de getuige kent {over} regel{'s' if over > 1 else ''} die niet in het besluitenboek "
            f"{'staan' if over > 1 else 'staat'}: daar is achteraf iets veranderd of weggehaald"
        )
    return problemen


def controleer_kasboek(gemeten: Gemeten) -> tuple[list[str], dict]:
    """Het kasboek telt elke aanroep één keer, op de dag van het besluit, en blijft onder het maandplafond."""
    deelnemer, naam, tot = gemeten.deelnemer, gemeten.deelnemer.naam, gemeten.tot
    pad = paden(gemeten.staat, naam)["kasboek"]
    posten = [post for post in posten_van(pad, naam) if post["tijd"][:10] <= tot.isoformat()]
    stappen = [stap for spel in gemeten.spellen for stap in spel.uitkomst.stappen]
    gevraagd = [stap for stap in stappen if is_gevraagd(stap)]
    verlopen = [stap["model"] for stap in stappen if soort_van(stap) == VERLOPEN]
    aantal = sum(len(stap["model"]["antwoorden"]) for stap in gevraagd) + sum(v["verlopen_posten"] for v in verlopen)
    bedrag = sum(stap["model"]["dollar"] for stap in gevraagd) + sum(v["verlopen_dollar"] for v in verlopen)
    per_maand: dict[str, float] = {}
    for post in posten:
        per_maand[post["tijd"][:7]] = per_maand.get(post["tijd"][:7], 0.0) + post["dollar"]
    totaal = sum(per_maand.values())
    dagen = {dag_van(koers).isoformat() for spel in gemeten.spellen for koers in spel.koersen}

    problemen = []
    if len(posten) != aantal:
        problemen.append(f"{len(posten)} posten in het kasboek op {aantal} aanroepen")
    if abs(totaal - bedrag) > 1e-9:
        problemen.append("het kasboek telt een ander bedrag dan de verslagen van de modelkamer")
    for dag in sorted({post["tijd"][:10] for post in posten} - dagen):
        problemen.append(f"kosten geboekt op {dag}, een dag zonder stap")
    opnieuw = _teller(deelnemer, gemeten.staat, gemeten.naspelen_uit)
    samen = {}
    for maand in sorted(per_maand):
        samen[maand] = opnieuw.uitgegeven(naam, datetime.fromisoformat(f"{maand}-15T12:00:00+00:00"))
        if samen[maand] > deelnemer.maandplafond + 1e-12:
            problemen.append(
                f"{maand}: {samen[maand]:.4f} dollar, met het naspelen van die maand erbij, ligt boven het maandplafond "
                f"van {deelnemer.maandplafond:.2f}"
            )
    cijfers = {
        "posten": len(posten),
        "dollar": totaal,
        "euro": sum(euro for _, euro in gemeten.stuk.modelkosten),
        "duurste_maand_dollar": max(samen.values(), default=0.0),  # met het naspelen van die maand erbij
        "maandplafond_dollar": deelnemer.maandplafond,
    }
    return sorted(set(problemen)), cijfers


def tel(spel: Spel, gemist: int, koersen: Mapping[datetime, Uitvoerkoers]) -> dict:
    """De aantallen van één markt. Geen waarde van de rekening en geen rendement."""
    soorten = [soort_van(stap) for stap in spel.uitkomst.stappen]
    momenten = {tekst_naar_tijd(stap["nu"]) for stap in spel.uitkomst.stappen}
    return {
        **oefenen.tel(spel),
        "handelsdagen": len(spel.koersen) + gemist,
        "dagen_zonder_koers": gemist,
        "niet_gevraagd_door_het_maandplafond": soorten.count(MAAND),
        "gemist": soorten.count(GEMIST),
        "niet_op_tijd_vastgelegd": soorten.count(VERLOPEN),
        "afgebroken_tijdens_de_vraag": sum(is_afgebroken(stap) for stap in spel.uitkomst.stappen),
        "koers_van_het_moment_vastgelegd": sum(moment in momenten for moment in koersen),
    }


def afdruk(gemeten: Gemeten) -> str:
    """Eén vingerafdruk van alles wat de deelnemer in dit stuk zag en besloot."""
    return vingerafdruk(vaste_json([[spel.markt.naam, oefenen.kern(spel)] for spel in gemeten.spellen]))


def controles(gemeten: Gemeten) -> tuple[dict, dict]:
    """Reken in het hoofdproces na wat de handelaar in zijn eigen proces deed. Geeft de controles en de kosten."""
    spellen = gemeten.spellen

    def alle(controle: Callable[[Spel], list[str]]) -> dict:
        return beoordeel([f"{spel.markt.naam}, {probleem}" for spel in spellen for probleem in controle(spel)])

    kasboek, kosten = controleer_kasboek(gemeten)
    tegenstanders = [
        f"{spel.markt.naam}, {probleem}"
        for spel, ander in zip(spellen, gemeten.tegen)
        for probleem in naspelen.controleer_tegenstanders(spel, ander)
    ]
    return {
        "elke_dag_met_een_koers_een_vraag_of_een_reden_waarom_niet": alle(controleer_vragen),
        "dossier_is_wat_op_die_dag_bekend_was": alle(oefenen.controleer_dossiers),
        "besluit_volgt_uit_de_vijf_antwoorden": alle(oefenen.controleer_besluiten),
        "bewakers_en_uitvoering_tegen_de_vastgelegde_koers": alle(oefenen.controleer_uitvoering),
        "elk_besluit_vastgelegd_terwijl_de_dag_nog_liep": beoordeel(controleer_vastleggen(gemeten)),
        "de_getuige_kent_elke_regel_van_het_besluitenboek": beoordeel(controleer_getuige(gemeten)),
        "kasboek_klopt_en_blijft_onder_het_maandplafond": beoordeel(kasboek),
        "tegenstanders_op_dezelfde_dagen_en_dezelfde_voorstellen_geven_dezelfde_orders": beoordeel(tegenstanders),
    }, kosten


def verslag_van(gemeten: Gemeten, naspeel_stuk: lat.Stuk | None = None, *, met_lat: bool = True) -> dict:
    """De stand van live voor één deelnemer: aantallen, kosten en controles, en op een meetmoment de lat.

    ``naspeel_stuk`` is het stuk van zijn naspelen: de lat telt beide stukken samen. Met
    ``met_lat=False`` blijft de lat weg. Dat is voor een tussentijdse controle van de
    opstelling, die geen uitslag mag laten zien.
    """
    deelnemer = gemeten.deelnemer
    if met_lat and gemeten.niet_begonnen:
        raise LiveFout(
            f"live is op {gemeten.tot} nog niet begonnen voor {', '.join(gemeten.niet_begonnen)}: de lat rekent over "
            "alle markten"
        )
    gecontroleerd, kosten = controles(gemeten)
    verslag = {
        "arena": ARENA,
        "deelnemer": deelnemer.naam,
        "model": deelnemer.model,
        "eerste": {markt: dag.isoformat() for markt, dag in gemeten.eerste.items()},
        "niet_begonnen": list(gemeten.niet_begonnen),
        "tot": gemeten.tot.isoformat(),
        "markten": {
            spel.markt.naam: tel(spel, gemeten.gemist[spel.markt.naam], gemeten.koersen.get(spel.markt.naam, {}))
            for spel in gemeten.spellen
        },
        "kosten": kosten,
        "controles": gecontroleerd,
        "klopt": all(controle["klopt"] for controle in gecontroleerd.values()),
        "willekeurige_handelaren": gemeten.willekeurige_handelaren,
        "afdruk": afdruk(gemeten),
    }
    if met_lat:
        stukken = [gemeten.stuk] if naspeel_stuk is None else [naspeel_stuk, gemeten.stuk]
        verslag["lat"] = lat.lat(stukken)
    verslag["samenvatting"] = samenvatting(verslag)
    return verslag


def samenvatting(verslag: dict) -> str:
    eerste, kosten = min(verslag["eerste"].values()), verslag["kosten"]
    regels = [f"Live op papier van {verslag['deelnemer']} ({verslag['model']}), {eerste} tot en met {verslag['tot']}:"]
    for markt, cijfers in verslag["markten"].items():
        regel = (
            f"    {markt}: {cijfers['handelsdagen']} handelsdagen, {cijfers['vragen']} vragen, "
            f"{oefenen.duizend(cijfers['antwoorden'])} antwoorden waarvan {oefenen.duizend(cijfers['geldige_formulieren'])} een "
            f"geldig formulier; {cijfers['groep_van_drie']} keer een groep van drie, {cijfers['voorstellen']} voorstellen, "
            f"{cijfers['orders']} orders; {cijfers['koers_van_het_moment_vastgelegd']} keer de koers van het moment vastgelegd"
        )
        zonder = cijfers["gemist"] + cijfers["dagen_zonder_koers"]
        if zonder or cijfers["niet_gevraagd_door_het_maandplafond"] or cijfers["niet_op_tijd_vastgelegd"]:
            regel += (
                f"; niet gevraagd: {zonder} keer omdat de run niet op tijd draaide en "
                f"{cijfers['niet_gevraagd_door_het_maandplafond']} keer door het maandplafond; "
                f"{cijfers['niet_op_tijd_vastgelegd']} keer niet op tijd vastgelegd"
            )
        if cijfers["afgebroken_tijdens_de_vraag"]:
            regel += (
                f"; {cijfers['afgebroken_tijdens_de_vraag']} keer brak een run af terwijl de vraag bij het model lag: "
                "die telt als geen antwoord, met het hoogste bedrag geboekt"
            )
        regels.append(regel)
    for markt in verslag["niet_begonnen"]:
        regels.append(f"    {markt}: live is hier op {verslag['tot']} nog niet begonnen")
    regels.append(
        f"    modelkosten: {oefenen.in_dollar(kosten['dollar'])} dollar in {oefenen.duizend(kosten['posten'])} posten; de "
        f"duurste maand, met het naspelen van die maand erbij, {oefenen.in_dollar(kosten['duurste_maand_dollar'])} dollar "
        f"(maandplafond {oefenen.in_dollar(kosten['maandplafond_dollar'])})"
    )
    for controle, oordeel in verslag["controles"].items():
        tekst = controle.replace("_", " ")
        if oordeel["klopt"]:
            regels.append(f"    klopt: {tekst}")
        else:
            regels.append(f"    KLOPT NIET: {tekst} ({oordeel['aantal_problemen']} problemen)")
            regels += [f"      {probleem}" for probleem in oordeel["problemen"]]
    if "lat" not in verslag:
        regels.append("  Dit is een controle van de opstelling, geen meetmoment: de lat is niet uitgerekend.")
        return "\n".join(regels)
    if verslag["willekeurige_handelaren"] != lat.WILLEKEURIGE_HANDELAREN:
        regels.append(
            f"    LET OP: gespeeld met {verslag['willekeurige_handelaren']} willekeurige handelaren per markt en niet met "
            f"{lat.WILLEKEURIGE_HANDELAREN}: dit is niet de lat uit de voorregistratie"
        )
    regels += naspelen.regels_van_de_lat(verslag["lat"], verslag["deelnemer"])
    return "\n".join(regels)
