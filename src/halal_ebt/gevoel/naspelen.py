"""Arena 4: naspelen na de kennisgrens.

De handelaar speelt de maanden na zijn kennisgrens na, dag voor dag, op zijn vier markten
tegelijk. Elke markt is een eigen wereld met een eigen potje. De vier lopen door elkaar
in de volgorde van de klok, omdat ze één ding delen: het geld voor het model. Het
maandplafond geldt per nagespeelde maand over de vier markten samen, en raakt het
eenmalige plafond van de arena op, dan komt er vanaf die dag op geen enkele markt nog
een besluit.

Op dezelfde dagen, met dezelfde potjes en kosten, spelen de tegenstanders: vasthouden, de
regel van spoor B op die markt en de willekeurige instapper. Daarna volgt de lat van het
duel (``lat``).

Elke vraag wordt één keer gesteld. Een run die afbreekt of netjes stopt, begint opnieuw
bij de eerste dag en haalt alles wat al gevraagd is uit het antwoordenboek. Hij komt dan
op precies hetzelfde punt uit en vraagt daar verder. Dat klopt alleen omdat de plafonds
zo werken:

* Een vraag die het maandplafond tegenhield, houdt het bij een volgende run weer tegen:
  wat in die maand geboekt is, wordt alleen maar meer.
* Houden het maandplafond en het eenmalige plafond een vraag allebei tegen, dan geldt
  het maandplafond. Anders zou een latere run, die het hele kasboek al kent, het
  naspelen op een eerdere dag stilzetten dan de eerste run deed.

Een run kan ook hard afbreken terwijl een vraag bij het model ligt: de stroom valt uit,
de machine wordt weggehaald. Dan is onbekend wat het model antwoordde en wat het kostte.
Vóór elke vraag legt het loket daarom een merkteken op schijf, en het haalt dat weg als
het antwoord in het boek staat. Vindt een volgende run het merkteken terug, dan is die
vraag gesteld: ze wordt niet opnieuw gesteld, telt als vijf keer geen antwoord, en het
hoogste bedrag dat ze kan hebben gekost gaat het kasboek in.

De koersen van het naspelen vallen in de kluisperiode van de vaste regels. In het
verslag staan daarom alleen aantallen, kosten, controles en verschillen. De dossiers en
de antwoorden van het model staan in het antwoordenboek en in de logbestanden van de
run; die zijn er om verder te kunnen en om na te rekenen, niet om te lezen.
"""

from __future__ import annotations

import json
import os
import time
from bisect import bisect_right
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Callable, Mapping, Sequence

from ..eisen import VASTHOUDEN
from ..kern import Besluit, Vraag, Waarneming, tekst_naar_tijd, tijd_naar_tekst, vaste_json, vingerafdruk
from ..maatstaven import willekeurtoets
from ..tijdmachine import Partij, Uitkomst, speel
from ..wereld import Wereld
from . import lat, oefenen
from .deelnemers import NASPELEN, Deelnemer
from .dossier import OPDRACHT
from .kostenteller import TARIEVEN, Kostenteller, Verbruik
from .markten import HANDELAAR, POT, Markt, dag_van
from .model import Antwoord, Antwoordenboek, Modelkamer
from .oefenen import Spel, beoordeel, is_gevraagd, kern, posten_van, samengevoegd
from .samenvoegen import HERHALINGEN, MIN_EENS

ARENA = "naspelen"
STORING_OP_RIJ = 3  # zoveel vragen achter elkaar waarop de API geen besluit mogelijk maakte, en de run stopt
OUDSTE_ECB_KOERS = timedelta(days=7)  # ouder mag de laatste referentiekoers niet zijn: dan is de data niet bij
TIJD_OM = "de tijd voor deze run is om"  # zo begint de reden als een run op zijn tijdslimiet stopt
VOORTGANG = 100  # na zoveel nieuwe vragen komt er een regel over de voortgang
AFGEBROKEN = "geen antwoord: de run brak af tijdens deze vraag; verbruik onbekend, bovengrens geboekt"

_SECONDE = timedelta(seconds=1)


def vast() -> dict:
    """De keuzes die de voorregistratie openlaat en die vóór het naspelen in het logboek staan."""
    return {
        "volgorde": "de vier markten door elkaar in klokvolgorde; bij gelijke stand goud, zilver, bitcoin, ether",
        "uitvoering": (
            "per markt de wereld van de toets van spoor B: goud en zilver tegen het eerstvolgende slot, "
            "bitcoin en ether tegen de opening van de dagkaars die na het besluit begint"
        ),
        "beide_plafonds": (
            "houden het maandplafond en het eenmalige plafond een vraag allebei tegen, dan geldt het maandplafond"
        ),
        "storing_op_rij": STORING_OP_RIJ,
        "storing": (
            f"een vraag telt als storing als minder dan {MIN_EENS} van de {HERHALINGEN} herhalingen een antwoord van "
            "de API kregen; na zoveel van zulke vragen op rij stopt de run vóór de volgende vraag"
        ),
        "afgebroken_tijdens_een_vraag": (
            "breekt een run hard af terwijl een vraag bij het model ligt, dan is die vraag gesteld: ze wordt niet "
            "opnieuw gesteld, telt als vijf keer geen antwoord, en het hoogste bedrag dat ze kan hebben gekost wordt "
            "geboekt"
        ),
        "fout_in_de_opzet": (
            "stopt de API een vraag met een fout in de opzet (een verkeerde sleutel, een onbekend model, een "
            "afgekeurde aanvraag), dan is die vraag niet gesteld en wordt ze na het herstel alsnog gesteld"
        ),
        "modelkosten_in_euro": (
            "per aanroep, tegen de laatste referentiekoers van de ECB die op het moment van het besluit bekend was"
        ),
        "dag": (
            "een koers hoort bij de kalenderdag (UTC) waarop hij loopt; een dagkaars die om middernacht sluit, "
            "is van de dag ervoor"
        ),
        "dubbele_kosten": "dezelfde voorstellen als in de run, opnieuw uitgevoerd bij dubbele handelskosten",
        "willekeurige_handelaren": lat.WILLEKEURIGE_HANDELAREN,
        "willekeur_zaad": lat.WILLEKEUR_ZAAD,
        "zekerheid": lat.ZEKERHEID,
        "terugval": "de grootste terugval van de speler min die van vasthouden, over de vier potjes samen",
    }


