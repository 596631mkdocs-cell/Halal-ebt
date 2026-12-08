"""De proefmeting: wat kost één besluit echt, en op welk denkniveau past dat onder het plafond?

Draait alleen op verzonnen koersen. Er komt geen echte koers aan te pas, er gaat niets
het logboek in, en de uitkomst zegt niets over de vraag of de handelaar iets kan. De
meting levert per deelnemer wat vóór het vastleggen bekend moet zijn: hoe lang de prompt
echt is, hoeveel uitvoer één antwoord kost, hoe vaak het formulier geldig terugkomt en
wat één besluit daarmee kost tegen de lijstprijs.

De regel voor het denkniveau ligt hier vast, vóór de meting: het standaardniveau van het
model. Past dat niet onder ``MARGE`` van het maandplafond, of komt minder dan ``GELDIG``
van de formulieren geldig terug, dan telkens één niveau lager, tot het past.

Gebruik (vraagt de sleutel in de omgevingsvariabele ``DUEL_CLAUDE_KEY``)::

    python -m halal_ebt.gevoel.proef --uit MAP
"""

from __future__ import annotations

import argparse
import json
import math
import time
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Callable

from ..kern import Vraag
from ..kunstdata import toevalspad
from .claude import INSPANNINGEN, STANDAARD, ClaudeModel
from .dossier import OPDRACHT, stel_op
from .formulier import lees_of_niets
from .kostenteller import Kostenteller, hoogstens_dollar
from .model import Modelkamer, bovengrens_tokens
from .samenvoegen import HERHALINGEN

BESLUITEN_PER_MAAND = 103  # twee metalen op 21 handelsdagen, twee munten op 30,4 dagen
MARGE = 0.70  # de verwachte maandkosten mogen hoogstens dit deel van het plafond zijn
GELDIG = 0.90  # minstens dit deel van de antwoorden moet een geldig formulier zijn
MAX_UITVOER = 4000  # ruim voor de meting; het vast te leggen maximum volgt uit wat hier gemeten wordt
DOLLAR_PER_EURO = 1.0801  # referentiekoers van de ECB van 4 december 2026


@dataclass(frozen=True)
class Deelnemer:
    speler: str
    model: str
    maandplafond_euro: float
    proefplafond_dollar: float
    dossiers: int


DEELNEMERS = (
    Deelnemer("A1", "claude-haiku-5-5", maandplafond_euro=2.0, proefplafond_dollar=0.25, dossiers=2),
    Deelnemer("A2", "claude-fable-5-2", maandplafond_euro=45.0, proefplafond_dollar=3.00, dossiers=1),
)


def proefdossiers(aantal: int) -> list[str]:
    """Dossiers van volle lengte op verzonnen koersen, afwisselend in de vorm van een metaal en van een munt."""
    dossiers = []
    for nummer in range(aantal):
        munt = nummer % 2 == 1
        koersen = toevalspad(
            900 if munt else 700,  # genoeg voor 120 dagen en 104 weken daarvoor
            zaad=1000 + nummer,
            begin=date(2024, 3, 4),
            start=85432.0 if munt else 71.3,
            beweging=0.03 if munt else 0.01,
            zeven_dagen=munt,
        )
        sloten = [((koers.tijd - timedelta(seconds=1)).date(), koers.slot) for koers in koersen]
        dagen = [dag for dag, _ in sloten]
        dossiers.append(
            stel_op(
                sloten,
                markt="een verzonnen markt, in euro",
                kosten_per_kant=0.0015 if munt else 0.002,
                positie=0.6 if munt else 0.0,
                laatste_besluiten=[(dagen[-2], 0.6), (dagen[-3], None), (dagen[-4], 0.6), (dagen[-5], 0.4), (dagen[-6], 0.4)]
                if munt
                else (),
                wachtdagen=0 if munt else 2,
            )
        )
    return dossiers


def _uitgevallen(antwoord: dict) -> bool:
    """Kwam er van de API zelf geen antwoord? Dat is iets anders dan een model dat het formulier niet invult."""
    return antwoord["tekst"] is None and antwoord["opmerking"].startswith("geen antwoord")


def _maat_voor_uitvoer(hoogste: int) -> int:
    """Het maximum aan uitvoer om vast te leggen: twee keer het hoogste dat gemeten is, naar boven op 500."""
    return max(1000, math.ceil(2 * hoogste / 500) * 500)


