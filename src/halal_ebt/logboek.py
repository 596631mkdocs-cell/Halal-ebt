"""Het logboek: eerst opschrijven, dan testen, en elke poging telt mee.

Het logboek is één bestand waar alleen iets bij kan. Elke regel bevat de vingerafdruk
van de regel ervoor. Wie achteraf een regel verandert of weghaalt, breekt de ketting, en
``controleer`` laat dat zien. Een voorregistratie is een tekstbestand waarvan de
vingerafdruk in het logboek staat: aanpassen kan alleen met een nieuwe regel in het
logboek, zodat de oude versie zichtbaar blijft. Regeleinden tellen daarbij niet mee,
zodat dezelfde tekst op Windows en op een Mac dezelfde vingerafdruk geeft.

De datum in het logboek komt van de klok van de computer. Het harde bewijs van een
geboortedatum is het moment waarop de regel naar GitHub is gestuurd.

Gebruik vanaf de opdrachtregel::

    python -m halal_ebt.logboek controleer
"""

from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

from .kern import UTC, tijd_naar_tekst, vaste_json, vingerafdruk

_BEGIN = "0" * 64


def _tekstafdruk(pad: Path) -> str:
    """De vingerafdruk van een tekstbestand, los van het soort regeleinde."""
    return vingerafdruk(pad.read_bytes().replace(b"\r\n", b"\n"))


class LogboekFout(RuntimeError):
    pass


class KluisAlOpen(LogboekFout):
    """Deze hypothese is al een keer op de kluisdata getoetst."""