class DataNietBij(ValueError):
    """De koersreeks van de ECB loopt niet tot elke dag van het naspelen. Er is dan nog niets gevraagd."""


class Onderbroken(RuntimeError):
    """De run stopt netjes vóór een nieuwe vraag. Opnieuw draaien gaat verder met de antwoorden die er al liggen."""

    def __init__(self, reden: str, *, tijd_om: bool = False):
        super().__init__(reden)
        self.tijd_om = tijd_om  # gestopt op de tijdslimiet: meteen opnieuw draaien kan


def haperde(verslag: dict) -> bool:
    """Maakte de API bij deze vraag een besluit onmogelijk?

    Dat is zo als te weinig herhalingen een antwoord van de API kregen om nog een groep
    van drie te kunnen vormen. Een model dat antwoordt maar het formulier niet invult,
    is geen storing.
    """
    zonder = sum(
        antwoord["tekst"] is None and str(antwoord["opmerking"]).startswith("geen antwoord")
        for antwoord in verslag["antwoorden"]
    )
    return len(verslag["antwoorden"]) - zonder < MIN_EENS


class _Afgebroken:
    """Staat in voor het model bij de vraag waarin een eerdere run hard afbrak.

    Vraagt niets. Elke herhaling telt als geen antwoord en kost het hoogste bedrag dat ze
    kan hebben gekost: dezelfde bovengrens waarmee het plafond vooraf rekende.
    """

    def __init__(self, model):
        self.naam = model.naam
        self._model = model

    def prompt_tokens(self, vraag: Vraag) -> int:
        return self._model.prompt_tokens(vraag)

    def stel(self, vraag: Vraag, max_uitvoer: int) -> list[Antwoord]:
        tokens, tarief = self._model.prompt_tokens(vraag), TARIEVEN[self.naam]
        duurst = (
            Verbruik(cache_geschreven=tokens, uitvoer=max_uitvoer)
            if tarief.cache_schrijven >= tarief.invoer
            else Verbruik(invoer=tokens, uitvoer=max_uitvoer)
        )
        return [Antwoord(None, duurst, AFGEBROKEN) for _ in range(vraag.herhalingen)]


