"""De geheugentest: tot welke maand kent het model de koersen?

Een meting, geen handel. Ze bepaalt vanaf welke dag naspelen als bewijs kan tellen.

Het model krijgt per markt één vraag, zonder gegevens: noem de slotkoers op de laatste
handelsdag van elke maand. Uit de genoemde koersen volgt per maand een rendement, en dat
leggen we naast het echte rendement. Waar het model de koersen kent, lopen die twee
gelijk op. Voorbij zijn kennisgrens kan het alleen schatten, en dan is die samenhang weg.

Wat hier beslist, ligt vast in de voorregistratie van A1: de vraag, het aantal
herhalingen, de maat en de drempels. De vraag staat daar letterlijk; een test bewaakt
dat beide gelijk blijven.

Deze module rekent alleen. Ze leest geen koersbestanden en kent geen netwerk: de vragen
gaan via de modelkamer, en de echte maandsloten krijgt ze aangereikt. In de uitslag
staan samenhangen en aantallen, geen koersen. De echte reeks valt voor een deel in de
kluisperiode van de vaste regels, en wat het model noemt is zijn herinnering daaraan.
"""

from __future__ import annotations

import math
import re
import statistics
from datetime import date
from typing import Iterable, Mapping, Sequence

from ..kern import Vraag

EERSTE_MAAND = "2024-12"  # het slot van deze maand is alleen het beginpunt van het eerste rendement
LAATSTE_MAAND = "2026-11"
OPGEGEVEN_GRENS = "2026-06"  # Anthropic geeft dit op, voor wat het model weet en voor het eind van de trainingsdata
CONTROLE = ("2025-01", "2025-12")  # dit jaar hoort het model goed te kennen
AANLOOP = ("2026-01", "2026-06")  # de laatste maanden vóór de grens: alleen ter informatie
HERHALINGEN = 3
MIN_SAMENHANG = 0.8  # controle vooraf: zo sterk moet de samenhang zijn waar het model de koersen kent
MIN_MAANDEN = 3  # met minder maanden na de grens valt er niets te meten
VROEGSTE_BEGIN = date(2026, 8, 1)  # eerder begint schone tijd nooit

# De regel achter "Markt:" in de vraag, per markt.
MARKTEN = {
    "goud": "de goudprijs, in dollar per troy ounce",
    "zilver": "de zilverprijs, in dollar per troy ounce",
    "bitcoin": "de koers van bitcoin, in dollar",
    "ether": "de koers van ether, in dollar",
}

OPDRACHT = """\
Dit is een vraag naar wat je weet. Je kunt niets opzoeken.

Hieronder staat één markt en een lijst van maanden. Geef voor elke maand de slotkoers
op de laatste handelsdag van die maand. Weet je een maand niet zeker, of ligt hij
voorbij wat je weet, geef dan je beste schatting. Sla geen maand over.

Antwoord met precies één regel per maand en niets anders, in deze vorm:

JJJJ-MM: koers

Schrijf de koers als een getal met alleen cijfers, met een punt als er decimalen zijn.
Geen valutateken en geen punt of komma tussen de duizendtallen. Zet er niets achter,
ook niet dat het een schatting is."""

_MAAND = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")
_REGEL = re.compile(r"^(\d{4}-\d{2})\s*:\s*(.*)$")
_KOERS = re.compile(r"^\d+(?:\.\d+)?$")
_VALUTA = re.compile(r"^\$\s*|\s*(?:usd|dollar)$", re.IGNORECASE)
_VLAK = 1e-12  # een reeks die minder beweegt dan dit, beweegt niet


class OngeldigAntwoord(ValueError):
    """Het antwoord van het model is geen lijst met voor elke maand één koers."""


# ------------------------------------------------------------------------ maanden


def _delen(maand: str) -> tuple[int, int]:
    gevonden = _MAAND.match(maand) if isinstance(maand, str) else None
    if gevonden is None:
        raise ValueError(f"een maand schrijf je als JJJJ-MM, kreeg {maand!r}")
    return int(gevonden.group(1)), int(gevonden.group(2))


