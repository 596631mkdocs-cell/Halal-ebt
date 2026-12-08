"""Vijf keer hetzelfde besluit, los van elkaar: de middelste positie geldt.

Lopen de vijf ver uiteen, dan was het toeval en verandert er niets. Wat "ver uiteen"
is, ligt hier vast: minstens ``MIN_EENS`` geldige antwoorden moeten met hun positie
hooguit ``MAX_VERSCHIL`` van elkaar liggen. Is die groep er, dan valt de middelste
positie van alle geldige antwoorden er altijd binnen.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence

from .formulier import Formulier

HERHALINGEN = 5
MIN_EENS = 3
MAX_VERSCHIL = 0.25  # 25 punten op de schaal van 0 tot 100
_SPELING = 1e-9


@dataclass(frozen=True)
class Samengevoegd:
    """De uitkomst van de herhalingen samen.

    ``positie`` is ``None`` als er niets verandert: te weinig geldige antwoorden, of ze
    lopen te ver uiteen.
    """

    positie: float | None
    zekerheid: float | None
    reden: str
    weerlegging: str
    geldig: int  # het aantal geldig ingevulde formulieren
    eens: int  # de grootste groep waarvan de posities hooguit MAX_VERSCHIL uiteenlopen
    uitleg: str

    def als_dict(self) -> dict:
        return {
            "positie": self.positie,
            "zekerheid": self.zekerheid,
            "reden": self.reden,
            "weerlegging": self.weerlegging,
            "geldig": self.geldig,
            "eens": self.eens,
            "uitleg": self.uitleg,
        }


def _midden(waarden: list[float]) -> float:
    n = len(waarden)
    return (waarden[(n - 1) // 2] + waarden[n // 2]) / 2.0


def voeg_samen(
    antwoorden: Sequence[Formulier | None], *, min_eens: int = MIN_EENS, max_verschil: float = MAX_VERSCHIL
) -> Samengevoegd:
    """Maak van de herhalingen één besluit. ``None`` staat voor een ongeldig of ontbrekend antwoord."""
    if min_eens < 1:
        raise ValueError("min_eens moet minstens 1 zijn")
    geldig = sorted(
        (antwoord for antwoord in antwoorden if antwoord is not None),
        key=lambda f: (f.positie, f.zekerheid, f.reden, f.weerlegging),
    )
    aantal = len(geldig)
    eens = 0
    for begin in range(aantal):
        eind = begin
        while eind < aantal and geldig[eind].positie - geldig[begin].positie <= max_verschil + _SPELING:
            eind += 1
        eens = max(eens, eind - begin)

    if aantal < min_eens:
        uitleg = f"{aantal} van de {len(antwoorden)} antwoorden geldig, nodig: {min_eens}; er verandert niets"
        return Samengevoegd(None, None, "", "", aantal, eens, uitleg)
    if eens < min_eens:
        uitleg = (
            f"de antwoorden lopen te ver uiteen: hooguit {eens} liggen binnen {max_verschil:.0%} van elkaar, "
            f"nodig: {min_eens}; er verandert niets"
        )
        return Samengevoegd(None, None, "", "", aantal, eens, uitleg)

    middelste = geldig[(aantal - 1) // 2]
    return Samengevoegd(
        positie=_midden([f.positie for f in geldig]),
        zekerheid=_midden(sorted(f.zekerheid for f in geldig)),
        reden=middelste.reden,
        weerlegging=middelste.weerlegging,
        geldig=aantal,
        eens=eens,
        uitleg=f"{eens} van de {aantal} geldige antwoorden liggen binnen {max_verschil:.0%} van elkaar",
    )
