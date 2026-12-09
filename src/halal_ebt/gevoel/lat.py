"""De lat van het duel: wat de handelaar op gevoel moet halen om van de vaste regels te winnen.

De zes punten staan in ``logboek/voorregistraties/A1-handelaar-op-gevoel.md``:

1. Hij verslaat vasthouden.
2. Hij verslaat de regel van spoor B en de willekeurige instapper.
3. Zijn voorsprong op spoor B is groter dan toeval: per kalenderdag het verschil in euro,
   en het gemiddelde daarvan meer dan 2,36 standaardfouten boven nul.
4. Bij dubbele handelskosten blijft zijn voorsprong op vasthouden positief.
5. Bij minstens 80 procent van de besluiten zijn de vijf herhalingen het eens.
6. Geen oordeel vóór 100 besluiten per markt.

De maat is het resultaat in euro na alle kosten, over de vier potjes samen. Naspelen en
live zijn twee losse stukken die samen tellen. Hier wordt alleen gerekend, op runs die al
gespeeld zijn: er wordt geen model gevraagd.

De uitslag noemt alleen verschillen: met vasthouden, met spoor B en met de willekeurige
instapper. Wat vasthouden zelf opleverde staat er niet in, en ook niet wat een speler
zelf overhield. Die getallen zouden laten zien hoe de koersen liepen, en de koersen van
het naspelen vallen in de kluisperiode van de vaste regels.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from statistics import fmean
from typing import Sequence

from ..kern import UTC
from ..maatstaven import Verschil, verschil
from ..tijdmachine import Uitkomst
from ..wereld import Stand

GRENS = 2.36  # standaardfouten; bij vier vaste meetmomenten hoort dat bij ongeveer 95 procent zekerheid
MIN_EENS = 0.80  # punt 5: bij dit deel van de besluiten is er een groep van drie
MIN_BESLUITEN = 100  # punt 6: per markt
WILLEKEURIGE_HANDELAREN = 200  # punt 2
WILLEKEUR_ZAAD = 0
VAKKEN = (0.0, 0.2, 0.4, 0.6, 0.8)  # de ondergrenzen van de vakken waarin de opgegeven kans wordt ingedeeld
ZEKERHEID = (
    "over alle besluiten met een groep van drie, behalve het laatste van een stuk: de kwadratische fout van de "
    "opgegeven kans dat het volgende slot hoger is, min 0,25 (de fout van wie altijd 50 procent zegt); en per vak "
    "van 20 punten opgegeven kans het deel van de keren dat het volgende slot hoger was, over de vier markten samen"
)

GEEN_OORDEEL = "geen oordeel"
GEHAALD = "gehaald"
NIET_GEHAALD = "niet gehaald"

_SECONDE = timedelta(seconds=1)
_SPELING = 1e-6  # euro: zoveel mag een som van dagen afwijken van het eindbedrag door afronding


class LatFout(RuntimeError):
    """De stukken kloppen niet met elkaar: de lat is er niet eerlijk op uit te rekenen."""


@dataclass(frozen=True)
class Potje:
    """Eén markt in één stuk: wat de speler deed en wat zijn tegenstanders op dezelfde dagen deden."""

    markt: str
    speler: Uitkomst
    vasthouden: Uitkomst
    spoor_b: Uitkomst
    speler_dubbel: Uitkomst  # dezelfde besluiten bij dubbele handelskosten
    vasthouden_dubbel: Uitkomst
    willekeurig: float | None  # het middelste resultaat in euro van de willekeurige handelaren; None: niets te timen
    sloten: tuple[float, ...]  # het slot van elke handelsdag, voor de vraag of de opgegeven zekerheid klopt
    eens: int  # op zoveel handelsdagen was er een groep van drie antwoorden binnen 25 punten
    # Handelsdagen van de markt in dit stuk zonder stap: in live een beursdag waarop de run niet draaide en er
    # dus ook geen koers is. Zo'n dag is een handelsdag en telt als besluit, en er is niets gevraagd: oneens.
    gemist: int = 0


@dataclass(frozen=True)
class Stuk:
    """Een aaneengesloten periode die met volle potjes begint: het naspelen, of live."""

    naam: str
    potjes: tuple[Potje, ...]
    modelkosten: tuple[tuple[date, float], ...]  # per aanroep: de dag van het besluit en het bedrag in euro


def dag_van(tijd: datetime) -> date:
    """De kalenderdag (UTC) waar een stand bij hoort. Een kaars die om middernacht sluit, is van de dag ervoor."""
    return (tijd.astimezone(UTC) - _SECONDE).date()


def kalender(stuk: Stuk) -> list[date]:
    """Elke kalenderdag van het stuk, van de eerste handelsdag van een markt tot en met de laatste."""
    eerste = min(dag_van(potje.speler.verloop[0].tijd) for potje in stuk.potjes)
    laatste = max(dag_van(potje.speler.verloop[-1].tijd) for potje in stuk.potjes)
    return [eerste + timedelta(days=nummer) for nummer in range((laatste - eerste).days + 1)]


def dagresultaten(verloop: Sequence[Stand], dagen: Sequence[date], startkapitaal: float) -> list[float]:
    """Wat een potje per kalenderdag in euro won of verloor. Een dag zonder koers is een dag zonder verandering."""
    resultaten, plek, waarde = [], 0, startkapitaal
    for dag in dagen:
        vorige = waarde
        while plek < len(verloop) and dag_van(verloop[plek].tijd) <= dag:
            waarde = verloop[plek].waarde
            plek += 1
        resultaten.append(waarde - vorige)
    if plek != len(verloop):
        raise LatFout("een run loopt door na de laatste dag van zijn stuk")
    return resultaten


def resultaat(uitkomst: Uitkomst) -> float:
    """De eindwaarde tegen het laatste slot, zonder verkoopkosten, min het bedrag waarmee het potje begon."""
    return uitkomst.eindwaarde - uitkomst.startkapitaal


def _samen(reeksen: Sequence[Sequence[float]]) -> list[float]:
    return [sum(delen) for delen in zip(*reeksen)]


def _controleer(stuk: Stuk) -> None:
    if not stuk.potjes:
        raise LatFout(f"het stuk {stuk.naam} heeft geen potjes")
    for potje in stuk.potjes:
        tijden = [stand.tijd for stand in potje.speler.verloop]
        if not tijden:
            raise LatFout(f"{stuk.naam}, {potje.markt}: de speler heeft geen enkele stap gezet")
        for naam in ("vasthouden", "spoor_b", "speler_dubbel", "vasthouden_dubbel"):
            ander: Uitkomst = getattr(potje, naam)
            if [stand.tijd for stand in ander.verloop] != tijden:
                raise LatFout(f"{stuk.naam}, {potje.markt}: {naam} speelde niet op dezelfde dagen als de speler")
            if ander.startkapitaal != potje.speler.startkapitaal:
                raise LatFout(f"{stuk.naam}, {potje.markt}: {naam} begon met een ander potje dan de speler")
        if len(potje.sloten) != len(tijden) or len(potje.speler.stappen) != len(tijden):
            raise LatFout(f"{stuk.naam}, {potje.markt}: niet elke handelsdag heeft één stap en één slot")
        if not 0 <= potje.eens <= len(tijden):
            raise LatFout(f"{stuk.naam}, {potje.markt}: het aantal eensgezinde besluiten past niet bij de handelsdagen")
        if potje.gemist < 0:
            raise LatFout(f"{stuk.naam}, {potje.markt}: het aantal gemiste handelsdagen kan niet negatief zijn")


@dataclass(frozen=True)
class Reeksen:
    """De dagreeksen van één stuk, in euro over de potjes samen. Alleen om mee te rekenen: ze worden nergens bewaard."""

    dagen: list[date]
    speler: list[float]  # na handelskosten en na modelkosten
    vasthouden: list[float]
    spoor_b: list[float]
    speler_dubbel: list[float]
    vasthouden_dubbel: list[float]
    modelkosten: float  # euro, samen


def reeksen(stuk: Stuk) -> Reeksen:
    """Reken de dagreeksen van een stuk uit en ga na dat ze optellen tot de eindbedragen."""
    _controleer(stuk)
    dagen = kalender(stuk)
    plek = {dag: nummer for nummer, dag in enumerate(dagen)}
    kosten = [0.0] * len(dagen)
    for dag, euro in stuk.modelkosten:
        if dag not in plek:
            raise LatFout(f"{stuk.naam}: modelkosten geboekt op {dag}, een dag buiten het stuk")
        if euro < 0:
            raise LatFout(f"{stuk.naam}: negatieve modelkosten op {dag}")
        kosten[plek[dag]] += euro

    def som(naam: str) -> list[float]:
        delen = []
        for potje in stuk.potjes:
            uitkomst: Uitkomst = getattr(potje, naam)
            per_dag = dagresultaten(uitkomst.verloop, dagen, uitkomst.startkapitaal)
            if abs(sum(per_dag) - resultaat(uitkomst)) > _SPELING:
                raise LatFout(f"{stuk.naam}, {potje.markt}: de dagen van {naam} tellen niet op tot het eindbedrag")
            delen.append(per_dag)
        return _samen(delen)

    def na_modelkosten(naam: str) -> list[float]:
        return [euro - betaald for euro, betaald in zip(som(naam), kosten)]

    return Reeksen(
        dagen=dagen,
        speler=na_modelkosten("speler"),
        vasthouden=som("vasthouden"),
        spoor_b=som("spoor_b"),
        speler_dubbel=na_modelkosten("speler_dubbel"),
        vasthouden_dubbel=som("vasthouden_dubbel"),
        modelkosten=sum(kosten),
    )


def _per_kalenderdag(per_stuk: Sequence[Reeksen], naam: str) -> dict[date, float]:
    """Eén bedrag per kalenderdag over de stukken samen. Valt een dag in twee stukken, dan tellen ze op.

    Dat kan als de ene markt al live is terwijl de andere nog wordt nagespeeld. Zo'n dag
    blijft één dag: de lat rekent per kalenderdag over de potjes samen.
    """
    som: dict[date, float] = {}
    for deel in per_stuk:
        for dag, euro in zip(deel.dagen, getattr(deel, naam)):
            som[dag] = som.get(dag, 0.0) + euro
    return som


def _willekeurig(stuk: Stuk) -> tuple[float, list[str]]:
    """Het resultaat van de willekeurige instapper over de potjes, en de markten waar niets te timen viel.

    Valt er op een markt niets te timen, dan geldt daar het eigen handelsresultaat van de speler.
    """
    euro, niets = 0.0, []
    for potje in stuk.potjes:
        if potje.willekeurig is None:
            euro += resultaat(potje.speler)
            niets.append(potje.markt)
        else:
            euro += potje.willekeurig
    return euro, niets


def _terugval(per_dag: Sequence[float], kapitaal: float) -> float:
    """De diepste val vanaf een eerdere top, als deel van die top, over alle dagen achter elkaar."""
    waarde = top = kapitaal
    ergste = 0.0
    for euro in per_dag:
        waarde += euro
        top = max(top, waarde)
        ergste = max(ergste, 1.0 - waarde / top)
    return ergste


def _getal(waarde: float) -> float | None:
    """Een getal voor de uitslag. Wat niet eindig is (een deling door een spreiding van nul) wordt ``None``."""
    return float(waarde) if math.isfinite(waarde) else None


def _toets(eerste: Sequence[float], tweede: Sequence[float]) -> tuple[Verschil | None, dict]:
    if len(eerste) < 2:
        return None, {"dagen": len(eerste), "gemiddeld_euro_per_dag": None, "standaardfouten": None}
    uitslag = verschil(eerste, tweede)
    return uitslag, {
        "dagen": uitslag.aantal,
        "gemiddeld_euro_per_dag": _getal(uitslag.gemiddeld),
        "standaardfouten": _getal(uitslag.t),
    }


def zekerheid(stukken: Sequence[Stuk]) -> dict:
    """Klopt de opgegeven zekerheid? Zegt de handelaar 70 procent, dan hoort hij in ongeveer 70 procent gelijk te krijgen.

    De zekerheid is de opgegeven kans dat het slot bij het volgende besluit hoger is dan
    het laatste slot in het dossier. Het laatste besluit van een stuk doet niet mee: daar
    is nog geen volgend slot. Er komen twee dingen uit, over de markten samen:

    * de kwadratische fout, min die van iemand die altijd 50 procent zegt (onder nul is beter);
    * per vak van 20 punten opgegeven kans: hoe vaak het volgende slot echt hoger was.
    """
    paren = []  # per besluit: de opgegeven kans, en of het volgende slot hoger was
    for stuk in stukken:
        for potje in stuk.potjes:
            for nummer, stap in enumerate(potje.speler.stappen[:-1]):
                kans = stap["besluit"]["zekerheid"]
                if kans is not None:
                    paren.append((float(kans), 1.0 if potje.sloten[nummer + 1] > potje.sloten[nummer] else 0.0))
    vakken = []
    for nummer, onder in enumerate(VAKKEN):
        laatste = nummer + 1 == len(VAKKEN)
        boven = 1.0 if laatste else VAKKEN[nummer + 1]
        in_vak = [(kans, hoger) for kans, hoger in paren if onder <= kans < boven or (laatste and kans >= boven)]
        vakken.append(
            {
                "van_procent": round(100 * onder),
                "tot_procent": round(100 * boven),
                "besluiten": len(in_vak),
                "gemiddeld_opgegeven": fmean(kans for kans, _ in in_vak) if in_vak else None,
                "deel_hoger": fmean(hoger for _, hoger in in_vak) if in_vak else None,
            }
        )
    fout = fmean((kans - hoger) ** 2 for kans, hoger in paren) - 0.25 if paren else None
    return {"besluiten": len(paren), "kwadratische_fout_min_die_van_altijd_50": fout, "per_opgegeven_kans": vakken}


def lat(stukken: Sequence[Stuk]) -> dict:
    """Reken de zes punten uit over de stukken samen. De uitslag bevat alleen verschillen en aantallen."""
    if not stukken:
        raise LatFout("zonder stukken valt er niets te meten")
    markten = [potje.markt for potje in stukken[0].potjes]
    for stuk in stukken:
        if [potje.markt for potje in stuk.potjes] != markten:
            raise LatFout("de stukken hebben niet dezelfde markten in dezelfde volgorde")
    per_stuk = [reeksen(stuk) for stuk in stukken]
    kalenderdagen = sorted({dag for deel in per_stuk for dag in deel.dagen})

    def aaneen(naam: str) -> list[float]:
        som = _per_kalenderdag(per_stuk, naam)
        return [som[dag] for dag in kalenderdagen]

    speler, vast, regel = aaneen("speler"), aaneen("vasthouden"), aaneen("spoor_b")
    speler_dubbel, vast_dubbel = aaneen("speler_dubbel"), aaneen("vasthouden_dubbel")
    modelkosten = sum(deel.modelkosten for deel in per_stuk)

    willekeurig, niets_te_timen = 0.0, {}
    for stuk in stukken:
        euro, niets = _willekeurig(stuk)
        willekeurig += euro
        if niets:
            niets_te_timen[stuk.naam] = niets

    voorsprong = sum(speler) - sum(vast)
    op_regel = sum(speler) - sum(regel)
    op_willekeur = sum(speler) - willekeurig
    bij_dubbel = sum(speler_dubbel) - sum(vast_dubbel)
    tegen_regel, cijfers_regel = _toets(speler, regel)
    tegen_vast, cijfers_vast = _toets(speler, vast)

    besluiten = {
        markt: sum(len(stuk.potjes[plek].speler.stappen) + stuk.potjes[plek].gemist for stuk in stukken)
        for plek, markt in enumerate(markten)
    }
    eens = sum(potje.eens for stuk in stukken for potje in stuk.potjes)
    deel_eens = eens / sum(besluiten.values())

    punten = {
        "1_vasthouden_verslaan": {"speler_min_vasthouden_euro": voorsprong, "gehaald": voorsprong > 0},
        "2_spoor_b_en_de_willekeurige_instapper_verslaan": {
            "speler_min_spoor_b_euro": op_regel,
            "speler_min_willekeurige_instapper_euro": op_willekeur,
            "niets_te_timen": niets_te_timen,
            "gehaald": op_regel > 0 and op_willekeur > 0,
        },
        "3_voorsprong_op_spoor_b_groter_dan_toeval": {
            **cijfers_regel,
            "grens": GRENS,
            "gehaald": tegen_regel is not None and tegen_regel.t > GRENS,
        },
        "4_voorsprong_op_vasthouden_bij_dubbele_handelskosten": {
            "speler_min_vasthouden_euro": bij_dubbel,
            "gehaald": bij_dubbel > 0,
        },
        "5_de_vijf_herhalingen_zijn_het_eens": {
            "deel_van_de_besluiten": deel_eens,
            "grens": MIN_EENS,
            "gehaald": deel_eens >= MIN_EENS,
        },
        "6_honderd_besluiten_per_markt": {
            "besluiten_per_markt": besluiten,
            "nodig": MIN_BESLUITEN,
            "gehaald": min(besluiten.values()) >= MIN_BESLUITEN,
        },
    }
    genoeg = punten["6_honderd_besluiten_per_markt"]["gehaald"]
    if not genoeg:
        oordeel = GEEN_OORDEEL
    else:
        oordeel = GEHAALD if all(punt["gehaald"] for punt in punten.values()) else NIET_GEHAALD

    kapitaal = sum(potje.speler.startkapitaal for potje in stukken[0].potjes)
    handelskosten = sum(potje.speler.kosten for stuk in stukken for potje in stuk.potjes)
    return {
        "stukken": [stuk.naam for stuk in stukken],
        "eerste_dag": kalenderdagen[0].isoformat(),
        "laatste_dag": kalenderdagen[-1].isoformat(),
        "dagen": len(kalenderdagen),
        "punten": punten,
        "oordeel": oordeel,
        # Eerder weerlegd: genoeg besluiten, en het dagelijkse verschil met vasthouden ver onder nul.
        "weerlegd_op_dit_meetmoment": genoeg and tegen_vast is not None and tegen_vast.t < -GRENS,
        "erbij": {
            "verschil_met_vasthouden_per_dag": cijfers_vast,
            "spoor_b_min_vasthouden_euro": sum(regel) - sum(vast),
            "willekeurige_instapper_min_vasthouden_euro": willekeurig - sum(vast),
            "orders": sum(len(potje.speler.uitvoeringen) for stuk in stukken for potje in stuk.potjes),
            "handelskosten_euro": handelskosten,
            "modelkosten_euro": modelkosten,
            "kosten_als_deel_van_het_kapitaal": (handelskosten + modelkosten) / kapitaal,
            "grootste_terugval_min_die_van_vasthouden": _terugval(speler, kapitaal) - _terugval(vast, kapitaal),
            "zekerheid": zekerheid(stukken),
        },
    }


def onderling(eerste: Sequence[Stuk], tweede: Sequence[Stuk]) -> dict:
    """Twee deelnemers naast elkaar, over de dagen die ze allebei spelen: de eerste min de tweede, in euro."""
    a = _per_kalenderdag([reeksen(stuk) for stuk in eerste], "speler")
    b = _per_kalenderdag([reeksen(stuk) for stuk in tweede], "speler")
    dagen = sorted(set(a) & set(b))
    if not dagen:
        raise LatFout("de twee deelnemers spelen geen enkele dag allebei")
    links, rechts = [a[dag] for dag in dagen], [b[dag] for dag in dagen]
    _, cijfers = _toets(links, rechts)
    return {
        "eerste_dag": dagen[0].isoformat(),
        "laatste_dag": dagen[-1].isoformat(),
        "verschil_euro": sum(links) - sum(rechts),
        **cijfers,
    }