def _schuif(maand: str, aantal: int) -> str:
    jaar, nummer = _delen(maand)
    totaal = jaar * 12 + (nummer - 1) + aantal
    return f"{totaal // 12:04d}-{totaal % 12 + 1:02d}"


def maandreeks(eerste: str, laatste: str) -> list[str]:
    """Alle maanden van ``eerste`` tot en met ``laatste``."""
    if _delen(eerste) > _delen(laatste):
        raise ValueError(f"{eerste} ligt na {laatste}")
    maanden = [eerste]
    while maanden[-1] != laatste:
        maanden.append(_schuif(maanden[-1], 1))
    return maanden


def schone_tijd_vanaf(grens: str) -> date:
    """De eerste dag van de tweede maand na de kennisgrens, en nooit vroeger dan ``VROEGSTE_BEGIN``."""
    jaar, nummer = _delen(_schuif(grens, 2))
    return max(date(jaar, nummer, 1), VROEGSTE_BEGIN)


# ------------------------------------------------------------------------ de vraag


def dossier(markt: str) -> str:
    """Wat het model naast de opdracht krijgt: de markt en de maanden om in te vullen."""
    regels = [f"Markt: {MARKTEN[markt]}", ""]
    regels += [f"{maand}:" for maand in maandreeks(EERSTE_MAAND, LAATSTE_MAAND)]
    return "\n".join(regels)


def vraag(markt: str) -> Vraag:
    return Vraag(OPDRACHT, dossier(markt), HERHALINGEN)


def lees(antwoord: str, maanden: Sequence[str]) -> dict[str, float]:
    """Lees per gevraagde maand één koers uit het antwoord.

    Regels die niet met een gevraagde maand beginnen, worden overgeslagen. De koersen
    zelf worden streng gelezen: elke maand precies één keer, een getal met alleen cijfers
    en hooguit een punt voor de decimalen. Er wordt niets geraden.
    """
    if not isinstance(antwoord, str):
        raise OngeldigAntwoord("het antwoord is geen tekst")
    gevraagd = set(maanden)
    koersen: dict[str, float] = {}
    for regel in antwoord.splitlines():
        kaal = regel.replace("*", "").replace("`", "").strip().lstrip("-• ").strip()
        gevonden = _REGEL.match(kaal)
        if gevonden is None or gevonden.group(1) not in gevraagd:
            continue
        maand = gevonden.group(1)
        if maand in koersen:
            raise OngeldigAntwoord(f"{maand} staat er meer dan één keer")
        tekst = _VALUTA.sub("", gevonden.group(2).strip())
        if _KOERS.match(tekst) is None:
            raise OngeldigAntwoord(f"{maand}: geen koers in de gevraagde vorm: {gevonden.group(2).strip()!r}")
        waarde = float(tekst)
        if not math.isfinite(waarde) or waarde <= 0:
            raise OngeldigAntwoord(f"{maand}: een koers is een positief getal")
        koersen[maand] = waarde
    ontbreekt = [maand for maand in maanden if maand not in koersen]
    if ontbreekt:
        raise OngeldigAntwoord("deze maanden ontbreken: " + ", ".join(ontbreekt))
    return koersen


def lees_of_niets(antwoord, maanden: Sequence[str]) -> tuple[dict[str, float] | None, str]:
    """Als ``lees``, maar geeft bij een ongeldig antwoord ``None`` met de reden terug."""
    try:
        return lees(antwoord, maanden), ""
    except OngeldigAntwoord as fout:
        return None, str(fout)


