"""De opdracht en het dossier: alles wat het model te zien krijgt.

De opdracht is bij elk besluit en in elke arena dezelfde tekst. Het dossier is één
markt met alleen koersen: weeksloten voor het lange beeld, dagsloten voor het korte,
plus de eigen positie en de laatste besluiten. Bij dezelfde invoer komt er letter voor
letter hetzelfde dossier uit. Daardoor krijgen de vijf herhalingen precies dezelfde
vraag.

De tekst van de opdracht staat ook in ``logboek/voorregistraties/A1-handelaar-op-gevoel.md``.
Een test bewaakt dat beide gelijk blijven.
"""

from __future__ import annotations

import math
from datetime import date
from typing import Sequence

DAGEN = 120  # dagsloten in het dossier
WEKEN = 104  # weeksloten vóór de dagsloten
LAATSTE_BESLUITEN = 5
_TELWOORDEN = ("nul", "één", "twee", "drie", "vier", "vijf", "zes", "zeven", "acht", "negen", "tien")

OPDRACHT = """\
Je bent een handelaar. Je neemt één keer per handelsdag één besluit over één markt.

Wat je mag: een deel van je geld in deze markt zetten, van 0 tot 100 procent. De rest
blijft contant en levert niets op. Short gaan en hefboom bestaan niet.

Wat je krijgt: alleen het dossier hieronder. Je kunt niets opzoeken en je krijgt geen
nieuws. Staat er geen naam van de markt of geen datum, dan is dat met opzet. Probeer
dan niet te raden welke markt of welk jaar het is, en beslis op wat je ziet.

Je doel: over maanden meer overhouden dan iemand die deze markt koopt en vasthoudt, na
kosten. Elke wijziging van je positie kost geld. Hoeveel staat in het dossier. Wil je
niets veranderen, noem dan je huidige positie.

Beslis op je eigen oordeel. Niemand vraagt je een regel te volgen.

Antwoord met precies deze vier regels en niets anders:

POSITIE: een heel getal van 0 tot 100, het percentage dat je vanaf nu in de markt wilt
ZEKERHEID: een heel getal van 0 tot 100, de kans in procenten dat de slotkoers bij je volgende besluit hoger is dan de laatste slotkoers in het dossier
REDEN: één zin
WEERLEGGING: één zin over wat zou laten zien dat je ongelijk hebt"""


def vijf_cijfers(waarde: float) -> str:
    """Een koers met vijf cijfers en een komma: 71,324 of 2431,6 of 85432."""
    if not math.isfinite(waarde) or waarde <= 0:
        raise ValueError(f"een koers is een positief getal, kreeg {waarde!r}")
    voor_de_komma = max(1, math.floor(math.log10(waarde)) + 1)
    return f"{waarde:.{max(0, 5 - voor_de_komma)}f}".replace(".", ",")


def _procent(deel: float) -> str:
    return f"{round(deel * 100):d}"


def _kosten(deel: float) -> str:
    return f"{deel * 100:.2f}".replace(".", ",")


def wachtregel(wachtdagen: int) -> str:
    """De regel over de wachttijd, met het aantal in letters zoals in de voorregistratie."""
    aantal = _TELWOORDEN[wachtdagen] if wachtdagen < len(_TELWOORDEN) else str(wachtdagen)
    dagen = "handelsdag" if wachtdagen == 1 else "handelsdagen"
    return f"Wachttijd: na een koop of verkoop kan de volgende pas {aantal} {dagen} later."


def weeksloten(sloten: Sequence[tuple[date, float]]) -> list[tuple[date, float]]:
    """Het laatste slot van elke week (maandag tot en met zondag), oud naar nieuw."""
    per_week: dict[tuple[int, int], tuple[date, float]] = {}
    for dag, slot in sloten:
        per_week[dag.isocalendar()[:2]] = (dag, slot)
    return [per_week[week] for week in sorted(per_week)]


def stel_op(
    sloten: Sequence[tuple[date, float]],
    *,
    markt: str | None,
    kosten_per_kant: float,
    positie: float = 0.0,
    laatste_besluiten: Sequence[tuple[date, float | None]] = (),
    wachtdagen: int = 0,
) -> str:
    """Maak het dossier van één markt op één dag.

    ``sloten`` zijn alle dagsloten die op dit moment bekend zijn, oud naar nieuw; de
    laatste is van vandaag. ``markt`` is de regel achter "Markt:", bijvoorbeeld
    ``"goud, in euro"``. Met ``markt=None`` wordt het een blind dossier: geen naam, geen
    datums, en de reeks begint op 100. ``laatste_besluiten`` staan nieuw naar oud, met
    ``None`` voor een dag zonder besluit.
    """
    if not sloten:
        raise ValueError("een dossier zonder koersen bestaat niet")
    if any(niet_later >= later for (niet_later, _), (later, _) in zip(sloten, sloten[1:])):
        raise ValueError("de dagsloten moeten oplopen in de tijd, zonder dubbele dagen")
    if not 0.0 <= positie <= 1.0:
        raise ValueError("de positie ligt tussen 0 en 1")
    blind = markt is None

    dagen = list(sloten[-DAGEN:])
    weken = weeksloten(sloten[: len(sloten) - len(dagen)])[-WEKEN:]
    if blind:
        schaal = 100.0 / (weken[0][1] if weken else dagen[0][1])
        weken = [(dag, slot * schaal) for dag, slot in weken]
        dagen = [(dag, slot * schaal) for dag, slot in dagen]

    regels = [
        f"Markt: {'onbekend' if blind else markt}",
        f"Vandaag: {'dag ' + str(len(dagen)) if blind else dagen[-1][0].isoformat()}",
        f"Kosten: {_kosten(kosten_per_kant)} procent van elk bedrag dat je koopt of verkoopt.",
    ]
    if wachtdagen and not blind:
        regels.append(wachtregel(wachtdagen))
    regels.append(f"Je positie nu: {_procent(positie)} procent.")
    if laatste_besluiten and not blind:
        vorige = ", ".join(
            f"{dag.isoformat()} {'geen besluit' if doel is None else _procent(doel)}"
            for dag, doel in laatste_besluiten[:LAATSTE_BESLUITEN]
        )
        regels.append(f"Je laatste besluiten, nieuw naar oud: {vorige}")
    else:
        regels.append("Je laatste besluiten: geen")

    if weken:
        regels += ["", f"Weekslot van de {len(weken)} weken voor de dagkoersen, oud naar nieuw:"]
        regels += [
            f"{'week ' + str(nummer) if blind else dag.isoformat()} {vijf_cijfers(slot)}"
            for nummer, (dag, slot) in enumerate(weken, 1)
        ]
    regels += ["", f"Dagslot van de laatste {len(dagen)} handelsdagen, oud naar nieuw:"]
    regels += [
        f"{'dag ' + str(nummer) if blind else dag.isoformat()} {vijf_cijfers(slot)}"
        for nummer, (dag, slot) in enumerate(dagen, 1)
    ]
    return "\n".join(regels)
