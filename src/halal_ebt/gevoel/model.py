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
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Callable

from ..kern import UTC, Vraag, tijd_naar_tekst, vingerafdruk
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
    één antwoord mag kosten; denken telt daarin mee. ``klok`` geeft het echte moment van
    de aanroep: de kosten vallen in de kalendermaand waarin ze gemaakt zijn, ook als de
    run een oude periode naspeelt.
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

    def beantwoord(self, vraag: Vraag) -> dict:
        """Leg de vraag voor en geef het verslag terug. Er komt altijd één regel per herhaling."""
        nu = self._klok()
        hoogstens = hoogstens_dollar(
            self.model.naam, self.model.prompt_tokens(vraag), self.max_uitvoer, vraag.herhalingen
        )
        verslag = {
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
        if not self.teller.mag(self.post, nu, hoogstens):
            ruimte = self.teller.ruimte(self.post, nu)
            geen = {"tekst": None, "verbruik": None, "dollar": 0.0, "opmerking": "niet gevraagd: plafond", "kenmerk": ""}
            return {
                **verslag,
                "antwoorden": [dict(geen) for _ in range(vraag.herhalingen)],
                "dollar": 0.0,
                "melding": (
                    f"plafond bereikt: deze vraag kan hoogstens {hoogstens:.4f} dollar kosten en "
                    f"{self.post} heeft deze maand nog {ruimte:.4f} dollar; er is niets gevraagd"
                ),
            }

        antwoorden = list(self.model.stel(vraag, self.max_uitvoer))
        if len(antwoorden) != vraag.herhalingen:
            raise RuntimeError(
                f"het model gaf {len(antwoorden)} antwoorden op een vraag met {vraag.herhalingen} herhalingen"
            )
        regels, totaal = [], 0.0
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