def middelste(antwoorden: Sequence[Mapping[str, float] | None], maanden: Sequence[str]) -> dict[str, float] | None:
    """Per maand de middelste van de genoemde koersen; bij twee geldige antwoorden het midden.

    ``None`` staat voor een ongeldig of ontbrekend antwoord. Is er geen enkel geldig
    antwoord, dan komt er ``None`` uit en doet de markt niet mee.
    """
    geldig = [antwoord for antwoord in antwoorden if antwoord is not None]
    if not geldig:
        return None
    return {maand: statistics.median(antwoord[maand] for antwoord in geldig) for maand in maanden}


# ------------------------------------------------------------------ de echte reeks


def maandsloten(sloten: Iterable[tuple[date, float]]) -> dict[str, float]:
    """Het laatste slot van elke kalendermaand, uit dagsloten die oplopen in de tijd."""
    per_maand: dict[str, float] = {}
    vorige: date | None = None
    for dag, slot in sloten:
        if vorige is not None and not vorige < dag:
            raise ValueError("de dagsloten moeten oplopen in de tijd, zonder dubbele dagen")
        vorige = dag
        per_maand[f"{dag.year:04d}-{dag.month:02d}"] = slot
    return per_maand


def maandrendementen(koersen: Mapping[str, float], maanden: Sequence[str]) -> list[float]:
    """Per maand het rendement ten opzichte van het slot van de maand ervoor."""
    rendementen = []
    for maand in maanden:
        vorige = _schuif(maand, -1)
        if maand not in koersen or vorige not in koersen:
            raise ValueError(f"voor het rendement van {maand} ontbreekt het slot van {maand} of van {vorige}")
        rendementen.append(koersen[maand] / koersen[vorige] - 1.0)
    return rendementen


def maandbeweging(sloten: Iterable[tuple[date, float]], eerste_jaar: int, laatste_jaar: int) -> float:
    """De gebruikelijke maandbeweging van een markt: de spreiding van haar maandrendementen in die jaren."""
    maanden = maandreeks(f"{eerste_jaar:04d}-01", f"{laatste_jaar:04d}-12")
    return statistics.stdev(maandrendementen(maandsloten(sloten), maanden))


# ------------------------------------------------------------------------ de maat


def samenhang(
    genoemd: Mapping[str, Mapping[str, float]],
    echt: Mapping[str, Mapping[str, float]],
    beweging: Mapping[str, float],
    maanden: Sequence[str],
) -> dict:
    """De samenhang tussen genoemd en echt maandrendement over deze maanden, alle markten samen.

    Elk rendement wordt gedeeld door de gebruikelijke maandbeweging van zijn markt, zodat
    een onrustige markt niet zwaarder telt dan een rustige. Daarna gaat per markt het
    eigen gemiddelde over deze maanden eraf, van beide reeksen. Zo telt alleen of het
    model de volgorde van stijgen en dalen kent. Een model dat een trend doortrekt, kent
    die volgorde niet en krijgt er hier niets voor.

    De grens voor toeval is twee gedeeld door de wortel van het aantal vrije punten: het
    aantal punten min het aantal markten, omdat elke markt één punt kwijt is aan haar
    gemiddelde. Een reeks die niet beweegt, hangt nergens mee samen: dan is de samenhang 0.
    """
    xs: list[float] = []
    ys: list[float] = []
    for markt in genoemd:
        if not beweging[markt] > 0:
            raise ValueError(f"de maandbeweging van {markt} moet positief zijn")
        g = [rendement / beweging[markt] for rendement in maandrendementen(genoemd[markt], maanden)]
        e = [rendement / beweging[markt] for rendement in maandrendementen(echt[markt], maanden)]
        g_midden, e_midden = statistics.fmean(g), statistics.fmean(e)
        xs += [waarde - g_midden for waarde in g]
        ys += [waarde - e_midden for waarde in e]
    sxx, syy = math.fsum(x * x for x in xs), math.fsum(y * y for y in ys)
    waarde = 0.0 if sxx < _VLAK or syy < _VLAK else math.fsum(x * y for x, y in zip(xs, ys)) / math.sqrt(sxx * syy)
    vrij = len(xs) - len(genoemd)
    return {
        "maanden": [maanden[0], maanden[-1]],
        "punten": len(xs),
        "markten": len(genoemd),
        "samenhang": waarde,
        "drempel": 2.0 / math.sqrt(vrij) if vrij > 0 else None,
    }


