"""De generale repetitie van het naspelen: op een oud jaar, met het nepmodel van het oefenen.

Het naspelen na de kennisgrens draait per deelnemer één keer en telt als kluistoets. Wat
daar mis kan gaan in de opstelling, moet dus eerder aan het licht komen. Daarom speelt
elke deelnemer hier eerst het oude jaar van het oefenen na met precies de code van het
naspelen: vier markten door elkaar in klokvolgorde, één kasboek met het maandplafond en
het eenmalige plafond, de tegenstanders erbij en de lat uitgerekend.

Per deelnemer loopt het vier keer:

1. Een run die met opzet na een vast aantal vragen netjes stopt.
2. Een run die hard afbreekt terwijl de eerstvolgende vraag bij het model ligt, zoals
   bij een stroomstoring.
3. Een run die verdergaat en het jaar afmaakt, zonder iets opnieuw te vragen. De vraag
   waarin de vorige run afbrak, telt als geen antwoord en kost het hoogste bedrag.
4. Een run die alleen narekent uit het antwoordenboek. Die moet op hetzelfde uitkomen.

Het nepmodel antwoordt willekeurig en er wordt geen echt model aangeroepen. Dit is dus
oefenen: het telt niet als bewijs en mag vaker. Wat een willekeurige handelaar verdient
of verliest zegt niets, en staat daarom nergens: de lat wordt uitgerekend om te zien of
dat kan, maar van de uitkomst komt alleen in het verslag dát ze er is.
"""

from __future__ import annotations

import math
from datetime import date
from pathlib import Path
from typing import Callable, Sequence

from ..kern import Vraag, Waarneming, vaste_json
from . import lat, naspelen
from .deelnemers import A1, A2, Deelnemer
from .markten import Markt
from .model import NepModel, bovengrens_tokens
from .oefenen import AlGeoefend, beoordeel, controleer_herhaling, is_gevraagd, posten_van, willekeurig_antwoord
from .oefenen import vast as vast_oefenen
from .samenvoegen import HERHALINGEN

ARENA = "generale"
ONDERWERP = "generale repetitie van het naspelen"  # de keuzes, in het logboek vóór de repetitie
ONDERWERP_UITSLAG = "uitslag van de generale repetitie"
ONDERBREEK_NA = 300  # na zoveel vragen stopt de eerste run met opzet
VERSLAG = "generale.json"


def vast() -> dict:
    """De keuzes die vóór de repetitie in het logboek staan en waar de code zich aan houdt."""
    return {
        **vast_oefenen(),
        "onderbreek_na": ONDERBREEK_NA,
        "harde_afbreking": (
            "na de eerste stop breekt een run met opzet hard af terwijl de eerstvolgende vraag bij het model ligt; "
            "de run daarna handelt die vraag af zoals het naspelen voorschrijft"
        ),
        "naspelen": naspelen.vast(),
    }


class _Stroomuitval(BaseException):
    """Een run die hard afbreekt terwijl een vraag bij het model ligt. Geen gewone fout: niets ruimt nog op."""


class _ValtUit:
    """Een model waarbij de stekker eruit gaat zodra het een vraag krijgt."""

    def __init__(self, naam: str):
        self.naam = naam

    def prompt_tokens(self, vraag: Vraag) -> int:
        return bovengrens_tokens(vraag)

    def stel(self, vraag: Vraag, max_uitvoer: int):
        raise _Stroomuitval()


def _inhoud(pad: Path) -> bytes | None:
    """Wat er in een bestand staat, of ``None`` als het er niet is."""
    return pad.read_bytes() if pad.exists() else None


def _eindig(inhoud) -> bool:
    """Staat er in deze uitslag nergens een getal dat geen getal is?"""
    if isinstance(inhoud, dict):
        return all(_eindig(waarde) for waarde in inhoud.values())
    if isinstance(inhoud, (list, tuple)):
        return all(_eindig(waarde) for waarde in inhoud)
    return not isinstance(inhoud, float) or math.isfinite(inhoud)