def meet(
    deelnemer: Deelnemer,
    maak_model: Callable[[str, str], object],
    kasboek: str | Path,
    *,
    dollar_per_euro: float = DOLLAR_PER_EURO,
    max_uitvoer: int = MAX_UITVOER,
    klok=None,
) -> dict:
    """Meet één deelnemer, van zijn standaardniveau omlaag tot het onder het plafond past."""
    post = f"{deelnemer.speler}-proef"
    teller = Kostenteller(kasboek, {post: deelnemer.proefplafond_dollar})
    maandplafond = deelnemer.maandplafond_euro * dollar_per_euro
    dossiers = proefdossiers(deelnemer.dossiers)
    ladder = list(reversed(INSPANNINGEN[: INSPANNINGEN.index(STANDAARD[deelnemer.model]) + 1]))

    niveaus, gekozen, afgebroken = [], None, ""
    for inspanning in ladder:
        kamer = Modelkamer(maak_model(deelnemer.model, inspanning), teller, post, max_uitvoer=max_uitvoer, klok=klok)
        besluiten = []
        for dossier in dossiers:
            vraag = Vraag(OPDRACHT, dossier, HERHALINGEN)
            begin = time.monotonic()
            verslag = kamer.beantwoord(vraag)
            if verslag["melding"]:
                afgebroken = verslag["melding"]
                break
            besluiten.append(
                {
                    "seconden": round(time.monotonic() - begin, 1),
                    "bovengrens_tokens": bovengrens_tokens(vraag),
                    "dollar": verslag["dollar"],
                    "antwoorden": [
                        {**antwoord, "geldig": lees_of_niets(antwoord["tekst"])[0] is not None}
                        for antwoord in verslag["antwoorden"]
                    ],
                }
            )
        if not besluiten:
            break

        antwoorden = [antwoord for besluit in besluiten for antwoord in besluit["antwoorden"]]
        # Een aanroep waarop de API zelf niet antwoordde (storing, drukte, limiet) zegt niets over
        # het model. Hij telt niet mee in de cijfers van dit niveau, en een niveau waarin dat
        # gebeurde is onvolledig gemeten: de ladder gaat dan niet verder omlaag.
        uitgevallen = sum(_uitgevallen(antwoord) for antwoord in antwoorden)
        if uitgevallen and not afgebroken:
            afgebroken = (
                f"{uitgevallen} van de {len(antwoorden)} aanroepen op niveau {inspanning} kregen geen antwoord van "
                "de API (storing of limiet); meet opnieuw, zo nodig met --tegelijk 1"
            )
        verbruik = [antwoord["verbruik"] for antwoord in antwoorden if not _uitgevallen(antwoord)]
        prompts = [v["invoer"] + v["cache_geschreven"] + v["cache_gelezen"] for v in verbruik]
        per_besluit = sum(besluit["dollar"] for besluit in besluiten) / len(besluiten)
        per_maand = per_besluit * BESLUITEN_PER_MAAND
        hoogste_uitvoer = max((v["uitvoer"] for v in verbruik), default=0)
        niveau = {
            "inspanning": inspanning,
            # Een niveau dat op het proefplafond strandde of waarin aanroepen uitvielen, telt niet voor de keuze.
            "volledig": not afgebroken,
            "aanroepen": len(antwoorden),
            "uitgevallen": uitgevallen,
            "geldig": sum(antwoord["geldig"] for antwoord in antwoorden),
            "uit_de_cache": sum(v["cache_gelezen"] > 0 for v in verbruik),
            "prompt_tokens_hoogste": max(prompts, default=0),
            "bovengrens_tokens_laagste": min(besluit["bovengrens_tokens"] for besluit in besluiten),
            # Het plafond rekent met die bovengrens. Is een echte prompt langer, dan klopt de grens niet.
            "bovengrens_houdt": all(
                v["invoer"] + v["cache_geschreven"] + v["cache_gelezen"] <= besluit["bovengrens_tokens"]
                for besluit in besluiten
                for v in (antwoord["verbruik"] for antwoord in besluit["antwoorden"] if not _uitgevallen(antwoord))
            ),
            "uitvoer_gemiddeld": sum(v["uitvoer"] for v in verbruik) / len(verbruik) if verbruik else 0.0,
            "uitvoer_hoogste": hoogste_uitvoer,
            "afgekapt": sum(v["uitvoer"] >= max_uitvoer for v in verbruik),
            "dollar_per_besluit": per_besluit,
            "dollar_per_maand": per_maand,
            "betaalbaar": per_maand <= MARGE * maandplafond,
            "max_uitvoer_voorstel": _maat_voor_uitvoer(hoogste_uitvoer),
            "besluiten": besluiten,
        }
        niveau["hoogstens_per_maand"] = BESLUITEN_PER_MAAND * hoogstens_dollar(
            deelnemer.model,
            max(besluit["bovengrens_tokens"] for besluit in besluiten),
            niveau["max_uitvoer_voorstel"],
            HERHALINGEN,
        )
        beantwoord = niveau["aanroepen"] - uitgevallen
        niveau["bruikbaar"] = beantwoord > 0 and niveau["geldig"] >= GELDIG * beantwoord
        niveau["past"] = niveau["volledig"] and niveau["betaalbaar"] and niveau["bruikbaar"]
        niveaus.append(niveau)
        if afgebroken:
            break
        if niveau["past"]:
            gekozen = inspanning
            break

    return {
        "speler": deelnemer.speler,
        "model": deelnemer.model,
        "maandplafond_dollar": maandplafond,
        "grens_dollar_per_maand": MARGE * maandplafond,
        "gekozen": gekozen,
        "afgebroken": afgebroken,
        "uitgegeven_dollar": sum(besluit["dollar"] for niveau in niveaus for besluit in niveau["besluiten"]),
        "niveaus": niveaus,
    }