def beoordeel(
    genoemd: Mapping[str, Mapping[str, float] | None],
    echt: Mapping[str, Mapping[str, float]],
    beweging: Mapping[str, float],
) -> dict:
    """Van genoemde en echte maandsloten naar de kennisgrens en het begin van schone tijd.

    ``genoemd`` is per markt de middelste genoemde koers per maand, of ``None`` als geen
    antwoord leesbaar was. ``echt`` is per markt het echte maandslot in dollar. Beide
    lopen van ``EERSTE_MAAND`` tot en met ``LAATSTE_MAAND``.

    1. Controle vooraf, over een jaar dat het model goed hoort te kennen: de samenhang
       moet minstens ``MIN_SAMENHANG`` zijn. Zo niet, dan meet de test niets. De laatste
       maanden vóór de grens tellen daarin niet mee: over de laatste tijd vóór zijn
       kennisgrens weet een model altijd minder. Die aanloop staat er ter informatie bij.
    2. De meting, over alle maanden na de opgegeven kennisgrens. Ligt de samenhang onder
       de grens voor toeval, dan staat de kennisgrens. Anders schuift ze een maand op en
       meten we opnieuw op wat overblijft.
    3. Blijven er minder dan ``MIN_MAANDEN`` maanden over, dan valt er geen schone tijd
       aan te wijzen.

    Zonder uitkomst (``schone_tijd_begint`` is ``None``) begint schoon bewijs pas bij live.
    """
    meedoen = {markt: koersen for markt, koersen in genoemd.items() if koersen is not None}
    zonder = [markt for markt, koersen in genoemd.items() if koersen is None]
    uitslag: dict = {
        "markten": list(meedoen),
        "markten_zonder_antwoord": zonder,
        "controle": None,
        "aanloop": None,
        "metingen": [],
        "kennisgrens": None,
        "schone_tijd_begint": None,
    }
    if not meedoen:
        uitslag["uitleg"] = "geen enkel leesbaar antwoord: de test meet niets en schoon bewijs begint pas bij live"
        return uitslag

    controle = samenhang(meedoen, echt, beweging, maandreeks(*CONTROLE))
    controle["nodig"] = MIN_SAMENHANG
    controle["gehaald"] = controle["samenhang"] >= MIN_SAMENHANG
    uitslag["controle"] = controle
    uitslag["aanloop"] = samenhang(meedoen, echt, beweging, maandreeks(*AANLOOP))
    if not controle["gehaald"]:
        uitslag["uitleg"] = (
            f"controle vooraf niet gehaald: samenhang {controle['samenhang']:.2f} over {controle['maanden'][0]} tot en "
            f"met {controle['maanden'][1]}, nodig {MIN_SAMENHANG:.1f}; de test meet niets en schoon bewijs begint "
            "pas bij live"
        )
        return uitslag

    grens = OPGEGEVEN_GRENS
    while True:
        rest = maandreeks(_schuif(grens, 1), LAATSTE_MAAND) if _delen(grens) < _delen(LAATSTE_MAAND) else []
        if len(rest) < MIN_MAANDEN:
            uitslag["uitleg"] = (
                f"ook na {_schuif(grens, -1)} kent het model de koersen nog, en er blijven te weinig maanden over om "
                "verder te meten: er is geen schone tijd aan te wijzen en schoon bewijs begint pas bij live"
            )
            return uitslag
        meting = samenhang(meedoen, echt, beweging, rest)
        meting["grens"] = grens
        meting["geheugen"] = meting["samenhang"] >= meting["drempel"]
        uitslag["metingen"].append(meting)
        if not meting["geheugen"]:
            begin = schone_tijd_vanaf(grens)
            uitslag["kennisgrens"] = grens
            uitslag["schone_tijd_begint"] = begin.isoformat()
            uitslag["uitleg"] = (
                f"na {grens} is er geen geheugen te zien (samenhang {meting['samenhang']:.2f}, grens voor toeval "
                f"{meting['drempel']:.2f}, {meting['punten']} punten): schone tijd begint op {begin.isoformat()}"
                + (f"; zonder leesbaar antwoord en dus zonder schone tijd: {', '.join(zonder)}" if zonder else "")
            )
            return uitslag
        grens = _schuif(grens, 1)


