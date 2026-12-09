"""De vier markten van het duel: elke markt een eigen wereld met een eigen potje.

De handelaar op gevoel speelt per markt onder dezelfde omstandigheden als de regel van
spoor B op die markt: goud en zilver zoals in de toets van H1, bitcoin en ether zoals in
die van C1. Daarom komen de koersen, de kosten, de bewaker en de uitvoerprijs hier uit de
speelvelden van die toetsen en staan ze niet nog eens los opgeschreven.

Geld gaat niet van het ene potje naar het andere. Elke markt is dus een eigen wereld, met
alleen de koersen van die markt.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Sequence

from .. import toets
from ..eisen import C1, H1, Speelveld, Toetsplan
from ..kern import UTC, Koers
from ..kosten import Kostenmodel
from ..wereld import Wereld

POT = 250.0  # euro per markt: 1.000 euro per speler, verdeeld over vier markten
HANDELAAR = "halal_ebt.gevoel.handelaar:Gevoelshandelaar"
VOLGORDE = ("goud", "zilver", "bitcoin", "ether")  # de vaste volgorde waarin de markten aan de beurt komen
_TIK = timedelta(microseconds=1)


def dag_van(koers: Koers) -> date:
    """De dag waar een dagkoers bij hoort. Een kaars die om middernacht sluit, is van de dag ervoor."""
    return (koers.tijd.astimezone(UTC) - timedelta(seconds=1)).date()


def venster(eerste: date, laatste: date) -> tuple[datetime, datetime]:
    """Begin en eind (allebei inbegrepen) van een wereld die de dagen ``eerste`` tot en met ``laatste`` speelt."""
    if laatste < eerste:
        raise ValueError("de laatste dag ligt niet vóór de eerste")
    begin = datetime(eerste.year, eerste.month, eerste.day, tzinfo=UTC) + _TIK
    eind = datetime(laatste.year, laatste.month, laatste.day, tzinfo=UTC) + timedelta(days=1)
    return begin, eind


@dataclass(frozen=True)
class Markt:
    """Eén markt van het duel, met het speelveld van de regel van spoor B op die markt."""

    naam: str
    plan: Toetsplan  # de toets waar de omstandigheden uit komen: H1 of C1
    veld: Speelveld
    koersen: tuple[Koers, ...]  # alleen van deze markt, oud naar nieuw

    @property
    def wachtdagen(self) -> int:
        """Zoveel handelsdagen moet er na een transactie verstrijken voor de volgende mag."""
        return 0 if self.veld.sharia is None else self.veld.sharia.afwikkel_koersen

    @property
    def kosten_per_kant(self) -> float:
        return self.veld.kosten.per_kant()

    @property
    def regel_in_dossier(self) -> str:
        """Wat er in het dossier achter "Markt:" staat."""
        return f"{self.naam}, in euro"

    def instellingen(self) -> dict:
        """De instellingen van de handelaar op gevoel voor deze markt."""
        return {
            "instrument": self.naam,
            "markt": self.regel_in_dossier,
            "kosten_per_kant": self.kosten_per_kant,
            "wachtdagen": self.wachtdagen,
        }

    def dagen(self, eerste: date, laatste: date) -> list[Koers]:
        """De koersen van de handelsdagen van ``eerste`` tot en met ``laatste``."""
        return [koers for koers in self.koersen if eerste <= dag_van(koers) <= laatste]

    def wereld(self, eerste: date, laatste: date, *, kosten: Kostenmodel | None = None) -> Wereld:
        """Een verse wereld voor deze markt: een vol potje, geen positie, en alles van vóór ``eerste`` als verleden."""
        begin, eind = venster(eerste, laatste)
        return Wereld(
            self.koersen,
            startkapitaal=POT,
            kosten=self.veld.kosten if kosten is None else kosten,
            sharia=self.veld.sharia,
            uitvoerprijs=self.veld.uitvoerprijs,
            begin=begin,
            eind=eind,
        )

    def zonder_kluis(self) -> "Markt":
        """Dezelfde markt met alleen de koersen van vóór de kluis van de regel van spoor B."""
        return replace(self, koersen=tuple(koers for koers in self.koersen if koers.tijd < self.plan.kluis_begint))


def van_veld(naam: str, plan: Toetsplan, veld: Speelveld) -> Markt:
    """Maak een markt uit het speelveld van een toets. Weigert een markt zonder koersen."""
    if naam not in plan.instrumenten:
        raise ValueError(f"{naam} hoort niet bij {plan.hypothese}")
    koersen = tuple(sorted((koers for koers in veld.koersen if koers.instrument == naam), key=lambda k: k.tijd))
    if not koersen:
        raise ValueError(f"het speelveld van {plan.hypothese} heeft geen koersen van {naam}")
    return Markt(naam, plan, veld, koersen)


def markten(map_: str | Path, namen: Sequence[str] = VOLGORDE) -> list[Markt]:
    """De markten van het duel op de echte koersen in ``map_``, in de vaste volgorde."""
    map_ = Path(map_)
    velden = {}
    lijst = []
    for naam in namen:
        plan = next((plan for plan in (H1, C1) if naam in plan.instrumenten), None)
        if plan is None:
            raise ValueError(f"{naam} is geen markt van het duel")
        if plan.hypothese not in velden:
            velden[plan.hypothese] = toets.speelveld(plan.hypothese, map_)
        lijst.append(van_veld(naam, plan, velden[plan.hypothese]))
    return lijst
