"""Hulpmiddelen voor de tests van live: koersen van vóór live, verzonnen bronnen en een klok die je zelf zet."""

from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime, timedelta

from duelhulp import nep, vier_markten
from halal_ebt.gevoel import bronnen, live
from halal_ebt.gevoel.deelnemers import A1
from halal_ebt.gevoel.markten import Markt, dag_van
from halal_ebt.gevoel.model import Antwoord
from halal_ebt.gevoel.kostenteller import Verbruik
from halal_ebt.kern import UTC

KNIP = date(2021, 11, 30)  # de laatste dag van de koersen van vóór live; 1 december 2021 is een woensdag
FORMULIER = "POSITIE: {positie}\nZEKERHEID: 60\nREDEN: Zo zie ik het.\nWEERLEGGING: Een lager slot."


def moment(dag: int, uur: int = 0, minuut: int = 7, maand: int = 12, jaar: int = 2021) -> datetime:
    """Een moment in december 2021 (UTC). Zeven over twaalf is de run van de munten, tien over negen die van de metalen."""
    return datetime(jaar, maand, dag, uur, minuut, tzinfo=UTC)


class Klok:
    """Een klok die je zelf zet. Bij elke blik staat ze één seconde verder, zoals een echte run tijd kost."""

    def __init__(self, tijd: datetime):
        self.tijd = tijd

    def zet(self, tijd: datetime) -> None:
        self.tijd = tijd

    def __call__(self) -> datetime:
        nu = self.tijd
        self.tijd += timedelta(seconds=1)
        return nu


def vooraf(markten: list[Markt] | None = None, knip: date = KNIP) -> list[Markt]:
    """De vier verzonnen markten met alleen de koersen tot en met ``knip``: wat vóór live is vastgelegd."""
    markten = vier_markten() if markten is None else markten
    return [replace(markt, koersen=tuple(koers for koers in markt.koersen if dag_van(koers) <= knip)) for markt in markten]


class NepBronnen:
    """Kraken en de oefenrekening op verzonnen koersen. Ze geven alleen wat op het moment van de klok kan bestaan."""

    def __init__(self, klok: Klok, markten: list[Markt] | None = None):
        self.vol = {markt.naam: markt.koersen for markt in (vier_markten() if markten is None else markten)}
        self.klok = klok
        self.stuk: set[str] = set()  # de markten waarvan de bron nu niet werkt
        self.zonder_nu: set[str] = set()  # de markten waarvan alleen de koers van nu niet te krijgen is
        self.anders: dict[str, float] = {}  # per markt een factor op de koers van nu, voor een meetfout
        self.gevraagd: list[tuple] = []

    def kaarsen(self, markt: str):
        self.gevraagd.append(("kaarsen", markt))
        if markt in self.stuk:
            raise bronnen.BronFout("de bron was niet te bereiken (nep)", opnieuw=True)
        nu = self.klok()
        return [koers for koers in self.vol[markt] if koers.tijd <= nu][-720:]

    def prijs(self, markt: str, tijd: datetime) -> float | None:
        """De koers van dit moment: tussen de opening en het slot van de koers die dan loopt."""
        for koers in self.vol[markt]:
            if koers.opent <= tijd < koers.tijd:
                deel = (tijd - koers.opent) / (koers.tijd - koers.opent)
                return (koers.open + deel * (koers.slot - koers.open)) * self.anders.get(markt, 1.0)
        return None

    def nu(self, markten):
        self.gevraagd.append(("nu", tuple(markten)))
        tijd = self.klok()
        prijzen, problemen, bron = {}, {}, {}
        for markt in markten:
            prijs = None if markt in self.stuk | self.zonder_nu else self.prijs(markt, tijd)
            if prijs is None:
                problemen[markt] = "de bron was niet te bereiken (nep)"
            else:
                prijzen[markt], bron[markt] = prijs, f"nep:{markt}"
        return bronnen.Meting(tijd, prijzen, problemen, bron)


