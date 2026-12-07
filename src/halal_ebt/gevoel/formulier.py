"""Het besluitformulier van de handelaar op gevoel.

Gevoel is toegestaan, zolang het vooraf op papier staat. Bij elk besluit vult het model
hetzelfde formulier in, vier regels:

    POSITIE: 0 tot 100, het deel van het geld dat in de markt zit
    ZEKERHEID: 0 tot 100, de kans dat de koers bij het volgende besluit hoger staat
    REDEN: één zin
    WEERLEGGING: één zin, wat hem ongelijk zou geven

Hier staat alleen hoe dat formulier gelezen wordt. Een antwoord dat niet klopt, telt
als geen antwoord: er wordt niets geraden en niets bijgeschaafd.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

VELDEN = ("POSITIE", "ZEKERHEID", "REDEN", "WEERLEGGING")
MAX_TEKST = 1000  # tekens per tekstveld; wie langer schrijft, heeft het formulier niet ingevuld

VORM = (
    "POSITIE: een heel getal van 0 tot 100\n"
    "ZEKERHEID: een heel getal van 0 tot 100\n"
    "REDEN: één zin\n"
    "WEERLEGGING: één zin"
)

_REGEL = re.compile(r"^(POSITIE|ZEKERHEID|REDEN|WEERLEGGING)\s*:\s*(.*)$", re.IGNORECASE)
_GETAL = re.compile(r"^(\d{1,3}(?:[.,]\d+)?)\s*(?:%|procent)?$", re.IGNORECASE)


class OngeldigFormulier(ValueError):
    """Het antwoord van het model is geen geldig ingevuld formulier."""


@dataclass(frozen=True)
class Formulier:
    positie: float  # deel van het geld in de markt, tussen 0 en 1
    zekerheid: float  # kans, tussen 0 en 1, dat de koers bij het volgende besluit hoger staat
    reden: str
    weerlegging: str

    def als_dict(self) -> dict:
        return {
            "positie": self.positie,
            "zekerheid": self.zekerheid,
            "reden": self.reden,
            "weerlegging": self.weerlegging,
        }


def _getal(veld: str, tekst: str) -> float:
    gevonden = _GETAL.match(tekst.rstrip("."))
    if gevonden is None:
        raise OngeldigFormulier(f"{veld} is geen getal van 0 tot 100: {tekst!r}")
    waarde = float(gevonden.group(1).replace(",", "."))
    if not 0.0 <= waarde <= 100.0:
        raise OngeldigFormulier(f"{veld} ligt niet tussen 0 en 100: {tekst!r}")
    return waarde / 100.0


def lees(antwoord: str) -> Formulier:
    """Lees de vier velden uit het antwoord van het model.

    Regels zonder veldnaam worden overgeslagen, zodat een inleidende zin het formulier
    niet ongeldig maakt. De velden zelf worden streng gelezen: elk veld precies één
    keer, de getallen tussen 0 en 100, de teksten niet leeg.
    """
    if not isinstance(antwoord, str):
        raise OngeldigFormulier("het antwoord is geen tekst")
    velden: dict[str, str] = {}
    for regel in antwoord.splitlines():
        kaal = regel.replace("*", "").replace("`", "").strip().lstrip("-• ").strip()
        gevonden = _REGEL.match(kaal)
        if gevonden is None:
            continue
        veld = gevonden.group(1).upper()
        if veld in velden:
            raise OngeldigFormulier(f"{veld} staat er meer dan één keer")
        velden[veld] = gevonden.group(2).strip()
    ontbreekt = [veld for veld in VELDEN if veld not in velden]
    if ontbreekt:
        raise OngeldigFormulier("deze velden ontbreken: " + ", ".join(ontbreekt))
    for veld in ("REDEN", "WEERLEGGING"):
        if not velden[veld]:
            raise OngeldigFormulier(f"{veld} is leeg")
        if len(velden[veld]) > MAX_TEKST:
            raise OngeldigFormulier(f"{veld} is langer dan {MAX_TEKST} tekens")
    return Formulier(
        positie=_getal("POSITIE", velden["POSITIE"]),
        zekerheid=_getal("ZEKERHEID", velden["ZEKERHEID"]),
        reden=velden["REDEN"],
        weerlegging=velden["WEERLEGGING"],
    )


def lees_of_niets(antwoord) -> tuple[Formulier | None, str]:
    """Als ``lees``, maar geeft bij een ongeldig antwoord ``None`` met de reden terug."""
    try:
        return lees(antwoord), ""
    except OngeldigFormulier as fout:
        return None, str(fout)