def samenvatting(uitslag: dict) -> str:
    regels = [f"{uitslag['speler']} ({uitslag['model']}), plafond {uitslag['maandplafond_dollar']:.2f} dollar per maand:"]
    for niveau in uitslag["niveaus"]:
        regels.append(
            f"  {niveau['inspanning']:<7} {niveau['geldig']}/{niveau['aanroepen']} geldig"
            f"{', ' + str(niveau['uitgevallen']) + ' zonder antwoord van de API' if niveau['uitgevallen'] else ''}, "
            f"prompt {niveau['prompt_tokens_hoogste']} tokens (bovengrens {niveau['bovengrens_tokens_laagste']}), "
            f"uitvoer gemiddeld {niveau['uitvoer_gemiddeld']:.0f} en hoogstens {niveau['uitvoer_hoogste']}, "
            f"{niveau['dollar_per_besluit']:.4f} dollar per besluit, {niveau['dollar_per_maand']:.2f} per maand: "
            f"{'past' if niveau['past'] else 'past niet'}{'' if niveau['volledig'] else ' (onvolledig gemeten)'}"
            f"{'' if niveau['bovengrens_houdt'] else ' LET OP: een prompt was langer dan de bovengrens'}"
        )
    if uitslag["afgebroken"]:
        regels.append(f"  afgebroken: {uitslag['afgebroken']}")
    regels.append(
        f"  gekozen denkniveau: {uitslag['gekozen'] or 'geen'}; uitgegeven aan deze meting: {uitslag['uitgegeven_dollar']:.4f} dollar"
    )
    return "\n".join(regels)


def main(argumenten: list[str] | None = None) -> int:
    lezer = argparse.ArgumentParser(description="Proefmeting van de handelaar op gevoel, op verzonnen koersen.")
    lezer.add_argument("--uit", required=True, help="map voor proef.json en het kasboek van de meting")
    lezer.add_argument("--alleen", choices=[deelnemer.speler for deelnemer in DEELNEMERS], help="meet één deelnemer")
    lezer.add_argument("--koers", type=float, default=DOLLAR_PER_EURO, help="dollar per euro")
    lezer.add_argument(
        "--tegelijk", type=int, default=4, help="hoeveel herhalingen tegelijk lopen na de eerste (1 = een voor een)"
    )
    keuze = lezer.parse_args(argumenten)

    uit = Path(keuze.uit)
    uit.mkdir(parents=True, exist_ok=True)
    uitslagen = []
    for deelnemer in DEELNEMERS:
        if keuze.alleen and deelnemer.speler != keuze.alleen:
            continue
        try:
            uitslag = meet(
                deelnemer,
                lambda model, inspanning: ClaudeModel(model, inspanning=inspanning, tegelijk=keuze.tegelijk),
                uit / "kasboek-proef.jsonl",
                dollar_per_euro=keuze.koers,
            )
        except RuntimeError as fout:  # geen sleutel: niets gevraagd, niets uitgegeven
            print(f"De proefmeting is niet begonnen: {fout}")
            return 2
        uitslagen.append(uitslag)
        print(samenvatting(uitslag), flush=True)
        (uit / "proef.json").write_text(
            json.dumps(uitslagen, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