class Telmodel:
    """Een nepmodel dat bijhoudt hoe vaak het echt gevraagd is, en dat je kunt laten haperen of afbreken."""

    def __init__(self, deelnemer=A1, antwoord=None):
        self._nep = nep(deelnemer) if antwoord is None else None
        self._antwoord = antwoord
        self.naam = deelnemer.model
        self.gesteld = 0
        self.storing = False  # elke herhaling krijgt geen antwoord van de API
        self.breek_af: type[BaseException] | None = None  # de run valt om terwijl de vraag bij het model ligt

    def prompt_tokens(self, vraag):
        from halal_ebt.gevoel.model import bovengrens_tokens

        return bovengrens_tokens(vraag)

    def stel(self, vraag, max_uitvoer):
        self.gesteld += 1
        if self.breek_af is not None:
            raise self.breek_af("de stroom valt uit")
        if self.storing:
            return [Antwoord(None, Verbruik(), "geen antwoord: APIConnectionError") for _ in range(vraag.herhalingen)]
        if self._antwoord is not None:
            prompt = (len(vraag.opdracht) + len(vraag.dossier)) // 3
            return [
                Antwoord(self._antwoord(vraag, nummer), Verbruik(cache_gelezen=prompt, uitvoer=300))
                for nummer in range(vraag.herhalingen)
            ]
        return self._nep.stel(vraag, max_uitvoer)


class Stroomuitval(BaseException):
    """De run valt hard om: geen gewone fout, dus niets ruimt nog iets op."""


class Opstelling:
    """Een map met de staat van live, de bronnen, de klok en per deelnemer één model. ``run`` draait de dagelijkse run."""

    def __init__(self, staat, deelnemers=(A1,), *, antwoord=None, apart_proces: bool = False):
        self.staat = staat
        self.klok = Klok(moment(2))
        self.bronnen = NepBronnen(self.klok)
        self.markten = vooraf()
        self.deelnemers = list(deelnemers)
        self.modellen = {deelnemer.naam: Telmodel(deelnemer, antwoord) for deelnemer in self.deelnemers}
        self.gemaakt = 0  # zo vaak is een model aangemaakt: alleen als er echt iets gevraagd wordt
        self.apart_proces = apart_proces
        self.einde: dict = {}
        self.begin: dict = {}  # per deelnemer de aangemelde eerste live dag: daarvóór wordt er niets gevraagd
        self.naspelen_uit: dict = {}

    def maak_model(self, deelnemer):
        self.gemaakt += 1
        return self.modellen[deelnemer.naam]

    def run(self, tijd: datetime, deelnemers=None) -> tuple[int, str]:
        self.klok.zet(tijd)
        return live.draai(
            self.markten,
            self.deelnemers if deelnemers is None else deelnemers,
            self.staat,
            bronnen=self.bronnen,
            maak_model=self.maak_model,
            naspelen_uit=self.naspelen_uit,
            einde=self.einde,
            begin=self.begin,
            klok=self.klok,
            apart_proces=self.apart_proces,
        )

    def dagen(self, eerste: int, laatste: int, *, sla_over=()) -> list[tuple[int, str]]:
        """Draai van dag ``eerste`` tot en met ``laatste`` van december elke dag twee runs: 00:07 en 09:10 UTC.

        ``sla_over`` zijn de runs die niet draaien, als paren (dag, uur).
        """
        uitkomsten = []
        for dag in range(eerste, laatste + 1):
            for uur, minuut in ((0, 7), (9, 10)):
                if (dag, uur) not in sla_over:
                    uitkomsten.append(self.run(moment(dag, uur, minuut)))
        return uitkomsten

    def regels(self, bestand: str) -> list[dict]:
        import json

        pad = self.staat / bestand
        if not pad.exists():
            return []
        return [json.loads(regel) for regel in pad.read_text(encoding="utf-8").splitlines() if regel.strip()]
