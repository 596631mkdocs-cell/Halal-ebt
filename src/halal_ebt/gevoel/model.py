"""De modelkamer: de enige plek waar een taalmodel wordt aangeroepen.

Een strategie mag het netwerk niet op. Ze geeft een vraag terug aan de tijdmachine, en
die legt hem hier voor. De modelkamer doet drie dingen en niets anders:

1. Ze kijkt of het maandplafond van deze post de vraag nog toelaat. Zo niet, dan komt
   er geen antwoord en wordt er niets uitgegeven.
2. Ze laat het model de vraag beantwoorden, elke herhaling los van de andere.
3. Ze boekt per antwoord wat het kostte en geeft een verslag terug voor het logbestand.

Het model zelf zit achter één kleine afspraak: een ``naam`` uit de tarieflijst,
``prompt_tokens(vraag)`` als bovengrens voor de lengte van de prompt, en
``stel(vraag, max_uitvoer)`` dat per herhaling één ``Antwoord`` teruggeeft. Daardoor
werken de tests met een nepmodel en staat de echte aansluiting in een eigen module.

Het ``Antwoordenboek`` staat vóór de modelkamer en bewaart elk verslag op schijf. Een
vraag die al beantwoord is, wordt nooit opnieuw gesteld: het eerste antwoord geldt.
"""

from __future__ import annotations

import json
import os
import threading
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Callable

from ..kern import UTC, Vraag, tijd_naar_tekst, vaste_json, vingerafdruk
from .kostenteller import TARIEVEN, Kostenteller, Verbruik, hoogstens_dollar


@dataclass(frozen=True)
class Antwoord:
    """Eén herhaling: de tekst van het model, of ``None`` als er geen bruikbaar antwoord kwam."""

    tekst: str | None
    verbruik: Verbruik = Verbruik()
    opmerking: str = ""
    kenmerk: str = ""  # het nummer dat de API aan dit antwoord gaf, om het later terug te vinden


def bovengrens_tokens(vraag: Vraag) -> int:
    """Meer tokens dan dit kan de prompt niet zijn: één token per byte, plus wat de API eromheen zet.

    Een dossier is vooral cijfers, en die kosten meer tokens per teken dan gewone tekst.
    Daarom rekent het plafond met deze grens en niet met een gemiddelde. De proefmeting
    laat zien hoe ruim hij is.
    """
    return len(vraag.opdracht.encode("utf-8")) + len(vraag.dossier.encode("utf-8")) + 100


class NepModel:
    """Een model zonder netwerk, voor tests en voor de generale repetitie.

    ``antwoord(vraag, nummer)`` geeft de tekst van herhaling ``nummer`` (vanaf 0), of
    ``None``. Het verbruik is verzonnen maar heeft de vorm van het echte: de eerste
    herhaling schrijft de prompt naar de cache, de volgende lezen hem daaruit.
    """

    def __init__(self, naam: str, antwoord: Callable[[Vraag, int], str | None], *, tokens_uit: int = 300):
        self.naam = naam
        self._antwoord = antwoord
        self.tokens_uit = tokens_uit
        self.gesteld: list[Vraag] = []

    def prompt_tokens(self, vraag: Vraag) -> int:
        return bovengrens_tokens(vraag)

    def stel(self, vraag: Vraag, max_uitvoer: int) -> list[Antwoord]:
        self.gesteld.append(vraag)
        prompt = (len(vraag.opdracht) + len(vraag.dossier)) // 3  # ongeveer wat een echte prompt telt
        uit = min(self.tokens_uit, max_uitvoer)
        return [
            Antwoord(
                self._antwoord(vraag, nummer),
                Verbruik(cache_geschreven=prompt, uitvoer=uit) if nummer == 0 else Verbruik(cache_gelezen=prompt, uitvoer=uit),
            )
            for nummer in range(vraag.herhalingen)
        ]


