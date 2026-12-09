"""De wereld: bewaart alle data en laat per stap alleen zien wat toen bekend was.

De spelregels van de tijdmachine die hier in code staan:

* Een koers of waarneming wordt pas zichtbaar op het moment dat hij bekend was.
* Een besluit wordt uitgevoerd tegen een koers die ná het besluit tot stand kwam,
  met kosten. Nooit tegen de koers waarop het besluit viel.
* De bewakers toetsen elk besluit. Er wordt nooit meer verkocht dan er is (geen short)
  en nooit meer gekocht dan de kas toelaat (geen hefboom).
* Lessen uit het notitieboek gaan alleen vooruit in de tijd.

De wereld weet niets van strategieën. Ze geeft een zicht (``volgende``) en neemt een
besluit in ontvangst (``verwerk``). Wie de wereld niet krijgt, kan niet vooruitkijken:
daarom draait een strategie in een ander proces, zie ``tijdmachine``.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Iterable

from .bewakers import Oordeel, RisicoBewaker, ShariaBewaker
from .kern import Besluit, Koers, Waarneming, tijd_naar_tekst
from .kosten import GEEN_KOSTEN, Kostenmodel

_STOF = 1e-9  # orders kleiner dan dit deel van het vermogen zijn afrondingsruis


@dataclass(frozen=True)
class Uitvoering:
    """Een order die werkelijk is uitgevoerd."""

    instrument: str
    tijd: datetime  # het moment waarop de uitvoering zichtbaar werd
    besloten_op: datetime
    prijs: float
    stuks: float  # positief is koop, negatief is verkoop
    waarde: float  # stuks maal prijs, in euro
    kosten: float

    def als_dict(self) -> dict:
        return {
            "instrument": self.instrument,
            "tijd": tijd_naar_tekst(self.tijd),
            "besloten_op": tijd_naar_tekst(self.besloten_op),
            "prijs": self.prijs,
            "stuks": self.stuks,
            "waarde": self.waarde,
            "kosten": self.kosten,
        }


@dataclass(frozen=True)
class Stand:
    """De waarde van de rekening op één moment."""

    tijd: datetime
    waarde: float
    belegd: float  # deel van de waarde dat in de markt zit, tussen 0 en 1


class Wereld:
    def __init__(
        self,
        koersen: Iterable[Koers],
        waarnemingen: Iterable[Waarneming] = (),
        *,
        startkapitaal: float = 1000.0,
        kosten: Kostenmodel = GEEN_KOSTEN,
        sharia: ShariaBewaker | None = None,
        risico: RisicoBewaker | None = None,
        uitvoerprijs: str = "open",
        begin: datetime | None = None,
        eind: datetime | None = None,
        notities: Iterable[dict] = (),
        min_orderwaarde: float = 0.0,
    ):
        """
        ``uitvoerprijs`` is ``"open"`` (de opening van de eerstvolgende koersperiode die
        na het besluit begint) of ``"slot"`` (het slot van de eerstvolgende koersperiode
        die na het besluit eindigt). ``begin`` en ``eind`` begrenzen de speelperiode;
        koersen van vóór ``begin`` zijn bij de eerste stap zichtbaar als voorgeschiedenis.
        """
        if uitvoerprijs not in ("open", "slot"):
            raise ValueError("uitvoerprijs is 'open' of 'slot'")
        if startkapitaal <= 0:
            raise ValueError("het startkapitaal moet positief zijn")

        per_instrument: dict[str, list[Koers]] = {}
        for koers in koersen:
            per_instrument.setdefault(koers.instrument, []).append(koers)
        if not per_instrument:
            raise ValueError("een wereld zonder koersen bestaat niet")
        for instrument, rij in per_instrument.items():
            rij.sort(key=lambda koers: koers.tijd)
            for vorige, deze in zip(rij, rij[1:]):
                if not vorige.tijd < deze.tijd:
                    raise ValueError(f"twee koersen van {instrument} op {deze.tijd}")
                if deze.opent is not None and deze.opent < vorige.tijd:
                    raise ValueError(f"koersen van {instrument} overlappen bij {deze.tijd}")
            if uitvoerprijs == "open" and any(k.open is None or k.opent is None for k in rij):
                raise ValueError(
                    f"uitvoeren tegen de opening kan alleen als elke koers van {instrument} "
                    "een opening met tijdstip heeft"
                )

        self._koersen = per_instrument
        self._waarnemingen = sorted(waarnemingen, key=lambda w: (w.bekend_op, w.reeks, w.periode))
        momenten = {koers.tijd for rij in per_instrument.values() for koers in rij}
        momenten |= {waarneming.bekend_op for waarneming in self._waarnemingen}
        self._klok = sorted(
            moment
            for moment in momenten
            if (begin is None or moment >= begin) and (eind is None or moment <= eind)
        )
        if not self._klok:
            raise ValueError("geen enkel moment binnen de gevraagde periode")

        self.kosten = kosten
        self.sharia = sharia if sharia is not None else ShariaBewaker()
        self.risico = risico
        self.uitvoerprijs = uitvoerprijs
        self.startkapitaal = float(startkapitaal)
        self.min_orderwaarde = float(min_orderwaarde)
        self._notities = sorted(notities, key=lambda notitie: notitie["tijd"])

        self._stap = -1
        self._nu: datetime | None = None
        self._vorige_tijd: datetime | None = None
        self._wacht_op_besluit = False
        self._wijzer = {instrument: 0 for instrument in per_instrument}
        self._waarnemingwijzer = 0
        self._kas = float(startkapitaal)
        self._stuks: dict[str, float] = {}
        self._slot: dict[str, float] = {}
        self._wens: dict[str, tuple[float, datetime]] = {}
        self._koersen_sinds_transactie: dict[str, int] = {}
        self._koersen_sinds_verkoop: dict[str, int] | None = None  # per instrument, sinds de laatste verkoop
        self._laatste_oordeel: dict | None = None

        self.uitvoeringen: list[Uitvoering] = []
        self.verloop: list[Stand] = []
        self.meldingen: list[dict] = []
        self.nieuwe_notities: list[dict] = []

    # ------------------------------------------------------------------ kijken

    @property
    def instrumenten(self) -> list[str]:
        return sorted(self._koersen)

    @property
    def nu(self) -> datetime | None:
        """Het moment van de stap die nu loopt, of ``None`` vóór de eerste stap."""
        return self._nu

    @property
    def volgend_moment(self) -> datetime | None:
        """Het moment van de eerstvolgende stap, of ``None`` als de periode is afgelopen.

        Dat is alleen de klok, geen koers. Wie een paar werelden door elkaar laat lopen,
        kiest hiermee welke aan de beurt is.
        """
        plek = self._stap + 1
        return self._klok[plek] if plek < len(self._klok) else None

    def volgende(self) -> dict | None:
        """Zet de klok één stap verder en geef terug wat er nu nieuw te zien is.

        Geeft ``None`` als de periode is afgelopen.
        """
        if self._wacht_op_besluit:
            raise RuntimeError("verwerk eerst het besluit van de vorige stap")
        self._stap += 1
        if self._stap >= len(self._klok):
            return None
        nu = self._klok[self._stap]

        self._reken_beheerkosten(nu)

        nieuw: dict[str, list[Koers]] = {}
        for instrument in sorted(self._koersen):
            rij = self._koersen[instrument]
            van = tot = self._wijzer[instrument]
            while tot < len(rij) and rij[tot].tijd <= nu:
                tot += 1
            if tot > van:
                nieuw[instrument] = rij[van:tot]
                self._wijzer[instrument] = tot

        gedaan, gemeld = self._voer_uit_wat_klaarstaat(nieuw, nu) if self._stap > 0 else ([], [])

        for instrument, rij in nieuw.items():
            self._slot[instrument] = rij[-1].slot
        belegd = sum(stuks * self._slot[instrument] for instrument, stuks in self._stuks.items())
        waarde = self._kas + belegd
        self.verloop.append(Stand(nu, waarde, belegd / waarde if waarde > 0 else 0.0))

        nieuwe_waarnemingen = []
        while (
            self._waarnemingwijzer < len(self._waarnemingen)
            and self._waarnemingen[self._waarnemingwijzer].bekend_op <= nu
        ):
            nieuwe_waarnemingen.append(self._waarnemingen[self._waarnemingwijzer])
            self._waarnemingwijzer += 1

        zicht = {
            "nu": tijd_naar_tekst(nu),
            "koersen": {i: [koers.als_dict() for koers in rij] for i, rij in nieuw.items()},
            "waarnemingen": [waarneming.als_dict() for waarneming in nieuwe_waarnemingen],
            "rekening": {
                "kas": self._kas,
                "stuks": {i: stuks for i, stuks in sorted(self._stuks.items()) if stuks},
                "waarde": waarde,
            },
            "uitvoeringen": [uitvoering.als_dict() for uitvoering in gedaan],
            "meldingen": gemeld,
            "oordeel": self._laatste_oordeel,
        }
        if self._stap == 0:
            # Lessen gaan alleen vooruit in de tijd: wat later is geschreven, blijft buiten beeld.
            grens = tijd_naar_tekst(nu)
            zicht["notities"] = [notitie for notitie in self._notities if notitie["tijd"] <= grens]

        self._nu = nu
        self._vorige_tijd = nu
        self._wacht_op_besluit = True
        return zicht

    # --------------------------------------------------------------- besluiten

    def verwerk(self, besluit: Besluit) -> dict:
        """Toets een besluit en zet het klaar voor uitvoering tegen de volgende koers."""
        if not self._wacht_op_besluit:
            raise RuntimeError("er is geen stap die op een besluit wacht")
        self._wacht_op_besluit = False

        if besluit.notitie:
            self.nieuwe_notities.append({"tijd": tijd_naar_tekst(self._nu), "tekst": besluit.notitie})
        if besluit.doel is None:
            self._laatste_oordeel = None
            return Oordeel(True, "niets te doen").als_dict()

        oordeel = Oordeel(True)
        for bewaker in (self.sharia, self.risico):
            if bewaker is None:
                continue
            oordeel = bewaker.toets_besluit(besluit.doel, set(self._koersen))
            if not oordeel.akkoord:
                break
        if oordeel.akkoord:
            for instrument, gewicht in besluit.doel.items():
                self._wens[instrument] = (float(gewicht), self._nu)
        self._laatste_oordeel = oordeel.als_dict()
        return self._laatste_oordeel

    # ----------------------------------------------------------------- binnenwerk

    def _reken_beheerkosten(self, nu: datetime) -> None:
        """Lopende kosten gaan van de positie af, zoals bij een ETC het goud per stuk slinkt."""
        if self._vorige_tijd is None or not self.kosten.beheer_per_jaar:
            return
        dagen = (nu - self._vorige_tijd).total_seconds() / 86400.0
        factor = max(0.0, 1.0 - self.kosten.beheer_per_jaar * dagen / 365.0)
        for instrument in self._stuks:
            self._stuks[instrument] *= factor

    def _opbrengst_is_binnen(self, instrument: str) -> bool:
        """Mag er gekocht worden, gezien de laatste verkoop op de rekening?

        Telt alleen als de bewaker op de opbrengst wacht. Een koop in dezelfde stap als
        een verkoop wacht dan ook: de verkoop gaat voor, en zijn opbrengst is er nog niet.
        """
        if self._koersen_sinds_verkoop is None:
            return True
        return self.sharia.mag_handelen(self._koersen_sinds_verkoop[instrument])

    def _voer_uit_wat_klaarstaat(self, nieuw: dict[str, list[Koers]], nu: datetime):
        klaar = []
        for instrument, rij in nieuw.items():
            koers = rij[-1]
            if instrument in self._koersen_sinds_transactie:
                self._koersen_sinds_transactie[instrument] += len(rij)
            if self._koersen_sinds_verkoop is not None:
                self._koersen_sinds_verkoop[instrument] += len(rij)
            wens = self._wens.get(instrument)
            if wens is None:
                continue
            gewicht, besloten_op = wens
            if self.uitvoerprijs == "open":
                if koers.opent < besloten_op:
                    continue  # deze periode liep al toen het besluit viel: wachten op de volgende
                prijs = koers.open
            else:
                prijs = koers.slot
            if not self.sharia.mag_handelen(self._koersen_sinds_transactie.get(instrument)):
                continue  # de vorige transactie is nog niet afgewikkeld
            klaar.append((instrument, prijs, gewicht, besloten_op))
        if not klaar:
            return [], []

        prijzen = dict(self._slot)
        for instrument, prijs, _, _ in klaar:
            prijzen[instrument] = prijs
        vermogen = self._kas + sum(stuks * prijzen[i] for i, stuks in self._stuks.items())
        drempel = max(self.min_orderwaarde, _STOF * vermogen)

        opdrachten = []
        for instrument, prijs, gewicht, besloten_op in klaar:
            bezit = self._stuks.get(instrument, 0.0) * prijs
            opdrachten.append((gewicht * vermogen - bezit, instrument, prijs, gewicht, besloten_op))
        opdrachten.sort(key=lambda opdracht: (opdracht[0], opdracht[1]))  # eerst verkopen, dan kopen

        gedaan, gemeld = [], []
        for verschil, instrument, prijs, gewicht, besloten_op in opdrachten:
            bezit = self._stuks.get(instrument, 0.0) * prijs
            if verschil < 0:
                waarde = min(-verschil, bezit)  # nooit meer verkopen dan er is
                if waarde <= drempel:
                    del self._wens[instrument]
                    continue
                kosten = self.kosten.orderkosten(waarde)
                if self._kas + waarde - kosten < 0:
                    del self._wens[instrument]
                    gemeld.append(
                        {"instrument": instrument, "tekst": "verkoop overgeslagen: kosten hoger dan opbrengst"}
                    )
                    continue
                stuks = -waarde / prijs
                self._kas += waarde - kosten
                rest = 0.0 if gewicht == 0 else self._stuks[instrument] + stuks
                self._stuks[instrument] = rest
                waarde = -waarde
            else:
                if verschil <= drempel:
                    del self._wens[instrument]
                    continue
                if not self._opbrengst_is_binnen(instrument):
                    continue  # de laatste verkoop is nog niet afgewikkeld: de wens blijft staan
                ruimte = (self._kas - self.kosten.vast_per_order) / (1.0 + self.kosten.per_kant())
                waarde = min(verschil, ruimte)  # nooit meer kopen dan de kas toelaat
                if waarde <= drempel:
                    continue  # geen kas: de wens blijft staan tot er geld is
                kosten = self.kosten.orderkosten(waarde)
                stuks = waarde / prijs
                self._kas -= waarde + kosten
                if self._kas < 0:  # afrondingsruis van de deling hierboven
                    self._kas = 0.0
                self._stuks[instrument] = self._stuks.get(instrument, 0.0) + stuks
            del self._wens[instrument]
            self._koersen_sinds_transactie[instrument] = 0
            if stuks < 0 and self.sharia.opbrengst_afwachten:
                self._koersen_sinds_verkoop = {naam: 0 for naam in self._koersen}
            uitvoering = Uitvoering(instrument, nu, besloten_op, prijs, stuks, waarde, kosten)
            self.uitvoeringen.append(uitvoering)
            gedaan.append(uitvoering)
        self.meldingen.extend({"tijd": tijd_naar_tekst(nu), **melding} for melding in gemeld)
        return gedaan, gemeld
