"""De test van de test: bewijzen dat de testopstelling zelf deugt.

Voordat we een uitkomst op echte data geloven, moet de opstelling vijf dingen laten zien
op kunstmatige data waarvan we het antwoord kennen:

1. De klok zit dicht: de husseltest slaagt voor de regels van spoor B.
2. De husseltest vindt lekken die we er expres in stoppen.
3. Een strategie die zelf probeert te ontsnappen, strandt op de struikeldraad.
4. Willekeurige signalen vinden niets.
5. Een ingebouwd patroon wordt teruggevonden, en zonder patroon blijft het stil.

Draaien::

    python -m halal_ebt.zelftest
"""

from __future__ import annotations

import statistics
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

from .bewakers import ShariaBewaker
from .husseltest import husseltest
from .kosten import CRYPTO_LIMIETORDERS_VOORLOPIG, ETC_NA_AFWIKKELING_VOORLOPIG
from .kunstdata import met_gaten, reeks_met_herzieningen, toevalspad, trendpad, weekmomentumpad
from .maatstaven import vergelijk
from .proeflekken import LEKKEN, ZONDER_LEK
from .tijdmachine import StrategieFout, speel
from .wereld import Wereld

H1 = "halal_ebt.regels.h1_trend:TrendPerMaand"
C1 = "halal_ebt.regels.c1_weekmomentum:WeekMomentum"
VASTHOUDEN = "halal_ebt.regels.tegenstanders:Vasthouden"
WILLEKEURIG = "halal_ebt.regels.tegenstanders:Willekeurig"


@dataclass
class Deel:
    titel: str
    geslaagd: bool = True
    regels: list[str] = field(default_factory=list)

    def meld(self, naam: str, goed: bool, tekst: str) -> None:
        self.geslaagd = self.geslaagd and goed
        self.regels.append(f"   {naam:<28} {'goed' if goed else 'FOUT'}: {tekst}")


def toets_klok(grenzen: int = 8) -> Deel:
    """De husseltest op de twee regels van spoor B, elk in een apart proces."""
    deel = Deel("1. De klok zit dicht: de husseltest op de regels van spoor B")

    koersen = toevalspad(780, 11)
    uitslag = husseltest(
        lambda k, w: Wereld(k, w, kosten=ETC_NA_AFWIKKELING_VOORLOPIG, sharia=ShariaBewaker(afwikkel_koersen=2)),
        koersen,
        strategie=H1,
        instellingen={"instrument": "KUNST"},
        grenzen=grenzen,
    )
    deel.meld(
        "H1 trend per maand",
        uitslag.geslaagd,
        f"{uitslag.getoetst} keer de toekomst verhaspeld, {len(uitslag.afwijkingen)} afwijkingen",
    )

    koersen = toevalspad(210, 12, zeven_dagen=True, beweging=0.03)
    uitslag = husseltest(
        lambda k, w: Wereld(k, w, kosten=CRYPTO_LIMIETORDERS_VOORLOPIG),
        koersen,
        strategie=C1,
        instellingen={"instrument": "KUNST"},
        grenzen=grenzen,
    )
    deel.meld(
        "C1 momentum per week",
        uitslag.geslaagd,
        f"{uitslag.getoetst} keer de toekomst verhaspeld, {len(uitslag.afwijkingen)} afwijkingen",
    )
    return deel