class Modelkamer:
    """Beantwoordt vragen met één model, op één post van het kasboek.

    ``post`` is de naam waaronder de kosten geboekt worden en waarvoor het plafond geldt,
    bijvoorbeeld de speler in het duel. ``max_uitvoer`` is het grootste aantal tokens dat
    één antwoord mag kosten; denken telt daarin mee. ``klok`` geeft het moment waarop de
    kosten geboekt worden, en dus de kalendermaand waarvoor het plafond geldt. Zonder klok
    is dat het echte moment van de aanroep, zoals bij live en bij de arena's die één keer
    draaien. Wie een oude periode naspeelt, geeft de klok van de nagespeelde wereld mee:
    het maandplafond geldt dan per nagespeelde maand, zoals de voorregistratie zegt.

    Vragen mogen naast elkaar lopen. Een vraag die uitstaat, houdt haar hoogste prijs
    gereserveerd tot ze is geboekt: zo komen vragen die tegelijk lopen samen nooit boven
    het plafond uit.
    """

    def __init__(
        self,
        model,
        teller: Kostenteller,
        post: str,
        *,
        max_uitvoer: int,
        klok: Callable[[], datetime] | None = None,
    ):
        if model.naam not in TARIEVEN:
            raise ValueError(f"geen tarief bekend voor model {model.naam!r}")
        if post not in teller.plafond:
            raise ValueError(f"voor {post!r} ligt geen plafond vast")
        if not isinstance(max_uitvoer, int) or isinstance(max_uitvoer, bool) or max_uitvoer < 1:
            raise ValueError(f"max_uitvoer is een aantal tokens, kreeg {max_uitvoer!r}")
        self.model = model
        self.teller = teller
        self.post = post
        self.max_uitvoer = max_uitvoer
        self._klok = klok if klok is not None else (lambda: datetime.now(UTC))
        self._slot = threading.Lock()
        self._uitstaand: list[float] = []  # de hoogste prijs van elke vraag die nu loopt

    def hoogstens(self, vraag: Vraag) -> float:
        """Wat deze vraag in het ongunstigste geval kost: daar rekent het plafond mee."""
        return hoogstens_dollar(self.model.naam, self.model.prompt_tokens(vraag), self.max_uitvoer, vraag.herhalingen)

    def knelpunt(self, vraag: Vraag) -> str | None:
        """Welk plafond deze vraag nu zou tegenhouden: ``"maand"``, ``"eenmalig"`` of ``None``. Vraagt en boekt niets."""
        nu, hoogstens = self._klok(), self.hoogstens(vraag)
        with self._slot:
            return self.teller.knelpunt(self.post, nu, hoogstens + sum(self._uitstaand))

    def _kop(self, vraag: Vraag, nu: datetime, hoogstens: float) -> dict:
        return {
            "post": self.post,
            "model": self.model.naam,
            "tijd": tijd_naar_tekst(nu),
            "vraag": {
                "afdruk": vraag.afdruk(),
                "opdracht": vingerafdruk(vraag.opdracht.encode("utf-8")),
                "dossier": vraag.dossier,
                "herhalingen": vraag.herhalingen,
            },
            "max_uitvoer": self.max_uitvoer,
            "hoogstens_dollar": hoogstens,
        }

    def niet_gevraagd(self, vraag: Vraag, melding: str, plafond: str | None = None) -> dict:
        """Het verslag van een vraag die niet gesteld is: geen antwoord, geen kosten, en in ``melding`` waarom niet.

        ``plafond`` zegt welk plafond de vraag tegenhield: ``"maand"`` of ``"eenmalig"``.
        """
        return self._geen(self._kop(vraag, self._klok(), self.hoogstens(vraag)), melding, plafond)

    @staticmethod
    def _geen(kop: dict, melding: str, plafond: str | None) -> dict:
        geen = {"tekst": None, "verbruik": None, "dollar": 0.0, "opmerking": "niet gevraagd: plafond", "kenmerk": ""}
        return {
            **kop,
            "antwoorden": [dict(geen) for _ in range(kop["vraag"]["herhalingen"])],
            "dollar": 0.0,
            "melding": melding,
            "plafond": plafond,
        }

    def beantwoord(self, vraag: Vraag) -> dict:
        """Leg de vraag voor en geef het verslag terug. Er komt altijd één regel per herhaling."""
        nu, hoogstens = self._klok(), self.hoogstens(vraag)
        verslag = self._kop(vraag, nu, hoogstens)
        with self._slot:
            ruimte = self.teller.ruimte(self.post, nu) - sum(self._uitstaand)
            knel = self.teller.knelpunt(self.post, nu, hoogstens + sum(self._uitstaand))
            if knel is None:
                self._uitstaand.append(hoogstens)
        if knel is not None:
            soort = "het maandplafond" if knel == "maand" else "het eenmalige plafond"
            return self._geen(
                verslag,
                f"plafond bereikt: deze vraag kan hoogstens {hoogstens:.4f} dollar kosten en "
                f"{self.post} heeft nog {ruimte:.4f} dollar onder zijn plafond ({soort} houdt haar tegen); "
                "er is niets gevraagd",
                knel,
            )

        try:
            antwoorden = list(self.model.stel(vraag, self.max_uitvoer))
        except BaseException:
            with self._slot:
                self._uitstaand.remove(hoogstens)
            raise
        regels, totaal = [], 0.0
        with self._slot:  # boeken en de reservering loslaten in één keer
            self._uitstaand.remove(hoogstens)
            if len(antwoorden) != vraag.herhalingen:
                raise RuntimeError(
                    f"het model gaf {len(antwoorden)} antwoorden op een vraag met {vraag.herhalingen} herhalingen"
                )
            for nummer, antwoord in enumerate(antwoorden, 1):
                dollar = self.teller.boek(
                    self.post,
                    self.model.naam,
                    nu,
                    antwoord.verbruik,
                    f"vraag {vraag.afdruk()[:16]}, herhaling {nummer} van {vraag.herhalingen}",
                )
                totaal += dollar
                regels.append(
                    {
                        "tekst": antwoord.tekst,
                        "verbruik": antwoord.verbruik.als_dict(),
                        "dollar": dollar,
                        "opmerking": antwoord.opmerking,
                        "kenmerk": antwoord.kenmerk,
                    }
                )
        return {**verslag, "antwoorden": regels, "dollar": totaal, "melding": ""}