class Logboek:
    def __init__(self, pad: str | Path):
        self.pad = Path(pad)

    # ------------------------------------------------------------------ lezen

    def regels(self) -> list[dict]:
        if not self.pad.exists():
            return []
        with open(self.pad, encoding="utf-8") as bestand:
            return [json.loads(regel) for regel in bestand if regel.strip()]

    def pogingen(self, hypothese: str) -> list[dict]:
        return [r for r in self.regels() if r["soort"] == "poging" and r["inhoud"]["hypothese"] == hypothese]

    def vastgelegd(self, hypothese: str) -> dict[str, dict]:
        """De keuzes die voor deze hypothese zijn vastgelegd. Per onderwerp telt de laatste."""
        return {
            r["inhoud"]["onderwerp"]: r["inhoud"]["keuze"]
            for r in self.regels()
            if r["soort"] == "vastlegging" and r["inhoud"]["hypothese"] == hypothese
        }

    def controleer(self) -> list[str]:
        """Geef een lijst met wat er niet klopt. Een lege lijst betekent: alles in orde."""
        problemen = []
        vorige, vorige_tijd = _BEGIN, ""
        bestanden: dict[str, str] = {}
        for plek, regel in enumerate(self.regels()):
            kern = {sleutel: waarde for sleutel, waarde in regel.items() if sleutel != "hash"}
            if regel.get("nr") != plek + 1:
                problemen.append(f"regel {plek + 1}: het nummer klopt niet")
            if regel.get("vorige") != vorige:
                problemen.append(f"regel {plek + 1}: sluit niet aan op de regel ervoor")
            if regel.get("hash") != vingerafdruk(vaste_json(kern)):
                problemen.append(f"regel {plek + 1}: de inhoud is achteraf veranderd")
            if regel.get("tijd", "") < vorige_tijd:
                problemen.append(f"regel {plek + 1}: de tijd loopt terug")
            vorige, vorige_tijd = regel.get("hash", ""), regel.get("tijd", "")
            if regel.get("soort") in ("hypothese", "wijziging"):
                bestanden[regel["inhoud"]["bestand"]] = regel["inhoud"]["sha256"]
        for naam, verwacht in sorted(bestanden.items()):
            bestand = self.pad.parent / naam
            if not bestand.exists():
                problemen.append(f"{naam}: het bestand ontbreekt")
            elif _tekstafdruk(bestand) != verwacht:
                problemen.append(f"{naam}: de tekst is veranderd zonder nieuwe regel in het logboek")
        return problemen

    # --------------------------------------------------------------- schrijven

    def voeg_toe(self, soort: str, inhoud: dict, tijd: datetime | None = None) -> dict:
        regels = self.regels()
        kern = {
            "nr": len(regels) + 1,
            "tijd": tijd_naar_tekst(tijd or datetime.now(UTC)),
            "soort": soort,
            "inhoud": inhoud,
            "vorige": regels[-1]["hash"] if regels else _BEGIN,
        }
        if regels and kern["tijd"] < regels[-1]["tijd"]:
            raise LogboekFout("een nieuwe regel kan niet vóór de vorige liggen")
        regel = {**kern, "hash": vingerafdruk(vaste_json(kern))}
        self.pad.parent.mkdir(parents=True, exist_ok=True)
        with open(self.pad, "a", encoding="utf-8", newline="\n") as bestand:
            bestand.write(vaste_json(regel).decode("utf-8") + "\n")
        return regel

    def _leg_bestand_vast(self, soort: str, hypothese: str, bestand: str, extra: dict, tijd) -> dict:
        pad = self.pad.parent / bestand
        if not pad.exists():
            raise LogboekFout(f"{bestand} bestaat niet")
        inhoud = {"hypothese": hypothese, "bestand": bestand, "sha256": _tekstafdruk(pad), **extra}
        return self.voeg_toe(soort, inhoud, tijd)

    def registreer_hypothese(
        self, hypothese: str, titel: str, bestand: str, geboortedatum: str, tijd: datetime | None = None
    ) -> dict:
        """Leg een hypothese vast, met de tekst van de voorregistratie.

        ``bestand`` is het pad ten opzichte van de map van het logboek. ``geboortedatum``
        is de dag waarop het idee vastlag: bewijs telt alleen op data van daarna.
        """
        if any(r["soort"] == "hypothese" and r["inhoud"]["hypothese"] == hypothese for r in self.regels()):
            raise LogboekFout(f"{hypothese} staat al in het logboek; gebruik wijzig_hypothese")
        return self._leg_bestand_vast(
            "hypothese", hypothese, bestand, {"titel": titel, "geboortedatum": geboortedatum}, tijd
        )

    def wijzig_hypothese(self, hypothese: str, bestand: str, reden: str, tijd: datetime | None = None) -> dict:
        """Leg een aangepaste voorregistratie vast. De oude vingerafdruk blijft in het logboek staan.

        Dat kan alleen zolang er geen test is aangemeld. Daarna ligt de tekst vast: een
        bijgeschaafd idee is een nieuwe hypothese, met een eigen naam en eigen pogingen.
        """
        if not any(r["soort"] == "hypothese" and r["inhoud"]["hypothese"] == hypothese for r in self.regels()):
            raise LogboekFout(f"{hypothese} staat niet in het logboek")
        if self.pogingen(hypothese):
            raise LogboekFout(
                f"{hypothese} is al getest en ligt daarmee vast; leg een bijgeschaafd idee vast als nieuwe hypothese"
            )
        return self._leg_bestand_vast("wijziging", hypothese, bestand, {"reden": reden}, tijd)

    def leg_vast(self, hypothese: str, onderwerp: str, keuze: dict, tijd: datetime | None = None) -> dict:
        """Leg een keuze vast die vóór de eerste test moet vaststaan, zoals de databron of de kosten.

        Wie een keuze herziet, legt haar opnieuw vast: de oude blijft in het logboek staan.
        Na de eerste aangemelde test kan dat niet meer.
        """
        if not any(r["soort"] == "hypothese" and r["inhoud"]["hypothese"] == hypothese for r in self.regels()):
            raise LogboekFout(f"{hypothese} staat niet in het logboek")
        if self.pogingen(hypothese):
            raise LogboekFout(f"{hypothese} is al getest; een keuze vastleggen kan alleen vóór de eerste test")
        return self.voeg_toe("vastlegging", {"hypothese": hypothese, "onderwerp": onderwerp, "keuze": keuze}, tijd)

    def registreer_poging(
        self,
        hypothese: str,
        variant: dict,
        begin: str,
        eind: str,
        *,
        kluis: bool = False,
        toelichting: str | None = None,
        tijd: datetime | None = None,
    ) -> dict:
        """Meld een test aan vóórdat hij draait. Elke aanmelding telt als poging.

        Een test op de kluisdata mag per hypothese precies één keer. ``toelichting`` is
        voor een poging die uitleg nodig heeft, zoals een herhaling.
        """
        regels = self.regels()
        if not any(r["soort"] == "hypothese" and r["inhoud"]["hypothese"] == hypothese for r in regels):
            raise LogboekFout(f"{hypothese} staat niet in het logboek: eerst opschrijven, dan testen")
        if kluis and any(r["inhoud"].get("kluis") for r in self.pogingen(hypothese)):
            raise KluisAlOpen(f"{hypothese} is al een keer op de kluisdata getoetst")
        inhoud = {"hypothese": hypothese, "variant": variant, "begin": begin, "eind": eind, "kluis": kluis}
        if toelichting:
            inhoud["toelichting"] = toelichting
        return self.voeg_toe("poging", inhoud, tijd)

    def registreer_uitkomst(self, poging: int, uitkomst: dict, tijd: datetime | None = None) -> dict:
        """Leg de uitkomst van een aangemelde poging vast, ook als ze tegenvalt."""
        regels = self.regels()
        if not any(r["nr"] == poging and r["soort"] == "poging" for r in regels):
            raise LogboekFout(f"regel {poging} is geen poging")
        if any(r["soort"] == "uitkomst" and r["inhoud"]["poging"] == poging for r in regels):
            raise LogboekFout(f"poging {poging} heeft al een uitkomst")
        return self.voeg_toe("uitkomst", {"poging": poging, "uitkomst": uitkomst}, tijd)


def _hoofd(argumenten: list[str]) -> int:
    if argumenten[:1] != ["controleer"]:
        print("gebruik: python -m halal_ebt.logboek controleer [pad naar logboek.jsonl]")
        return 2
    pad = Path(argumenten[1]) if len(argumenten) > 1 else Path("logboek/logboek.jsonl")
    logboek = Logboek(pad)
    regels, problemen = logboek.regels(), logboek.controleer()
    if problemen:
        print(f"Het logboek klopt niet ({len(problemen)} problemen):")
        for probleem in problemen:
            print(f"  - {probleem}")
        return 1
    hypothesen = sum(1 for regel in regels if regel["soort"] == "hypothese")
    pogingen = sum(1 for regel in regels if regel["soort"] == "poging")
    print(f"Het logboek klopt: {len(regels)} regels, {hypothesen} hypothesen, {pogingen} pogingen.")
    return 0


if __name__ == "__main__":
    sys.exit(_hoofd(sys.argv[1:]))