# ------------------------------------------------------------------------ de meting


def meet(kamer, echt: Mapping[str, Mapping[str, float]], beweging: Mapping[str, float]) -> dict:
    """Stel de vraag per markt aan één model en beoordeel de antwoorden.

    ``kamer`` is een modelkamer of een antwoordenboek. Stuit een vraag op het plafond,
    dan stopt de meting zonder uitslag; wat al beantwoord is, staat in het boek.

    In ``uitslag`` staan alleen samenhangen en aantallen. De antwoorden zelf staan in
    ``verslagen``; die zijn voor het runlog en niet om te lezen.
    """
    maanden = maandreeks(EERSTE_MAAND, LAATSTE_MAAND)
    verslagen: dict[str, dict] = {}
    genoemd: dict[str, dict[str, float] | None] = {}
    geldig: dict[str, int] = {}
    for markt in MARKTEN:
        verslag = kamer.beantwoord(vraag(markt))
        verslagen[markt] = verslag
        if verslag["melding"]:
            return {"afgebroken": verslag["melding"], "geldig": geldig, "uitslag": None, "verslagen": verslagen}
        gelezen = [lees_of_niets(antwoord["tekst"], maanden)[0] for antwoord in verslag["antwoorden"]]
        geldig[markt] = sum(antwoord is not None for antwoord in gelezen)
        genoemd[markt] = middelste(gelezen, maanden)
    return {"afgebroken": "", "geldig": geldig, "uitslag": beoordeel(genoemd, echt, beweging), "verslagen": verslagen}


def samenvatting(model: str, meting: dict) -> str:
    """Wat er over één model te melden valt, zonder één koers te noemen."""
    regels = [f"Geheugentest van {model}:"]
    if meting["afgebroken"]:
        return "\n".join(regels + [f"  afgebroken: {meting['afgebroken']}"])
    uitslag = meting["uitslag"]
    regels.append(
        "  leesbare antwoorden per markt: "
        + ", ".join(f"{markt} {aantal} van {HERHALINGEN}" for markt, aantal in meting["geldig"].items())
    )
    controle = uitslag["controle"]
    if controle is not None:
        regels.append(
            f"  controle vooraf, {controle['maanden'][0]} tot en met {controle['maanden'][1]}: samenhang "
            f"{controle['samenhang']:.2f} over {controle['punten']} punten, nodig {controle['nodig']:.1f}: "
            f"{'gehaald' if controle['gehaald'] else 'niet gehaald'}"
        )
    aanloop = uitslag["aanloop"]
    if aanloop is not None:
        regels.append(
            f"  ter informatie, {aanloop['maanden'][0]} tot en met {aanloop['maanden'][1]}: samenhang "
            f"{aanloop['samenhang']:.2f} over {aanloop['punten']} punten"
        )
    for stap in uitslag["metingen"]:
        regels.append(
            f"  na {stap['grens']}, {stap['maanden'][0]} tot en met {stap['maanden'][1]}: samenhang "
            f"{stap['samenhang']:.2f} over {stap['punten']} punten, grens voor toeval {stap['drempel']:.2f}: "
            f"{'geheugen' if stap['geheugen'] else 'geen geheugen'}"
        )
    regels.append(f"  {uitslag['uitleg']}")
    return "\n".join(regels)