def _lat_is_uit_te_rekenen(stuk: lat.Stuk) -> list[str]:
    """Reken de lat uit en ga na dat ze compleet is. De getallen zelf gaan nergens heen."""
    try:
        uitslag = lat.lat([stuk])
    except (lat.LatFout, ValueError, ZeroDivisionError) as fout:
        return [f"de lat is niet uit te rekenen: {fout}"]
    problemen = []
    if len(uitslag["punten"]) != 6 or any(not isinstance(punt["gehaald"], bool) for punt in uitslag["punten"].values()):
        problemen.append("de lat heeft niet zes punten met elk een oordeel")
    if uitslag["oordeel"] not in (lat.GEEN_OORDEEL, lat.GEHAALD, lat.NIET_GEHAALD):
        problemen.append("de lat geeft geen geldig oordeel")
    if not _eindig(uitslag):
        problemen.append("in de lat staat een getal dat geen getal is")
    return problemen


def repeteer(
    markten: Sequence[Markt],
    uit: str | Path,
    *,
    eerste: date,
    laatste: date,
    eurusd: Sequence[Waarneming],
    deelnemers: Sequence[Deelnemer] = (A1, A2),
    antwoord: Callable[[Vraag, int], str | None] = willekeurig_antwoord,
    onderbreek_na: int = ONDERBREEK_NA,
    apart_proces: bool = True,
    willekeurige_handelaren: int = lat.WILLEKEURIGE_HANDELAREN,
) -> dict:
    """Laat elke deelnemer het oude jaar naspelen met de code van het naspelen en reken alles na.

    ``markten`` hebben alleen koersen die hier gebruikt mogen worden: wie op een oud jaar
    oefent, geeft ze zonder kluis. In ``uit`` komen per deelnemer het kasboek, het
    antwoordenboek en de logbestanden van de run, en het verslag.
    """
    uit = Path(uit)
    if uit.exists() and any(uit.iterdir()):
        raise AlGeoefend(f"{uit} is niet leeg: een repetitie begint in een lege map")
    uit.mkdir(parents=True, exist_ok=True)
    tot = {markt.naam: laatste for markt in markten}
    zoals_vastgelegd = (
        antwoord is willekeurig_antwoord
        and onderbreek_na == ONDERBREEK_NA
        and willekeurige_handelaren == lat.WILLEKEURIGE_HANDELAREN
    )

    def speel(deelnemer: Deelnemer, *, valt_uit: bool = False, **keuzes) -> naspelen.Nagespeeld:
        return naspelen.naspeel(
            markten,
            deelnemer,
            uit,
            eerste=eerste,
            laatste=tot,
            maak_model=(lambda wie: _ValtUit(wie.model)) if valt_uit else (lambda wie: NepModel(wie.model, antwoord)),
            eurusd=eurusd,
            arena=ARENA,
            apart_proces=apart_proces,
            willekeurige_handelaren=willekeurige_handelaren,
            **keuzes,
        )

    per_deelnemer, stukken = {}, {}
    for deelnemer in deelnemers:
        waar = naspelen.paden(uit, ARENA, deelnemer.naam)
        post = f"{deelnemer.naam}-{ARENA}"

        # 1. De eerste run stopt met opzet, netjes vóór een nieuwe vraag.
        onderbreking = []
        try:
            speel(deelnemer, max_vragen=onderbreek_na)
            onderbroken = False
        except naspelen.Onderbroken:
            onderbroken = True
        na_eerste_run = len(posten_van(waar["kasboek"], post))
        if onderbroken and na_eerste_run != HERHALINGEN * onderbreek_na:
            onderbreking.append(f"de eerste run stopte na {na_eerste_run} posten en niet na {HERHALINGEN * onderbreek_na}")

        # 2. De tweede run breekt hard af, midden in de eerstvolgende vraag.
        uitval = []
        merkteken = waar["boek"].with_name(waar["boek"].name + ".onderweg")
        voor = _inhoud(waar["kasboek"]), _inhoud(waar["boek"])
        try:
            speel(deelnemer, valt_uit=True)
            uitgevallen = False
        except _Stroomuitval:
            uitgevallen = True
        if onderbroken and not uitgevallen:
            uitval.append("de tweede run brak niet af, terwijl er nog vragen te stellen waren")
        if uitgevallen and not merkteken.exists():
            uitval.append("na de harde afbreking ligt er geen merkteken van de vraag die bij het model lag")
        if (_inhoud(waar["kasboek"]), _inhoud(waar["boek"])) != voor:
            uitval.append("de run die hard afbrak veranderde het kasboek of het antwoordenboek")

        # 3. De derde run gaat verder en maakt het jaar af.
        klaar = speel(deelnemer)
        gevraagd = sum(is_gevraagd(stap) for spel in klaar.spellen for stap in spel.uitkomst.stappen)
        uit_het_boek = sum(spel.uit_het_boek for spel in klaar.spellen)
        afgehandeld = [stap for spel in klaar.spellen for stap in spel.uitkomst.stappen if naspelen.is_afgebroken(stap)]
        if not onderbroken and gevraagd > onderbreek_na:
            onderbreking.append(f"de eerste run stopte niet, terwijl er {gevraagd} vragen zijn")
        if uit_het_boek * HERHALINGEN != na_eerste_run:
            onderbreking.append("de run die verderging haalde niet precies de vragen van de eerste run uit het boek")
        if sum(spel.gesteld for spel in klaar.spellen) + uit_het_boek + len(afgehandeld) != gevraagd:
            onderbreking.append("de runs samen stelden niet elke vraag precies één keer")
        if len(afgehandeld) != int(uitgevallen) or (klaar.afgehandeld is not None) != uitgevallen:
            uitval.append(f"{len(afgehandeld)} vragen tellen als afgebroken, na {int(uitgevallen)} harde afbreking")
        for stap in afgehandeld:
            verslag = stap["model"]
            if any(antwoord["tekst"] is not None for antwoord in verslag["antwoorden"]):
                uitval.append("de afgebroken vraag kreeg toch een antwoord")
            if abs(verslag["dollar"] - verslag["hoogstens_dollar"]) > 1e-9:
                uitval.append("voor de afgebroken vraag is niet het hoogste bedrag geboekt")
            if stap["besluit"]["doel"] is not None:
                uitval.append("de afgebroken vraag gaf toch een voorstel")
        if merkteken.exists():
            uitval.append("het merkteken ligt er nog nadat de vraag is afgehandeld")

        # 4. De vierde run rekent alleen na.
        voor = _inhoud(waar["kasboek"]), _inhoud(waar["boek"])
        opnieuw = speel(deelnemer, mag_vragen=False)
        narekenen = [
            probleem
            for eerst, weer in zip(klaar.spellen, opnieuw.spellen)
            for probleem in controleer_herhaling(eerst, weer)
        ]
        if naspelen.afdruk(opnieuw.spellen) != naspelen.afdruk(klaar.spellen):
            narekenen.append("narekenen gaf een andere vingerafdruk dan de run zelf")
        if (_inhoud(waar["kasboek"]), _inhoud(waar["boek"])) != voor:
            narekenen.append("narekenen veranderde het kasboek of het antwoordenboek")
        if opnieuw.gestopt != klaar.gestopt:
            narekenen.append("narekenen zette het naspelen op een andere dag stil dan de run zelf")
        try:
            if lat.lat([opnieuw.stuk]) != lat.lat([klaar.stuk]):
                narekenen.append("narekenen gaf een andere lat dan de run zelf")
        except (lat.LatFout, ValueError, ZeroDivisionError):
            pass  # dat de lat niet uit te rekenen is, meldt de controle hieronder

        controles, kosten = naspelen.controles(klaar)
        controles["afgebroken_en_verdergegaan_zonder_iets_opnieuw_te_vragen"] = beoordeel(onderbreking)
        controles["hard_afgebroken_tijdens_een_vraag_telt_als_geen_antwoord_met_het_hoogste_bedrag"] = beoordeel(uitval)
        controles["narekenen_uit_het_antwoordenboek_geeft_hetzelfde"] = beoordeel(sorted(set(narekenen)))
        controles["de_lat_is_uit_te_rekenen"] = beoordeel(_lat_is_uit_te_rekenen(klaar.stuk))
        kosten = {("verzonnen_" + sleutel if sleutel in ("dollar", "euro") else sleutel): waarde for sleutel, waarde in kosten.items()}
        per_deelnemer[deelnemer.naam] = {
            "model": deelnemer.model,
            "post": post,
            "markten": {spel.markt.naam: naspelen.tel(spel) for spel in klaar.spellen},
            "kosten": kosten,
            "eerste_run_gestopt_na_vragen": onderbreek_na if onderbroken else None,
            "tweede_run_brak_hard_af": uitgevallen,
            "controles": controles,
            "werkt": all(controle["klopt"] for controle in controles.values()),
        }
        stukken[deelnemer.naam] = klaar.stuk

    onderling = []
    if len(deelnemers) > 1:
        try:
            if not _eindig(lat.onderling([stukken[deelnemers[0].naam]], [stukken[deelnemers[1].naam]])):
                onderling.append("in de vergelijking staat een getal dat geen getal is")
        except (lat.LatFout, ValueError) as fout:
            onderling.append(f"de vergelijking is niet uit te rekenen: {fout}")
    verslag = {
        "arena": ARENA,
        "eerste": eerste.isoformat(),
        "laatste": laatste.isoformat(),
        "vast": vast() if zoals_vastgelegd else None,  # None: een proef met andere keuzes dan in het logboek
        "apart_proces": apart_proces,
        "deelnemers": per_deelnemer,
        "de_deelnemers_zijn_onderling_te_vergelijken": beoordeel(onderling),
    }
    verslag["werkt"] = not onderling and all(deel["werkt"] for deel in per_deelnemer.values())
    verslag["samenvatting"] = samenvatting(verslag)
    (uit / VERSLAG).write_bytes(vaste_json(verslag) + b"\n")
    return verslag