def toets_lekken(koersen_aantal: int = 120) -> Deel:
    """Stop er expres lekken in en kijk of de husseltest ze vindt, met elk moment als grens."""
    deel = Deel("2. Ingebouwde lekken: vindt de husseltest ze?")
    koersen = met_gaten(toevalspad(koersen_aantal, 21), 22)
    cijfers = reeks_met_herzieningen(koersen, 23)

    gemist_door_een_proef = []
    een_proef_mist = 0
    for lek in LEKKEN + (ZONDER_LEK,):
        uitslag = husseltest(
            lambda k, w, lek=lek: Wereld(*lek.bereid_voor(k, w), uitvoerprijs=lek.uitvoerprijs),
            koersen,
            cijfers,
            strategie=VASTHOUDEN,
            instellingen={"instrument": "KUNST"},
            grenzen="alle",
            apart_proces=False,
        )
        if lek is ZONDER_LEK:
            deel.meld("zonder lek", uitslag.geslaagd, f"{uitslag.getoetst} verstoringen, geen afwijking, zoals het hoort")
            continue
        deel.meld(
            lek.naam,
            not uitslag.geslaagd,
            f"gevonden, {uitslag.geraakt} van de {uitslag.getoetst} verstoringen sloegen aan",
        )
        gemist_door_een_proef.append(1.0 - uitslag.geraakt / uitslag.getoetst)
        midden = uitslag.grenzen[len(uitslag.grenzen) // 2]
        if not any(a.grens == midden and a.soort == "ruis" for a in uitslag.afwijkingen):
            een_proef_mist += 1
    deel.regels.append(
        f"   Eén proef halverwege met ruis had {een_proef_mist} van de {len(LEKKEN)} lekken gemist. "
        f"Een willekeurige enkele proef mist er gemiddeld {statistics.fmean(gemist_door_een_proef):.0%}."
    )
    return deel


def toets_struikeldraad() -> Deel:
    """Een strategie die zelf naar de data of naar buiten grijpt, moet de run laten stoppen."""
    deel = Deel("3. De struikeldraad: een strategie die probeert te ontsnappen")
    koersen = toevalspad(5, 1)
    with tempfile.TemporaryDirectory() as map_:
        bestand = Path(map_) / "koersen.csv"
        bestand.write_text("de toekomst\n", encoding="utf-8")
        pogingen = (
            ("databestand openen", "halal_ebt.proeflekken:LeestDatabestand", {"pad": str(bestand)}),
            ("het netwerk op", "halal_ebt.proeflekken:BeltNaarBuiten", {}),
        )
        for naam, strategie, instellingen in pogingen:
            try:
                speel(Wereld(koersen), strategie, instellingen, verboden_paden=[map_])
            except StrategieFout as fout:
                deel.meld(naam, "verboden tijdens een replay" in str(fout), "tegengehouden, de run is gestopt")
            else:
                deel.meld(naam, False, "niet tegengehouden")
    return deel


def toets_willekeur(paden: int = 40, per_pad: int = 5) -> Deel:
    """Willekeurige signalen op reeksen zonder patroon mogen niets vinden."""
    deel = Deel("4. Willekeurige signalen mogen niets vinden")
    boven, onder, alle = 0, 0, []
    for pad in range(paden):
        koersen = toevalspad(500, 1000 + pad)
        vasthouden = speel(
            Wereld(koersen, kosten=ETC_NA_AFWIKKELING_VOORLOPIG), VASTHOUDEN, {"instrument": "KUNST"}, apart_proces=False
        )
        for nummer in range(per_pad):
            handelaar = speel(
                Wereld(koersen, kosten=ETC_NA_AFWIKKELING_VOORLOPIG),
                WILLEKEURIG,
                {"instrument": "KUNST", "zaad": pad * 100 + nummer},
                apart_proces=False,
            )
            t = vergelijk(handelaar, vasthouden).t
            alle.append(t)
            boven += t > 2
            onder += t < -2
    aantal = paden * per_pad
    # Bij puur toeval verwacht je ongeveer 2,3 procent boven de grens. We laten ruim de dubbele marge toe.
    grens = max(3, round(0.06 * aantal))
    deel.meld(
        "willekeurige handelaren",
        boven <= grens,
        f"{boven} van de {aantal} verslaan vasthouden met meer dan twee standaardfouten "
        f"(bij toeval ongeveer {0.023 * aantal:.0f}), {onder} doen het zoveel slechter",
    )
    return deel


def _t_tegen_vasthouden(koersen, strategie, kosten) -> float:
    regel = speel(Wereld(koersen, kosten=kosten), strategie, {"instrument": "KUNST"}, apart_proces=False)
    vasthouden = speel(Wereld(koersen, kosten=kosten), VASTHOUDEN, {"instrument": "KUNST"}, apart_proces=False)
    return vergelijk(regel, vasthouden).t


def toets_patroon(controles: int = 20) -> Deel:
    """Een ingebouwd patroon moet worden teruggevonden; zonder patroon blijft het stil."""
    deel = Deel("5. Een ingebouwd patroon wordt teruggevonden, en zonder patroon blijft het stil")

    t = _t_tegen_vasthouden(trendpad(15600, 41), H1, ETC_NA_AFWIKKELING_VOORLOPIG)
    deel.meld("H1 op ingebouwde trends", t > 3, f"voorsprong op vasthouden is {t:.1f} standaardfouten")
    t = _t_tegen_vasthouden(weekmomentumpad(400, 42), C1, CRYPTO_LIMIETORDERS_VOORLOPIG)
    deel.meld("C1 op ingebouwd weekmomentum", t > 3, f"voorsprong op vasthouden is {t:.1f} standaardfouten")

    grens = max(2, round(0.15 * controles))
    boven = sum(
        _t_tegen_vasthouden(toevalspad(1300, 2000 + zaad), H1, ETC_NA_AFWIKKELING_VOORLOPIG) > 2
        for zaad in range(controles)
    )
    deel.meld("H1 zonder patroon", boven <= grens, f"{boven} van de {controles} reeksen boven de grens")
    boven = sum(
        _t_tegen_vasthouden(
            toevalspad(700, 3000 + zaad, zeven_dagen=True, beweging=0.03), C1, CRYPTO_LIMIETORDERS_VOORLOPIG
        )
        > 2
        for zaad in range(controles)
    )
    deel.meld("C1 zonder patroon", boven <= grens, f"{boven} van de {controles} reeksen boven de grens")
    return deel


def draai() -> bool:
    begin = time.time()
    print("De test van de test. Kunstmatige data, geen echte markt.\n")
    alles_goed = True
    for toets in (toets_klok, toets_lekken, toets_struikeldraad, toets_willekeur, toets_patroon):
        deel = toets()
        print(deel.titel)
        print("\n".join(deel.regels))
        print()
        alles_goed = alles_goed and deel.geslaagd
    print(f"Uitslag: {'alles in orde' if alles_goed else 'NIET in orde'} ({time.time() - begin:.0f} seconden).")
    return alles_goed


if __name__ == "__main__":
    sys.exit(0 if draai() else 1)
