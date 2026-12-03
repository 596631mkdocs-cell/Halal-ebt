"""De kluis: het laatste stuk data blijft op slot tot de ene eindtoets.

Tijdens het ontwikkelen krijgt de wereld alleen data van vóór de kluis. Wat de wereld
niet heeft, kan niemand per ongeluk gebruiken. De kluis openen kan per hypothese één
keer, en alleen via het logboek.
"""

from __future__ import annotations

from datetime import datetime
from typing import Iterable

from .kern import UTC, Koers, Waarneming
from .logboek import Logboek

# Uit het backtestplan: dagdata 2023 tot en met 2026, intraday en crypto 2025 en 2026.
KLUIS_BEGINT = {
    "dagdata": datetime(2023, 1, 1, tzinfo=UTC),
    "intraday": datetime(2025, 1, 1, tzinfo=UTC),
    "crypto": datetime(2025, 1, 1, tzinfo=UTC),
}


def buiten_de_kluis(
    koersen: Iterable[Koers], waarnemingen: Iterable[Waarneming], soort: str
) -> tuple[list[Koers], list[Waarneming]]:
    """Houd alleen over wat vóór het begin van de kluis bekend was."""
    grens = KLUIS_BEGINT[soort]
    return (
        [koers for koers in koersen if koers.tijd < grens],
        [waarneming for waarneming in waarnemingen if waarneming.bekend_op < grens],
    )


def open_de_kluis(logboek: Logboek, hypothese: str, variant: dict, begin: str, eind: str) -> dict:
    """Meld de eindtoets op de kluisdata aan. Een tweede keer geeft ``KluisAlOpen``."""
    return logboek.registreer_poging(hypothese, variant, begin, eind, kluis=True)
