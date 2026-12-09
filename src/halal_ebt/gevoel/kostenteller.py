"""Wat het model kost, en het plafond dat daarop staat.

De handelaar op gevoel kost geld per besluit. Dat bedrag telt in het duel als vaste
kostenpost, dus het wordt hier per aanroep uitgerekend en bijgeschreven: uit de tokens
die de API zelf terugmeldt, tegen de lijstprijs. Is het maandplafond bereikt, dan komt
er geen nieuw besluit en blijft de positie staan.

De prijzen zijn de lijstprijzen van Anthropic in dollar per miljoen tokens, gelezen op
7 december 2026: https://platform.claude.com/docs/en/about-claude/pricing
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable, Mapping

from ..kern import UTC, tijd_naar_tekst, vaste_json

MILJOEN = 1_000_000.0
BATCHKORTING = 0.5  # batchverwerking kost de helft, ook voor wat uit de cache komt
HAIKU_GRENS = 100_000  # boven deze promptlengte rekent Haiku 5.5 een hoger tarief; dat sturen wij nooit


@dataclass(frozen=True)
class Tarief:
    """Lijstprijs in dollar per miljoen tokens."""

    invoer: float
    cache_schrijven: float  # cache van vijf minuten
    cache_lezen: float
    uitvoer: float  # denken telt als uitvoer


TARIEVEN: dict[str, Tarief] = {
    "claude-haiku-5-5": Tarief(invoer=0.10, cache_schrijven=0.125, cache_lezen=0.01, uitvoer=0.50),
    "claude-sonnet-5-5": Tarief(invoer=2.00, cache_schrijven=2.50, cache_lezen=0.10, uitvoer=10.00),
    "claude-opus-5-5": Tarief(invoer=4.00, cache_schrijven=5.00, cache_lezen=0.20, uitvoer=20.00),
    "claude-fable-5-2": Tarief(invoer=8.00, cache_schrijven=10.00, cache_lezen=0.20, uitvoer=40.00),
}


@dataclass(frozen=True)
class Verbruik:
    """De tokens van één aanroep, zoals de API ze terugmeldt."""

    invoer: int = 0  # niet uit de cache en niet naar de cache
    cache_geschreven: int = 0
    cache_gelezen: int = 0
    uitvoer: int = 0
    batch: bool = False

    def __post_init__(self):
        for naam in ("invoer", "cache_geschreven", "cache_gelezen", "uitvoer"):
            waarde = getattr(self, naam)
            if not isinstance(waarde, int) or isinstance(waarde, bool) or waarde < 0:
                raise ValueError(f"{naam} moet een aantal tokens zijn, kreeg {waarde!r}")

    @property
    def prompt(self) -> int:
        return self.invoer + self.cache_geschreven + self.cache_gelezen

    def als_dict(self) -> dict:
        return {
            "invoer": self.invoer,
            "cache_geschreven": self.cache_geschreven,
            "cache_gelezen": self.cache_gelezen,
            "uitvoer": self.uitvoer,
            "batch": self.batch,
        }


def kosten_dollar(model: str, verbruik: Verbruik) -> float:
    """Wat één aanroep kost tegen de lijstprijs."""
    if model not in TARIEVEN:
        raise ValueError(f"geen tarief bekend voor model {model!r}")
    if model == "claude-haiku-5-5" and verbruik.prompt > HAIKU_GRENS:
        raise ValueError(f"een prompt van {verbruik.prompt} tokens valt bij Haiku 5.5 in het hoge tarief")
    tarief = TARIEVEN[model]
    bedrag = (
        verbruik.invoer * tarief.invoer
        + verbruik.cache_geschreven * tarief.cache_schrijven
        + verbruik.cache_gelezen * tarief.cache_lezen
        + verbruik.uitvoer * tarief.uitvoer
    ) / MILJOEN
    return bedrag * BATCHKORTING if verbruik.batch else bedrag


def hoogstens_dollar(model: str, prompt_tokens: int, max_uitvoer: int, herhalingen: int) -> float:
    """De bovengrens voor één besluit: elke herhaling betaalt de volle prompt en vult zijn uitvoer."""
    duurste_invoer = max(TARIEVEN[model].invoer, TARIEVEN[model].cache_schrijven)
    return herhalingen * (prompt_tokens * duurste_invoer + max_uitvoer * TARIEVEN[model].uitvoer) / MILJOEN


class Kostenteller:
    """Een kasboek van modelkosten, per speler en per kalendermaand (UTC).

    Het kasboek is een bestand met één regel JSON per aanroep. Het wordt alleen
    aangevuld. ``plafond`` is het bedrag in dollar dat een speler per maand mag kosten.
    ``eenmalig`` noemt de spelers voor wie het plafond niet per maand geldt maar voor
    alles samen, zoals een arena die één keer draait: wat zij kosten telt op, in welke
    maand het ook valt.

    ``telt_mee`` koppelt zo'n eenmalige post aan een post met een maandplafond. Wat op de
    eenmalige post geboekt wordt, telt dan ook voor dat maandplafond, in de kalendermaand
    van de boeking. Zo valt het naspelen onder twee plafonds tegelijk: wat de arena in
    totaal mag kosten, en wat de deelnemer per nagespeelde maand mag kosten.

    ``ook_lezen`` zijn kasboeken van een andere arena. Ze worden bij het openen één keer
    gelezen en nooit aangevuld. Wat erin staat telt mee alsof het in dit kasboek stond.
    Zo valt een besluit van live onder hetzelfde maandplafond als de nagespeelde
    besluiten van dezelfde kalendermaand.
    """

    def __init__(
        self,
        pad: str | Path,
        plafond: dict[str, float],
        eenmalig: Iterable[str] = (),
        telt_mee: Mapping[str, str] | None = None,
        ook_lezen: Iterable[str | Path] = (),
    ):
        for speler, bedrag in plafond.items():
            if bedrag < 0:
                raise ValueError(f"het plafond van {speler} kan niet negatief zijn")
        self.pad = Path(pad)
        self.plafond = dict(plafond)
        self.eenmalig = frozenset(eenmalig)
        if not self.eenmalig <= set(self.plafond):
            raise ValueError("een eenmalig plafond hoort bij een speler met een plafond")
        self.telt_mee = dict(telt_mee or {})
        for post, maandpost in self.telt_mee.items():
            if post not in self.eenmalig:
                raise ValueError(f"alleen een eenmalige post kan ook voor een maandplafond meetellen, {post!r} is dat niet")
            if maandpost not in self.plafond or maandpost in self.eenmalig:
                raise ValueError(f"{maandpost!r} is geen post met een maandplafond")
        self.ook_lezen = tuple(Path(ander) for ander in ook_lezen)
        if self.pad in self.ook_lezen:
            raise ValueError("het eigen kasboek hoeft niet ook nog eens gelezen te worden")
        self._per_maand: dict[tuple[str, str], float] = {}
        for kasboek in (*self.ook_lezen, self.pad):
            self._lees(kasboek)

    def _lees(self, pad: Path) -> None:
        """Tel de posten van een kasboek bij. Een kasboek dat er nog niet is, is leeg."""
        if not pad.exists():
            return
        with open(pad, encoding="utf-8") as bestand:
            for nummer, regel in enumerate(bestand, 1):
                if not regel.strip():
                    continue
                try:
                    post = json.loads(regel)
                    speler, maand = post["speler"], post["tijd"][:7]
                    bedrag = float(post["dollar"])
                    if not isinstance(speler, str):
                        raise TypeError("de speler is geen tekst")
                except (ValueError, KeyError, TypeError) as fout:
                    raise ValueError(f"{pad}, regel {nummer}: onleesbare post in het kasboek") from fout
                self._tel_bij(speler, maand, bedrag)

    @staticmethod
    def _maand(tijd: datetime) -> str:
        return tijd_naar_tekst(tijd)[:7]

    def _sleutel(self, speler: str, maand: str) -> tuple[str, str]:
        return (speler, "" if speler in self.eenmalig else maand)

    def _tel_bij(self, speler: str, maand: str, bedrag: float) -> None:
        sleutels = [self._sleutel(speler, maand)]
        if speler in self.telt_mee:
            sleutels.append((self.telt_mee[speler], maand))  # ook voor het maandplafond van de deelnemer
        for sleutel in sleutels:
            self._per_maand[sleutel] = self._per_maand.get(sleutel, 0.0) + bedrag

    def uitgegeven(self, speler: str, tijd: datetime) -> float:
        """Wat deze speler in de kalendermaand van ``tijd`` al heeft gekost; bij een eenmalig plafond alles samen."""
        return self._per_maand.get(self._sleutel(speler, self._maand(tijd)), 0.0)

    def ruimte(self, speler: str, tijd: datetime) -> float:
        """Wat er nog onder het plafond past. Valt de post onder twee plafonds, dan telt de krapste."""
        if speler not in self.plafond:
            raise ValueError(f"voor {speler!r} ligt geen plafond vast")
        ruimte = self.plafond[speler] - self.uitgegeven(speler, tijd)
        maandpost = self.telt_mee.get(speler)
        if maandpost is not None:
            ruimte = min(ruimte, self.plafond[maandpost] - self.uitgegeven(maandpost, tijd))
        return ruimte

    def knelpunt(self, speler: str, tijd: datetime, hoogstens: float) -> str | None:
        """Welk plafond een uitgave van hoogstens dit bedrag tegenhoudt: ``"maand"``, ``"eenmalig"`` of ``None``.

        Valt een post onder twee plafonds en houden ze de uitgave allebei tegen, dan geldt
        het maandplafond. Dat gaat de volgende maand weer open; een eenmalig plafond niet.
        """
        if speler not in self.plafond:
            raise ValueError(f"voor {speler!r} ligt geen plafond vast")
        maandpost = self.telt_mee.get(speler, None if speler in self.eenmalig else speler)
        if maandpost is not None and hoogstens > self.plafond[maandpost] - self.uitgegeven(maandpost, tijd) + 1e-12:
            return "maand"
        if speler in self.eenmalig and hoogstens > self.plafond[speler] - self.uitgegeven(speler, tijd) + 1e-12:
            return "eenmalig"
        return None

    def mag(self, speler: str, tijd: datetime, hoogstens: float) -> bool:
        """Past een uitgave van hoogstens dit bedrag nog onder elk plafond dat voor deze speler geldt?"""
        return self.knelpunt(speler, tijd, hoogstens) is None

    def boek(self, speler: str, model: str, tijd: datetime, verbruik: Verbruik, waarvoor: str) -> float:
        """Schrijf één aanroep bij en geef terug wat hij kostte."""
        if speler not in self.plafond:
            raise ValueError(f"voor {speler!r} ligt geen plafond vast")
        bedrag = kosten_dollar(model, verbruik)
        post = {
            "tijd": tijd_naar_tekst(tijd.astimezone(UTC)),
            "speler": speler,
            "model": model,
            "waarvoor": waarvoor,
            "verbruik": verbruik.als_dict(),
            "dollar": bedrag,
        }
        self.pad.parent.mkdir(parents=True, exist_ok=True)
        with open(self.pad, "a", encoding="utf-8", newline="\n") as bestand:
            bestand.write(vaste_json(post).decode("utf-8") + "\n")
            bestand.flush()
            os.fsync(bestand.fileno())
        self._tel_bij(speler, self._maand(tijd), bedrag)
        return bedrag
