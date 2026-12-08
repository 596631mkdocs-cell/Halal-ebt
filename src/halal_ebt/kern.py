"""Bouwstenen die overal terugkomen: tijd, koersen, waarnemingen, besluiten en vaste JSON.

Alles wat tussen de wereld (die de toekomst bewaart) en een strategie heen en weer gaat,
is gewone JSON. Daardoor kunnen we elk dossier letter voor letter vergelijken.
"""

from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from datetime import datetime, timezone

UTC = timezone.utc
_TIJDVORM = "%Y-%m-%dT%H:%M:%SZ"


def tijd_naar_tekst(tijd: datetime) -> str:
    """Schrijf een tijd altijd op dezelfde manier: UTC, tot op de seconde."""
    if tijd.tzinfo is None:
        raise ValueError("een tijd zonder tijdzone is niet toegestaan")
    return tijd.astimezone(UTC).strftime(_TIJDVORM)


def tekst_naar_tijd(tekst: str) -> datetime:
    return datetime.strptime(tekst, _TIJDVORM).replace(tzinfo=UTC)


def vaste_json(inhoud) -> bytes:
    """Dezelfde inhoud geeft altijd dezelfde bytes: gesorteerde sleutels, geen witruimte."""
    return json.dumps(
        inhoud, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode("utf-8")


def vingerafdruk(*delen: bytes) -> str:
    """SHA-256 over de delen achter elkaar."""
    som = hashlib.sha256()
    for deel in delen:
        som.update(deel)
    return som.hexdigest()


PAARTEKEN = "/"


def leden(instrument: str) -> tuple[str, ...]:
    """De instrumenten achter één naam: een paar schrijf je als ``"eerste/tweede"``, de rest is zichzelf.

    Een regel die tussen twee instrumenten wisselt, speelt op een paar. Weigert een naam
    die geen instrument is en ook geen paar van twee verschillende instrumenten.
    """
    delen = tuple(instrument.split(PAARTEKEN))
    if len(delen) > 2 or len(set(delen)) != len(delen) or any(not deel or deel != deel.strip() for deel in delen):
        raise ValueError(
            f"{instrument!r} is geen instrument en geen paar: een paar is 'eerste{PAARTEKEN}tweede', met twee "
            "verschillende instrumenten"
        )
    return delen


def _is_getal(waarde) -> bool:
    return isinstance(waarde, (int, float)) and not isinstance(waarde, bool) and math.isfinite(waarde)


@dataclass(frozen=True)
class Koers:
    """Eén afgesloten koersperiode van één instrument.

    ``tijd`` is het slot van de periode. Dat is het moment waarop deze koers bekend is,
    en dus het vroegste moment waarop een strategie hem mag zien. ``opent`` is het moment
    waarop de openingskoers tot stand komt.
    """

    instrument: str
    tijd: datetime
    slot: float
    open: float | None = None
    opent: datetime | None = None
    hoog: float | None = None
    laag: float | None = None

    def __post_init__(self):
        if self.tijd.tzinfo is None:
            raise ValueError("een koers heeft een tijd met tijdzone nodig")
        for naam in ("slot", "open", "hoog", "laag"):
            waarde = getattr(self, naam)
            if naam == "slot" or waarde is not None:
                if not _is_getal(waarde) or waarde <= 0:
                    raise ValueError(f"{naam} moet een positief getal zijn, kreeg {waarde!r}")
        if self.opent is not None and not self.opent < self.tijd:
            raise ValueError("de opening moet vóór het slot liggen")

    def als_dict(self) -> dict:
        """Wat een strategie van deze koers te zien krijgt."""
        zichtbaar = {"tijd": tijd_naar_tekst(self.tijd), "slot": self.slot}
        for naam in ("open", "hoog", "laag"):
            waarde = getattr(self, naam)
            if waarde is not None:
                zichtbaar[naam] = waarde
        return zichtbaar


@dataclass(frozen=True)
class Waarneming:
    """Eén gepubliceerde waarde van een reeks, zoals een rentestand of een zoekvolume.

    ``bekend_op`` is het moment van publicatie. Een herziening is een nieuwe waarneming
    over dezelfde ``periode`` met een latere ``bekend_op``. Zo blijft bewaard wat op elke
    dag werkelijk bekend was.
    """

    reeks: str
    periode: str
    waarde: float
    bekend_op: datetime

    def __post_init__(self):
        if self.bekend_op.tzinfo is None:
            raise ValueError("een waarneming heeft een tijd met tijdzone nodig")
        if not _is_getal(self.waarde):
            raise ValueError(f"de waarde moet een getal zijn, kreeg {self.waarde!r}")

    def als_dict(self) -> dict:
        return {
            "reeks": self.reeks,
            "periode": self.periode,
            "waarde": self.waarde,
            "bekend_op": tijd_naar_tekst(self.bekend_op),
        }


MAX_HERHALINGEN = 20


@dataclass(frozen=True)
class Vraag:
    """Wat een strategie aan een taalmodel wil voorleggen. Meer dan vragen kan ze niet.

    Een strategie draait in een proces zonder netwerk. In plaats van een besluit mag ze
    een vraag teruggeven. De tijdmachine laat die buiten dat proces beantwoorden en geeft
    de antwoorden terug; daarna volgt het besluit. Zo komt het model nooit bij de data
    en de strategie nooit bij het netwerk.

    ``herhalingen`` is het aantal keren dat dezelfde vraag los van elkaar gesteld wordt.
    """

    opdracht: str
    dossier: str
    herhalingen: int = 1

    def __post_init__(self):
        if not isinstance(self.opdracht, str) or not isinstance(self.dossier, str):
            raise ValueError("de opdracht en het dossier van een vraag zijn tekst")
        if not self.dossier:
            raise ValueError("een vraag zonder dossier bestaat niet")
        aantal = self.herhalingen
        if not isinstance(aantal, int) or isinstance(aantal, bool) or not 1 <= aantal <= MAX_HERHALINGEN:
            raise ValueError(f"herhalingen ligt tussen 1 en {MAX_HERHALINGEN}, kreeg {aantal!r}")

    def als_dict(self) -> dict:
        return {"opdracht": self.opdracht, "dossier": self.dossier, "herhalingen": self.herhalingen}

    @staticmethod
    def uit_dict(ruw) -> "Vraag":
        """Lees een vraag die van buiten komt en weiger alles wat niet klopt."""
        if not isinstance(ruw, dict):
            raise ValueError("een vraag moet een object zijn")
        if set(ruw) != {"opdracht", "dossier", "herhalingen"}:
            raise ValueError(f"een vraag heeft precies de velden opdracht, dossier en herhalingen, kreeg {sorted(ruw)}")
        return Vraag(ruw["opdracht"], ruw["dossier"], ruw["herhalingen"])

    def afdruk(self) -> str:
        """De vingerafdruk van opdracht en dossier samen: gelijk voor elke herhaling."""
        return vingerafdruk(vaste_json({"opdracht": self.opdracht, "dossier": self.dossier}))


@dataclass(frozen=True)
class Besluit:
    """Wat een strategie voorstelt. Meer dan voorstellen kan ze niet.

    ``doel`` is het gewenste deel van het vermogen per instrument, tussen 0 en 1.
    ``None`` betekent: niets veranderen. De overige velden zijn het besluitformulier van
    de handelaar op gevoel; vaste regels vullen alleen ``reden``.
    """

    doel: dict[str, float] | None = None
    reden: str = ""
    zekerheid: float | None = None
    weerlegging: str = ""
    notitie: str = ""

    def als_dict(self) -> dict:
        return {
            "doel": None if self.doel is None else {k: float(v) for k, v in sorted(self.doel.items())},
            "reden": self.reden,
            "zekerheid": self.zekerheid,
            "weerlegging": self.weerlegging,
            "notitie": self.notitie,
        }

    @staticmethod
    def uit_dict(ruw) -> "Besluit":
        """Lees een besluit dat van buiten komt en weiger alles wat niet klopt."""
        if not isinstance(ruw, dict):
            raise ValueError("een besluit moet een object zijn")
        onbekend = set(ruw) - {"doel", "reden", "zekerheid", "weerlegging", "notitie"}
        if onbekend:
            raise ValueError(f"onbekende velden in het besluit: {sorted(onbekend)}")
        doel = ruw.get("doel")
        if doel is not None:
            if not isinstance(doel, dict):
                raise ValueError("doel moet een object zijn van instrument naar gewicht")
            for instrument, gewicht in doel.items():
                if not isinstance(instrument, str) or not _is_getal(gewicht):
                    raise ValueError(f"ongeldig doel voor {instrument!r}: {gewicht!r}")
            doel = {instrument: float(gewicht) for instrument, gewicht in doel.items()}
        zekerheid = ruw.get("zekerheid")
        if zekerheid is not None:
            if not _is_getal(zekerheid) or not 0.0 <= zekerheid <= 1.0:
                raise ValueError(f"zekerheid moet tussen 0 en 1 liggen, kreeg {zekerheid!r}")
            zekerheid = float(zekerheid)
        teksten = {}
        for naam in ("reden", "weerlegging", "notitie"):
            waarde = ruw.get(naam, "")
            if not isinstance(waarde, str):
                raise ValueError(f"{naam} moet tekst zijn")
            teksten[naam] = waarde
        return Besluit(doel=doel, zekerheid=zekerheid, **teksten)