class Loket:
    """De modelkamer van één deelnemer voor zijn vier markten samen.

    Eén post in het kasboek en één antwoordenboek voor alle markten. De klok van de
    modelkamer loopt mee met de wereld die aan de beurt is: de kosten van een besluit
    vallen in de kalendermaand van de handelsdag waar het besluit bij hoort.

    Het loket bewaakt wat de modelkamer zelf niet weet:

    * Raakt het eenmalige plafond van de arena op, dan komt er vanaf die dag geen besluit
      meer, ook niet op een markt waar een vraag nog net zou passen.
    * Een run stopt netjes vóór een nieuwe vraag als zijn tijd om is, of als de API een
      paar vragen achter elkaar geen besluit mogelijk maakte. Een vraag die dan nog
      gesteld wordt, is een vraag kwijt: ze wordt maar één keer gesteld.
    * Met ``mag_vragen=False`` rekent een run alleen na wat er al ligt. Hij stelt geen
      enkele vraag, en stopt als het antwoordenboek niet af blijkt te zijn.
    * Vóór elke vraag ligt er een merkteken op schijf, naast het antwoordenboek. Breekt
      de run hard af terwijl de vraag bij het model ligt, dan vindt de volgende run het
      terug: de vraag is gesteld, krijgt geen antwoord en kost het hoogste bedrag. Stopt
      de vraag met een gewone fout, zoals een verkeerde sleutel, dan gaat het merkteken
      weg: de API nam de vraag niet aan en ze wordt na het herstel alsnog gesteld.
    """

    def __init__(
        self,
        model,
        teller: Kostenteller,
        post: str,
        boekpad: str | Path,
        *,
        max_uitvoer: int,
        mag_vragen: bool = True,
        minuten: float | None = None,
        max_vragen: int | None = None,
        klok: Callable[[], float] = time.monotonic,
        meld: Callable[[str], None] | None = None,
    ):
        if minuten is not None and not minuten > 0:
            raise ValueError("minuten is meer dan nul")
        if max_vragen is not None and max_vragen < 0:
            raise ValueError("max_vragen kan niet negatief zijn")
        self.post = post
        self.kamer = Modelkamer(model, teller, post, max_uitvoer=max_uitvoer, klok=self._nu)
        self.boek = Antwoordenboek(boekpad, self.kamer)
        self.mag_vragen = mag_vragen
        self.max_vragen = max_vragen
        self.gestopt: dict | None = None  # de dag en de markt waarop het eenmalige plafond op raakte
        self.gesteld: dict[str, int] = {}  # per markt: zoveel vragen gingen in deze run echt naar het model
        self.uit_het_boek: dict[str, int] = {}  # en zoveel kwamen uit het antwoordenboek
        self.afgehandeld: dict | None = None  # de vraag waarin een eerdere run afbrak, als deze run die afhandelde
        self._merkteken = Path(boekpad).with_name(Path(boekpad).name + ".onderweg")
        self._afgebroken: dict | None = None  # wat het merkteken van een eerdere run zegt
        if self._merkteken.exists():
            try:
                self._afgebroken = json.loads(self._merkteken.read_text(encoding="utf-8"))
                self._afgebroken["afdruk"], self._afgebroken["dag"], self._afgebroken["markt"]
            except (ValueError, KeyError, TypeError) as fout:
                raise ValueError(f"{self._merkteken}: onleesbaar merkteken van een afgebroken vraag") from fout
        self._markt = ""
        self._wereld: Wereld | None = None
        self._klok = klok
        self._minuten = minuten
        self._eind = None if minuten is None else klok() + 60.0 * minuten
        self._op_rij = 0
        self._laatste_storing = ""
        self._meld = meld

    def aan_de_beurt(self, markt: str, wereld: Wereld) -> None:
        """Zeg welke markt de volgende stap zet. Haar klok is vanaf nu de klok van het kasboek."""
        self._markt, self._wereld = markt, wereld

    def _nu(self) -> datetime:
        if self._wereld is None or self._wereld.nu is None:
            raise RuntimeError("het loket weet niet welke markt aan de beurt is")
        return self._wereld.nu - _SECONDE

    def _leg_merkteken(self, vraag: Vraag, markt: str, dag: str) -> None:
        """Zet op schijf dat deze vraag naar het model gaat, vóór ze gaat."""
        inhoud = {"afdruk": vraag.afdruk(), "markt": markt, "dag": dag, "hoogstens_dollar": self.kamer.hoogstens(vraag)}
        self._merkteken.parent.mkdir(parents=True, exist_ok=True)
        nieuw = self._merkteken.with_name(self._merkteken.name + ".nieuw")
        with open(nieuw, "wb") as bestand:
            bestand.write(vaste_json(inhoud) + b"\n")
            bestand.flush()
            os.fsync(bestand.fileno())
        os.replace(nieuw, self._merkteken)

    def _afgebroken_is(self, vraag: Vraag) -> bool:
        return self._afgebroken is not None and self._afgebroken["afdruk"] == vraag.afdruk()

    def _vergeet_merkteken(self) -> None:
        """Het merkteken van een eerdere run doet er niet meer toe. Wie alleen narekent, laat het bestand liggen."""
        self._afgebroken = None
        if self.mag_vragen:
            self._merkteken.unlink(missing_ok=True)

    def _handel_af(self, vraag: Vraag, markt: str, dag: str) -> dict:
        """Een eerdere run brak af terwijl deze vraag bij het model lag: geen antwoord, het hoogste bedrag."""
        echt = self.kamer.model
        self.kamer.model = _Afgebroken(echt)
        try:
            verslag = self.boek.beantwoord(vraag)
        finally:
            self.kamer.model = echt
        if verslag["melding"]:
            raise RuntimeError(f"de afgebroken vraag van {dag} ({markt}) kon niet worden geboekt: {verslag['melding']}")
        self.afgehandeld = {"dag": dag, "markt": markt, "dollar": verslag["dollar"]}
        self._vergeet_merkteken()
        if self._meld is not None:
            self._meld(
                f"een eerdere run brak af tijdens de vraag van {dag} voor {markt}: ze telt als geen antwoord en het "
                "hoogste bedrag is geboekt"
            )
        return verslag

    def beantwoord(self, vraag: Vraag) -> dict:
        markt, dag = self._markt, self._nu().date().isoformat()
        if self.boek.kent(vraag):
            if self.gestopt is not None:
                raise RuntimeError(
                    f"in het antwoordenboek staat een vraag van {dag} ({markt}), na de dag waarop het eenmalige "
                    f"plafond op raakte ({self.gestopt['dag']}): het kasboek en het antwoordenboek horen niet bij elkaar"
                )
            if self._afgebroken_is(vraag):
                self._vergeet_merkteken()  # het antwoord haalde het boek nog: er is niets afgebroken
            self.uit_het_boek[markt] = self.uit_het_boek.get(markt, 0) + 1
            return self.boek.beantwoord(vraag)

        knel = self.kamer.knelpunt(vraag)
        if self.gestopt is None and knel == "eenmalig":
            self.gestopt = {"dag": dag, "markt": markt}
        if self.gestopt is not None or knel == "maand":
            if self._afgebroken_is(vraag):
                # De kosten van deze vraag stonden al in het kasboek toen de run afbrak, en
                # daardoor houdt een plafond haar nu tegen. De controle van het kasboek meldt dat.
                self._vergeet_merkteken()
        if self.gestopt is not None:
            return self.kamer.niet_gevraagd(
                vraag,
                f"het eenmalige plafond van deze arena raakte op {self.gestopt['dag']} op (bij {self.gestopt['markt']}): "
                "er komt geen besluit meer en de positie blijft staan",
                "eenmalig",
            )
        if knel == "maand":
            return self.boek.beantwoord(vraag)  # de modelkamer weigert zelf en zegt waarom

        gesteld = sum(self.gesteld.values())
        if not self.mag_vragen:
            raise Onderbroken(f"het antwoordenboek is niet af: de vraag van {dag} voor {markt} staat er niet in")
        if self._afgebroken is not None:
            if not self._afgebroken_is(vraag):
                raise RuntimeError(
                    f"een eerdere run brak af tijdens de vraag van {self._afgebroken['dag']} voor "
                    f"{self._afgebroken['markt']}, maar deze run komt eerst bij een andere nieuwe vraag ({dag}, {markt}): "
                    "het antwoordenboek, het kasboek en de data horen niet bij elkaar"
                )
            return self._handel_af(vraag, markt, dag)
        if self._op_rij >= STORING_OP_RIJ:
            raise Onderbroken(
                f"{self._op_rij} vragen achter elkaar kregen te weinig antwoorden van de API ({self._laatste_storing}); "
                "draai later opnieuw, dan gaat het naspelen verder waar het was"
            )
        if self.max_vragen is not None and gesteld >= self.max_vragen:
            raise Onderbroken(f"gestopt na {gesteld} nieuwe vragen, zoals gevraagd; draai opnieuw om verder te gaan")
        if self._eind is not None and self._klok() >= self._eind:
            raise Onderbroken(
                f"{TIJD_OM} ({self._minuten:g} minuten); draai opnieuw, dan gaat het naspelen verder waar het was",
                tijd_om=True,
            )

        self._leg_merkteken(vraag, markt, dag)
        try:
            verslag = self.boek.beantwoord(vraag)
        except Exception:
            # Een gewone fout, zoals een verkeerde sleutel: de API nam de vraag niet aan. De
            # run stopt en dat valt op; na het herstel wordt de vraag alsnog gesteld. Bij
            # alles wat harder is (de stroom, een signaal) blijft het merkteken liggen.
            self._merkteken.unlink(missing_ok=True)
            raise
        self._merkteken.unlink(missing_ok=True)
        self.gesteld[markt] = self.gesteld.get(markt, 0) + 1
        if haperde(verslag):
            self._op_rij += 1
            self._laatste_storing = next(
                (str(a["opmerking"]) for a in verslag["antwoorden"] if str(a["opmerking"]).startswith("geen antwoord")), ""
            )
        else:
            self._op_rij = 0
        if self._meld is not None and (gesteld + 1) % VOORTGANG == 0:
            self._meld(f"{gesteld + 1} nieuwe vragen gesteld; het naspelen is bij {dag}")
        return verslag