def samenvatting(verslag: dict) -> str:
    regels = [
        f"Generale repetitie van het naspelen op {verslag['eerste']} tot en met {verslag['laatste']}, met een nepmodel "
        "dat willekeurig antwoordt. Geen echt model, geen bewijs, geen rendement."
    ]
    for naam, deel in verslag["deelnemers"].items():
        regels.append(f"  {naam} (met het tarief en de plafonds van {deel['model']}; de kosten zijn verzonnen):")
        telling = {"markten": deel["markten"], "controles": deel["controles"], "kosten": {
            **deel["kosten"], "dollar": deel["kosten"]["verzonnen_dollar"]
        }}
        regels += naspelen.regels_van_de_telling(telling)
        if deel["eerste_run_gestopt_na_vragen"] is not None:
            regels.append(f"    de eerste run stopte met opzet na {deel['eerste_run_gestopt_na_vragen']} vragen")
        if deel["tweede_run_brak_hard_af"]:
            regels.append("    de tweede run brak met opzet hard af terwijl de volgende vraag bij het model lag")
    onderling = verslag["de_deelnemers_zijn_onderling_te_vergelijken"]
    if len(verslag["deelnemers"]) > 1:
        regels.append(
            "  klopt: de deelnemers zijn onderling te vergelijken"
            if onderling["klopt"]
            else "  KLOPT NIET: de deelnemers zijn onderling te vergelijken: " + "; ".join(onderling["problemen"])
        )
    regels.append(f"  De opstelling werkt: {'ja' if verslag['werkt'] else 'NEE'}")
    return "\n".join(regels)