class Antwoordenboek:
    """Bewaart elk verslag van een modelkamer en stelt dezelfde vraag nooit twee keer.

    Een run kan afbreken en later verdergaan, of dezelfde periode nog eens doorlopen. Dan
    komt een vraag die al gesteld is uit het boek: er wordt niets opnieuw gevraagd en
    niets opnieuw betaald. Dat is ook een spelregel. Wie een vraag nog eens mag stellen,
    kan kiezen welk antwoord hem bevalt; hier geldt het eerste, ook als daarin herhalingen
    zonder antwoord bleven.

    Het boek is een bestand met één verslag per regel en wordt alleen aangevuld. Een vraag
    is dezelfde als opdracht, dossier en aantal herhalingen gelijk zijn, voor dezelfde
    post, hetzelfde model en hetzelfde maximum aan uitvoer. Een vraag die op het plafond
    stuitte, is niet gesteld en komt niet in het boek.

    Vragen mogen naast elkaar lopen. Komt dezelfde vraag twee keer tegelijk binnen, dan
    wacht de tweede op het antwoord van de eerste.
    """

    def __init__(self, pad: str | Path, kamer: Modelkamer):
        self.pad = Path(pad)
        self.kamer = kamer
        self.uit_het_boek = 0  # zo vaak kwam het antwoord in deze run uit het boek
        self._bekend: dict[tuple, dict] = {}
        self._slot = threading.Lock()
        self._onderweg: dict[tuple, threading.Event] = {}  # vragen die nu bij het model liggen
        if self.pad.exists():
            with open(self.pad, encoding="utf-8") as bestand:
                for nummer, regel in enumerate(bestand, 1):
                    if not regel.strip():
                        continue
                    try:
                        verslag = json.loads(regel)
                        sleutel = self._sleutel_van(verslag)
                    except (ValueError, KeyError, TypeError) as fout:
                        raise ValueError(f"{self.pad}, regel {nummer}: onleesbaar verslag in het antwoordenboek") from fout
                    if sleutel in self._bekend:
                        raise ValueError(f"{self.pad}, regel {nummer}: deze vraag staat al in het antwoordenboek")
                    self._bekend[sleutel] = verslag

    @staticmethod
    def _sleutel_van(verslag: dict) -> tuple:
        return (
            verslag["post"],
            verslag["model"],
            verslag["max_uitvoer"],
            verslag["vraag"]["afdruk"],
            verslag["vraag"]["herhalingen"],
        )

    def __len__(self) -> int:
        return len(self._bekend)

    def _sleutel(self, vraag: Vraag) -> tuple:
        return (self.kamer.post, self.kamer.model.naam, self.kamer.max_uitvoer, vraag.afdruk(), vraag.herhalingen)

    def kent(self, vraag: Vraag) -> bool:
        """Staat het antwoord op deze vraag al in het boek? Vraagt niets."""
        with self._slot:
            return self._sleutel(vraag) in self._bekend

    def beantwoord(self, vraag: Vraag) -> dict:
        """Geef het bewaarde verslag terug, of leg de vraag voor aan de modelkamer en bewaar wat eruit komt."""
        sleutel = self._sleutel(vraag)
        while True:
            with self._slot:
                if sleutel in self._bekend:
                    self.uit_het_boek += 1
                    return {**self._bekend[sleutel], "uit_het_boek": True}
                ander = self._onderweg.get(sleutel)
                if ander is None:
                    klaar = self._onderweg[sleutel] = threading.Event()
                    break
            ander.wait()  # dezelfde vraag ligt al bij het model: wacht op dat antwoord
        try:
            verslag = self.kamer.beantwoord(vraag)
            if verslag["melding"]:
                return verslag  # niet gesteld: het plafond hield de vraag tegen
            with self._slot:
                self.pad.parent.mkdir(parents=True, exist_ok=True)
                with open(self.pad, "a", encoding="utf-8", newline="\n") as bestand:
                    bestand.write(vaste_json(verslag).decode("utf-8") + "\n")
                    bestand.flush()
                    os.fsync(bestand.fileno())
                self._bekend[sleutel] = verslag
            return verslag
        finally:
            with self._slot:
                del self._onderweg[sleutel]
            klaar.set()