# ------------------------------------------------------------------------- spelen


def speel_deelnemer(
    markten: Sequence[Markt],
    loket: Loket,
    eerste: date,
    laatste: Mapping[str, date],
    *,
    apart_proces: bool = True,
    logpaden: Mapping[str, str | Path] | None = None,
) -> list[Spel]:
    """Laat de handelaar zijn markten naspelen, door elkaar in de volgorde van de klok.

    Aan de beurt is steeds de markt met het vroegste volgende moment. Bij gelijke stand
    geldt de volgorde van ``markten``. ``laatste`` geeft per markt de laatste dag.
    """
    partijen: list[tuple[Markt, Partij]] = []
    try:
        for markt in markten:
            partij = Partij(
                markt.wereld(eerste, laatste[markt.naam]),
                HANDELAAR,
                markt.instellingen(),
                apart_proces=apart_proces,
                logpad=None if logpaden is None else logpaden[markt.naam],
                verboden_paden=markt.veld.verboden_paden,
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
            partij.stap()
    finally:
        for _, partij in partijen:
            partij.sluit()
    return [
        Spel(
            markt,
            partij.uitkomst(),
            markt.dagen(eerste, laatste[markt.naam]),
            loket.gesteld.get(markt.naam, 0),
            loket.uit_het_boek.get(markt.naam, 0),
        )
        for markt, partij in partijen
    ]


class Draaiboek:
    """Speelt besluiten na die al genomen zijn: op elk moment het voorstel van toen. Vraagt geen model."""

    def __init__(self, stappen: Sequence[dict]):
        self._doelen = {stap["nu"]: stap["besluit"]["doel"] for stap in stappen}

    def beslis(self, zicht: dict) -> Besluit:
        return Besluit(doel=self._doelen.get(zicht["nu"]))


@dataclass
class Tegenspel:
    """Wat er op één markt naast de speler is gespeeld, op dezelfde dagen en met hetzelfde potje."""

    vasthouden: Uitkomst
    spoor_b: Uitkomst
    vasthouden_dubbel: Uitkomst  # bij dubbele handelskosten
    speler_dubbel: Uitkomst  # dezelfde voorstellen als de speler, bij dubbele handelskosten
    speler_opnieuw: Uitkomst  # dezelfde voorstellen bij dezelfde kosten: dat moet de speler zelf opleveren
    willekeurig: float | None  # het middelste resultaat in euro van de willekeurige handelaren; None: niets te timen


def speel_tegenstanders(
    spel: Spel,
    eerste: date,
    laatste: date,
    *,
    apart_proces: bool = True,
    willekeurige_handelaren: int = lat.WILLEKEURIGE_HANDELAREN,
) -> Tegenspel:
    """Speel op de dagen van ``spel`` de tegenstanders, en de speler zelf nog eens uit zijn eigen voorstellen."""
    markt = spel.markt

    def wereld(kosten=None) -> Wereld:
        return markt.wereld(eerste, laatste, kosten=kosten)

    dubbel = markt.veld.kosten.handel_maal(2)
    houdt_vast = {"instrument": markt.naam}
    regel = {**markt.veld.instellingen, "instrument": markt.naam, markt.plan.knop: markt.plan.hoofdvariant}
    toets = willekeurtoets(wereld, spel.uitkomst, markt.naam, aantal=willekeurige_handelaren, zaad=lat.WILLEKEUR_ZAAD)
    return Tegenspel(
        vasthouden=speel(wereld(), VASTHOUDEN, houdt_vast, apart_proces=False),
        spoor_b=speel(
            wereld(), markt.plan.regel, regel, apart_proces=apart_proces, verboden_paden=markt.veld.verboden_paden
        ),
        vasthouden_dubbel=speel(wereld(dubbel), VASTHOUDEN, houdt_vast, apart_proces=False),
        speler_dubbel=speel(wereld(dubbel), Draaiboek(spel.uitkomst.stappen), apart_proces=False),
        speler_opnieuw=speel(wereld(), Draaiboek(spel.uitkomst.stappen), apart_proces=False),
        willekeurig=None if toets is None else toets.mediaan * spel.uitkomst.startkapitaal,
    )


class Wisselkoers:
    """De laatste referentiekoers van de ECB (dollar per euro) die op een moment bekend was."""

    def __init__(self, eurusd: Sequence[Waarneming]):
        self._koersen = sorted(eurusd, key=lambda waarneming: waarneming.bekend_op)
        self._bekend = [waarneming.bekend_op for waarneming in self._koersen]

    def op(self, tijd: datetime) -> float:
        """De koers die op ``tijd`` gold. Is de laatste te oud, dan loopt de reeks niet tot die dag."""
        plek = bisect_right(self._bekend, tijd) - 1
        if plek < 0 or tijd - self._bekend[plek] > OUDSTE_ECB_KOERS:
            raise DataNietBij(
                f"op {tijd_naar_tekst(tijd)} is geen recente referentiekoers van de ECB bekend: ververs de data"
            )
        return self._koersen[plek].waarde


def controleer_ecb(
    markten: Sequence[Markt], eerste: date, laatste: Mapping[str, date], eurusd: Sequence[Waarneming]
) -> None:
    """Ga na dat op elke handelsdag van het naspelen een recente referentiekoers bekend is.

    Dat gebeurt vóór de eerste vraag. Een reeks die te vroeg ophoudt zou anders pas
    opvallen als alle vragen gesteld en betaald zijn.
    """
    koers = Wisselkoers(eurusd)
    for markt in markten:
        for dag in markt.dagen(eerste, laatste[markt.naam]):
            koers.op(dag.tijd - _SECONDE)


def modelkosten_in_euro(pad: str | Path, post: str, eurusd: Sequence[Waarneming]) -> list[tuple[date, float]]:
    """Per aanroep op deze post: de dag van het besluit en het bedrag in euro.

    Omgerekend met de laatste referentiekoers van de ECB die op het moment van het
    besluit bekend was.
    """
    koers = Wisselkoers(eurusd)
    kosten = []
    for regel in posten_van(Path(pad), post):
        tijd = tekst_naar_tijd(regel["tijd"])
        kosten.append((tijd.date(), regel["dollar"] / koers.op(tijd)))
    return kosten


@dataclass
class Nagespeeld:
    """Eén deelnemer die zijn markten heeft nagespeeld, met zijn tegenstanders."""

    deelnemer: Deelnemer
    arena: str
    post: str
    eerste: date
    laatste: dict[str, date]
    spellen: list[Spel]
    tegen: list[Tegenspel]
    stuk: lat.Stuk
    gestopt: dict | None
    kasboek: Path
    boek: Path
    willekeurige_handelaren: int = lat.WILLEKEURIGE_HANDELAREN
    afgehandeld: dict | None = None  # de vraag waarin een eerdere run hard afbrak, als deze run die afhandelde


def paden(uit: str | Path, arena: str, naam: str) -> dict[str, Path]:
    """Waar de bestanden van één deelnemer in één arena staan."""
    uit = Path(uit)
    return {
        "kasboek": uit / f"kasboek-{arena}-{naam}.jsonl",
        "boek": uit / f"boek-{arena}-{naam}.jsonl",
        "verslag": uit / f"{arena}-{naam}.json",
    }


def naspeel(
    markten: Sequence[Markt],
    deelnemer: Deelnemer,
    uit: str | Path,
    *,
    eerste: date,
    laatste: Mapping[str, date],
    maak_model: Callable[[Deelnemer], object],
    eurusd: Sequence[Waarneming],
    arena: str = ARENA,
    mag_vragen: bool = True,
    minuten: float | None = None,
    max_vragen: int | None = None,
    apart_proces: bool = True,
    willekeurige_handelaren: int = lat.WILLEKEURIGE_HANDELAREN,
    klok: Callable[[], float] = time.monotonic,
    meld: Callable[[str], None] | None = None,
) -> Nagespeeld:
    """Laat één deelnemer naspelen van ``eerste`` tot en met de laatste dag van elke markt.

    In ``uit`` komen zijn kasboek, zijn antwoordenboek en per markt het logbestand van de
    run. Stopt de run vóór het eind, dan komt er een ``Onderbroken`` en blijft alles
    liggen voor de volgende run. De kosten vallen onder twee plafonds: het maandplafond
    van de deelnemer, per nagespeelde maand, en het eenmalige plafond van het naspelen.

    ``willekeurige_handelaren`` is er voor tests, die met minder handelaren sneller klaar
    zijn. Het echte naspelen gebruikt het aantal uit de voorregistratie.
    """
    controleer_ecb(markten, eerste, laatste, eurusd)  # vóór de eerste vraag: daarna is het te laat
    uit = Path(uit)
    uit.mkdir(parents=True, exist_ok=True)
    naam, waar = deelnemer.naam, paden(uit, arena, deelnemer.naam)
    post = f"{naam}-{arena}"
    teller = Kostenteller(
        waar["kasboek"],
        {naam: deelnemer.maandplafond, post: deelnemer.eenmalig[NASPELEN]},
        eenmalig=[post],
        telt_mee={post: naam},
    )
    loket = Loket(
        maak_model(deelnemer),
        teller,
        post,
        waar["boek"],
        max_uitvoer=deelnemer.max_uitvoer,
        mag_vragen=mag_vragen,
        minuten=minuten,
        max_vragen=max_vragen,
        klok=klok,
        meld=meld,
    )
    logpaden = None
    if mag_vragen:
        # Een run begint altijd bij de eerste dag. Zijn logbestanden schrijft hij daarom opnieuw.
        logpaden = {markt.naam: uit / f"run-{arena}-{naam}-{markt.naam}.jsonl" for markt in markten}
        for pad in logpaden.values():
            pad.unlink(missing_ok=True)
    spellen = speel_deelnemer(markten, loket, eerste, laatste, apart_proces=apart_proces, logpaden=logpaden)
    tegen = [
        speel_tegenstanders(
            spel,
            eerste,
            laatste[spel.markt.naam],
            apart_proces=apart_proces,
            willekeurige_handelaren=willekeurige_handelaren,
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
        )
        for spel, ander in zip(spellen, tegen)
    )
    stuk = lat.Stuk(arena, potjes, tuple(modelkosten_in_euro(waar["kasboek"], post, eurusd)))
    return Nagespeeld(
        deelnemer=deelnemer,
        arena=arena,
        post=post,
        eerste=eerste,
        laatste={markt.naam: laatste[markt.naam] for markt in markten},
        spellen=spellen,
        tegen=tegen,
        stuk=stuk,
        gestopt=loket.gestopt,
        kasboek=waar["kasboek"],
        boek=waar["boek"],
        willekeurige_handelaren=willekeurige_handelaren,
        afgehandeld=loket.afgehandeld,
    )


# ------------------------------------------------------------------------ narekenen


def controleer_vragen(spel: Spel) -> list[str]:
    """Op elke handelsdag van de markt één vraag: de vaste opdracht, vijf keer, of tegengehouden door een plafond."""
    stappen = spel.uitkomst.stappen
    if len(stappen) != len(spel.koersen):
        return [f"{len(stappen)} stappen op {len(spel.koersen)} handelsdagen"]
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
        elif stap["model"]["melding"] and stap["model"].get("plafond") not in ("maand", "eenmalig"):
            problemen.append(f"{dag}: de vraag is niet gesteld, en niet door een plafond ({stap['model']['melding']})")
        elif stap["model"]["melding"] and (stap["model"]["dollar"] or stap["besluit"]["doel"] is not None):
            problemen.append(f"{dag}: een vraag die niet gesteld is, kostte geld of gaf toch een voorstel")
    return problemen


def controleer_plafonds(spellen: Sequence[Spel], gestopt: dict | None) -> list[str]:
    """Na de dag waarop het eenmalige plafond op raakte komt er geen vraag meer; daarvoor weigert alleen het maandplafond."""
    stappen = sorted(
        (
            (stap["nu"], nummer, spel.markt.naam, stap["model"])
            for nummer, spel in enumerate(spellen)
            for stap in spel.uitkomst.stappen
            if "model" in stap
        ),
        key=lambda rij: rij[:2],  # de volgorde waarin het loket ze langs zag komen
    )
    problemen, eerste_stop = [], None
    for nu, _, markt, verslag in stappen:
        plafond = verslag.get("plafond") if verslag["melding"] else None
        if eerste_stop is None and plafond == "eenmalig":
            eerste_stop = {"dag": (tekst_naar_tijd(nu) - _SECONDE).date().isoformat(), "markt": markt}
        elif eerste_stop is not None and plafond != "eenmalig":
            problemen.append(f"{nu}, {markt}: een vraag of een maandplafond na de dag waarop het eenmalige plafond op raakte")
    if eerste_stop != gestopt:
        problemen.append(f"het loket meldt {gestopt} als einde door het eenmalige plafond, de stappen zeggen {eerste_stop}")
    return problemen


def controleer_kasboek(nagespeeld: Nagespeeld) -> tuple[list[str], dict]:
    """Het kasboek telt elke aanroep één keer, in klokvolgorde en in de nagespeelde maand, en blijft onder beide plafonds."""
    deelnemer, post, pad = nagespeeld.deelnemer, nagespeeld.post, nagespeeld.kasboek
    maandplafond, eenmalig = deelnemer.maandplafond, deelnemer.eenmalig[NASPELEN]
    posten = posten_van(pad, post)
    gevraagd = [stap for spel in nagespeeld.spellen for stap in spel.uitkomst.stappen if is_gevraagd(stap)]
    aantal = sum(len(stap["model"]["antwoorden"]) for stap in gevraagd)
    bedrag = sum(stap["model"]["dollar"] for stap in gevraagd)
    per_maand: dict[str, float] = {}
    for regel in posten:
        per_maand[regel["tijd"][:7]] = per_maand.get(regel["tijd"][:7], 0.0) + regel["dollar"]
    totaal = sum(per_maand.values())
    gespeeld = {dag_van(koers).isoformat()[:7] for spel in nagespeeld.spellen for koers in spel.koersen}

    problemen = []
    if len(posten) != aantal:
        problemen.append(f"{len(posten)} posten in het kasboek op {aantal} aanroepen")
    if abs(totaal - bedrag) > 1e-9:
        problemen.append("het kasboek telt een ander bedrag dan de verslagen van de modelkamer")
    if any(eerder["tijd"] > later["tijd"] for eerder, later in zip(posten, posten[1:])):
        problemen.append("de posten staan niet in de volgorde van de nagespeelde klok")
    for maand in sorted(set(per_maand) - gespeeld):
        problemen.append(f"kosten geboekt in {maand}, een maand die niet is nagespeeld")
    for maand, som in sorted(per_maand.items()):
        if som > maandplafond + 1e-12:
            problemen.append(f"{maand}: {som:.4f} dollar ligt boven het maandplafond van {maandplafond:.2f}")
    if totaal > eenmalig + 1e-12:
        problemen.append(f"samen {totaal:.4f} dollar ligt boven het eenmalige plafond van {eenmalig:.2f}")
    if nagespeeld.gestopt is not None and any(regel["tijd"][:10] > nagespeeld.gestopt["dag"] for regel in posten):
        problemen.append("er is geboekt na de dag waarop het eenmalige plafond op raakte")
    opnieuw = Kostenteller(
        pad, {deelnemer.naam: maandplafond, post: eenmalig}, eenmalig=[post], telt_mee={post: deelnemer.naam}
    )
    for maand, som in sorted(per_maand.items()):
        moment = datetime.fromisoformat(f"{maand}-15T12:00:00+00:00")
        if abs(opnieuw.uitgegeven(deelnemer.naam, moment) - som) > 1e-9 or abs(opnieuw.uitgegeven(post, moment) - totaal) > 1e-9:
            problemen.append(f"{maand}: het kasboek telt na opnieuw laden een ander bedrag")
    cijfers = {
        "posten": len(posten),
        "dollar": totaal,
        "euro": sum(euro for _, euro in nagespeeld.stuk.modelkosten),
        "duurste_maand_dollar": max(per_maand.values(), default=0.0),
        "maandplafond_dollar": maandplafond,
        "eenmalig_plafond_dollar": eenmalig,
        "eenmalig_plafond_op": nagespeeld.gestopt,
    }
    return sorted(set(problemen)), cijfers


def controleer_tegenstanders(spel: Spel, tegen: Tegenspel) -> list[str]:
    """De tegenstanders speelden op dezelfde dagen, en de voorstellen van de speler geven opnieuw dezelfde orders."""
    problemen = []
    tijden = [stand.tijd for stand in spel.uitkomst.verloop]
    for naam in ("vasthouden", "spoor_b", "vasthouden_dubbel", "speler_dubbel", "speler_opnieuw"):
        ander: Uitkomst = getattr(tegen, naam)
        if [stand.tijd for stand in ander.verloop] != tijden:
            problemen.append(f"{naam} speelde niet op dezelfde dagen")
        if any(not stap["oordeel"]["akkoord"] for stap in ander.stappen):
            problemen.append(f"de bewakers weigerden een voorstel van {naam}")
    if tegen.speler_opnieuw.uitvoeringen != spel.uitkomst.uitvoeringen or tegen.speler_opnieuw.verloop != spel.uitkomst.verloop:
        problemen.append("dezelfde voorstellen gaven bij dezelfde kosten andere orders of een andere waarde")
    if len(tegen.vasthouden.uitvoeringen) > 1 or any(order.stuks < 0 for order in tegen.vasthouden.uitvoeringen):
        problemen.append("vasthouden deed meer dan één keer kopen")
    return problemen


def is_afgebroken(stap: dict) -> bool:
    """Is dit de vraag waarin een run hard afbrak? Ze is gesteld, kreeg geen antwoord en kostte het hoogste bedrag."""
    return is_gevraagd(stap) and all(antwoord["opmerking"] == AFGEBROKEN for antwoord in stap["model"]["antwoorden"])


def tel(spel: Spel) -> dict:
    """De aantallen van één markt. Geen waarde van de rekening en geen rendement."""
    tegengehouden = [
        stap["model"].get("plafond") for stap in spel.uitkomst.stappen if "model" in stap and stap["model"]["melding"]
    ]
    return {
        **oefenen.tel(spel),
        "niet_gevraagd_door_het_maandplafond": tegengehouden.count("maand"),
        "niet_gevraagd_na_het_eenmalige_plafond": tegengehouden.count("eenmalig"),
        "afgebroken_tijdens_de_vraag": sum(is_afgebroken(stap) for stap in spel.uitkomst.stappen),
    }


def afdruk(spellen: Sequence[Spel]) -> str:
    """Eén vingerafdruk van alles wat de deelnemer zag en besloot. Twee runs met dezelfde afdruk zijn dezelfde run."""
    return vingerafdruk(vaste_json([[spel.markt.naam, kern(spel)] for spel in spellen]))


def controles(nagespeeld: Nagespeeld) -> tuple[dict, dict]:
    """Reken in het hoofdproces na wat de handelaar in zijn eigen proces deed. Geeft de controles en de kosten."""
    spellen = nagespeeld.spellen

    def alle(controle: Callable[[Spel], list[str]]) -> dict:
        return beoordeel([f"{spel.markt.naam}, {probleem}" for spel in spellen for probleem in controle(spel)])

    kasboek, kosten = controleer_kasboek(nagespeeld)
    tegenstanders = [
        f"{spel.markt.naam}, {probleem}"
        for spel, ander in zip(spellen, nagespeeld.tegen)
        for probleem in controleer_tegenstanders(spel, ander)
    ]
    return {
        "elke_handelsdag_een_vraag_of_een_plafond": alle(controleer_vragen),
        "dossier_is_wat_op_die_dag_bekend_was": alle(oefenen.controleer_dossiers),
        "besluit_volgt_uit_de_vijf_antwoorden": alle(oefenen.controleer_besluiten),
        "bewakers_en_uitvoering": alle(oefenen.controleer_uitvoering),
        "plafonds_houden_tegen_wat_ze_moeten_tegenhouden": beoordeel(controleer_plafonds(spellen, nagespeeld.gestopt)),
        "kasboek_klopt_en_blijft_onder_beide_plafonds": beoordeel(kasboek),
        "tegenstanders_op_dezelfde_dagen_en_dezelfde_voorstellen_geven_dezelfde_orders": beoordeel(tegenstanders),
    }, kosten


# --------------------------------------------------------------------------- verslag


def verslag_van(nagespeeld: Nagespeeld) -> dict:
    """De uitslag van het naspelen van één deelnemer: aantallen, kosten, controles en de lat.

    Van de lat staan er alleen verschillen in. De dagreeksen waar ze uit volgen worden
    niet bewaard; ze zijn uit het antwoordenboek opnieuw uit te rekenen, zonder model.
    """
    deelnemer = nagespeeld.deelnemer
    gecontroleerd, kosten = controles(nagespeeld)
    verslag = {
        "arena": nagespeeld.arena,
        "deelnemer": deelnemer.naam,
        "model": deelnemer.model,
        "eerste": nagespeeld.eerste.isoformat(),
        "laatste": {markt: dag.isoformat() for markt, dag in nagespeeld.laatste.items()},
        "markten": {spel.markt.naam: tel(spel) for spel in nagespeeld.spellen},
        "kosten": kosten,
        "controles": gecontroleerd,
        "klopt": all(controle["klopt"] for controle in gecontroleerd.values()),
        "willekeurige_handelaren": nagespeeld.willekeurige_handelaren,
        "lat": lat.lat([nagespeeld.stuk]),
        "afdruk": afdruk(nagespeeld.spellen),
    }
    verslag["samenvatting"] = samenvatting(verslag)
    return verslag


def _euro(bedrag: float) -> str:
    return f"{bedrag:+.2f}".replace(".", ",")


def _komma(getal: float | None, cijfers: int = 2) -> str:
    return "niet te berekenen" if getal is None else f"{getal:.{cijfers}f}".replace(".", ",")


def regels_van_de_lat(uitslag: dict, naam: str) -> list[str]:
    """De lat in gewone taal. Alleen verschillen, in euro over de vier potjes samen en na alle kosten."""

    def haalt(punt: dict) -> str:
        return "gehaald" if punt["gehaald"] else "niet gehaald"

    punten, erbij = uitslag["punten"], uitslag["erbij"]
    een, twee, drie, vier, vijf, zes = (punten[sleutel] for sleutel in sorted(punten))
    regels = [
        f"  De lat over {' en '.join(uitslag['stukken'])}, {uitslag['eerste_dag']} tot en met {uitslag['laatste_dag']} "
        f"({uitslag['dagen']} kalenderdagen). Bedragen in euro over de vier potjes samen, na alle kosten:",
        f"    1. {naam} min vasthouden: {_euro(een['speler_min_vasthouden_euro'])} (moet boven nul): {haalt(een)}",
        f"    2. {naam} min spoor B: {_euro(twee['speler_min_spoor_b_euro'])}; {naam} min de willekeurige instapper: "
        f"{_euro(twee['speler_min_willekeurige_instapper_euro'])} (allebei boven nul): {haalt(twee)}",
    ]
    for stuk, markten in twee["niets_te_timen"].items():
        regels.append(f"       niets te timen in {stuk} op: {', '.join(markten)}; daar geldt het eigen handelsresultaat")
    regels += [
        f"    3. voorsprong op spoor B per dag: {_komma(drie['standaardfouten'])} standaardfouten boven nul "
        f"(moet boven {_komma(drie['grens'])}): {haalt(drie)}",
        f"    4. bij dubbele handelskosten, {naam} min vasthouden: {_euro(vier['speler_min_vasthouden_euro'])} "
        f"(moet boven nul): {haalt(vier)}",
        f"    5. de vijf herhalingen eens bij {_komma(100 * vijf['deel_van_de_besluiten'], 0)} procent van de besluiten "
        f"(minstens {_komma(100 * vijf['grens'], 0)}): {haalt(vijf)}",
        "    6. besluiten per markt: "
        + ", ".join(f"{markt} {aantal}" for markt, aantal in zes["besluiten_per_markt"].items())
        + f" (minstens {zes['nodig']} per markt): {haalt(zes)}",
        f"  Oordeel op dit meetmoment: {uitslag['oordeel']}"
        + ("" if zes["gehaald"] else f" (nog geen {zes['nodig']} besluiten per markt)"),
    ]
    if uitslag["weerlegd_op_dit_meetmoment"]:
        regels.append(f"  {naam} is op dit meetmoment weerlegd: zijn dagelijkse verschil met vasthouden ligt ver onder nul.")
    zeker = erbij["zekerheid"]
    regels += [
        f"  Erbij gehouden: verschil met vasthouden per dag {_komma(erbij['verschil_met_vasthouden_per_dag']['standaardfouten'])} "
        f"standaardfouten (weerlegd onder -{_komma(drie['grens'])} bij genoeg besluiten); "
        f"spoor B min vasthouden {_euro(erbij['spoor_b_min_vasthouden_euro'])}; de willekeurige instapper min vasthouden "
        f"{_euro(erbij['willekeurige_instapper_min_vasthouden_euro'])}",
        f"    {erbij['orders']} orders; handelskosten {_komma(erbij['handelskosten_euro'])} euro en modelkosten "
        f"{_komma(erbij['modelkosten_euro'])} euro, samen {_komma(100 * erbij['kosten_als_deel_van_het_kapitaal'])} procent "
        "van het kapitaal",
        f"    grootste terugval min die van vasthouden: {_komma(100 * erbij['grootste_terugval_min_die_van_vasthouden'], 1)} punten; "
        f"zekerheid over {zeker['besluiten']} besluiten: kwadratische fout min die van altijd 50 procent zeggen "
        f"{_komma(zeker['kwadratische_fout_min_die_van_altijd_50'], 4)} (onder nul is beter)",
    ]
    for vak in zeker["per_opgegeven_kans"]:
        if vak["besluiten"]:
            regels.append(
                f"      zei {vak['van_procent']} tot {vak['tot_procent']} procent kans op een hoger slot (gemiddeld "
                f"{_komma(100 * vak['gemiddeld_opgegeven'], 0)}): {vak['besluiten']} keer, het slot was "
                f"{_komma(100 * vak['deel_hoger'], 0)} procent van de keren hoger"
            )
    return regels


def regels_van_de_telling(verslag: dict) -> list[str]:
    """De aantallen per markt, de kosten en de controles van één deelnemer, in gewone taal."""
    kosten = verslag["kosten"]
    regels = []
    for markt, cijfers in verslag["markten"].items():
        regel = (
            f"    {markt}: {cijfers['handelsdagen']} handelsdagen, {cijfers['vragen']} vragen, "
            f"{oefenen.duizend(cijfers['antwoorden'])} antwoorden waarvan {oefenen.duizend(cijfers['geldige_formulieren'])} een "
            f"geldig formulier; {cijfers['groep_van_drie']} keer een groep van drie, {cijfers['voorstellen']} voorstellen, "
            f"{cijfers['orders']} orders"
        )
        if cijfers["niet_gevraagd_door_het_maandplafond"] or cijfers["niet_gevraagd_na_het_eenmalige_plafond"]:
            regel += (
                f"; niet gevraagd: {cijfers['niet_gevraagd_door_het_maandplafond']} keer door het maandplafond en "
                f"{cijfers['niet_gevraagd_na_het_eenmalige_plafond']} keer na het eenmalige plafond"
            )
        if cijfers["afgebroken_tijdens_de_vraag"]:
            regel += (
                f"; {cijfers['afgebroken_tijdens_de_vraag']} keer brak een run af terwijl de vraag bij het model lag: "
                "die telt als geen antwoord, met het hoogste bedrag geboekt"
            )
        regels.append(regel)
    regels.append(
        f"    modelkosten: {oefenen.in_dollar(kosten['dollar'])} dollar in {oefenen.duizend(kosten['posten'])} posten; de "
        f"duurste maand {oefenen.in_dollar(kosten['duurste_maand_dollar'])} dollar (maandplafond "
        f"{oefenen.in_dollar(kosten['maandplafond_dollar'])}); het eenmalige plafond is "
        f"{oefenen.in_dollar(kosten['eenmalig_plafond_dollar'])}"
    )
    if kosten["eenmalig_plafond_op"] is not None:
        op = kosten["eenmalig_plafond_op"]
        regels.append(f"    het eenmalige plafond raakte op {op['dag']} op (bij {op['markt']}): daarna kwam er geen besluit meer")
    for controle, oordeel in verslag["controles"].items():
        tekst = controle.replace("_", " ")
        if oordeel["klopt"]:
            regels.append(f"    klopt: {tekst}")
        else:
            regels.append(f"    KLOPT NIET: {tekst} ({oordeel['aantal_problemen']} problemen)")
            regels += [f"      {probleem}" for probleem in oordeel["problemen"]]
    return regels


def samenvatting(verslag: dict) -> str:
    laatste = max(verslag["laatste"].values())
    regels = [f"Naspelen van {verslag['deelnemer']} ({verslag['model']}), {verslag['eerste']} tot en met {laatste}:"]
    regels += regels_van_de_telling(verslag)
    if verslag["willekeurige_handelaren"] != lat.WILLEKEURIGE_HANDELAREN:
        regels.append(
            f"    LET OP: gespeeld met {verslag['willekeurige_handelaren']} willekeurige handelaren per markt en niet met "
            f"{lat.WILLEKEURIGE_HANDELAREN}: dit is niet de lat uit de voorregistratie"
        )
    regels += regels_van_de_lat(verslag["lat"], verslag["deelnemer"])
    return "\n".join(regels)
