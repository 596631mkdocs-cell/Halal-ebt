"""Arena 2: oefenen op een oud jaar, met een nepmodel dat willekeurig antwoordt.

De handelaar speelt per markt een oud jaar na in de tijdmachine. Het nepmodel vult het
formulier in met willekeurige getallen. Dat laat alleen zien of de opstelling werkt: de
handelaar in zijn eigen proces, de modelkamer met haar kasboek, het antwoordenboek en de
bewakers. Er wordt geen echt model aangeroepen en niets hiervan telt als bewijs.

Wat een willekeurige handelaar verdient of verliest, zegt niets. Het wordt daarom nergens
afgedrukt of weggeschreven: het verslag bestaat uit aantallen en uit controles die
kloppen of niet. Elke controle rekent in het hoofdproces na wat de handelaar in zijn
eigen proces deed, uit de koersen en de antwoorden zelf.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Callable, Sequence

from ..kern import Koers, Vraag, tijd_naar_tekst, vaste_json, vingerafdruk
from ..tijdmachine import Uitkomst, speel
from .deelnemers import A1, A2, Deelnemer
from .dossier import LAATSTE_BESLUITEN, OPDRACHT, stel_op
from .formulier import lees_of_niets
from .handelaar import DREMPEL
from .kostenteller import Kostenteller
from .markten import HANDELAAR, Markt, dag_van
from .model import Antwoordenboek, Modelkamer, NepModel
from .samenvoegen import HERHALINGEN, MIN_EENS, Samengevoegd, voeg_samen

ARENA = "oefenen"
ONDERWERP = "oefenen op een oud jaar"  # de keuzes, in het logboek vóór het oefenen
ONDERWERP_UITSLAG = "uitslag van het oefenen"
JAAR = 2022  # het laatste jaar dat voor alle vier de markten in de ontwikkelperiode valt
ZAAD = "oefenen, vastgelegd op 8 december 2026"
EEN_OP_GEEN_ANTWOORD = 20  # één op de twintig herhalingen krijgt geen antwoord
EEN_OP_ONGELDIG = 10  # van de rest is één op de tien geen geldig formulier
KASBOEK = "kasboek-oefenen.jsonl"
VERSLAG = "oefenen.json"
MAX_GEMELD = 5  # zoveel problemen per controle komen in het verslag; het aantal staat erbij

_SECONDE = timedelta(seconds=1)
_RAND = 1e-6  # zo dicht bij de drempel van 10 punten kan afronding de doorslag geven


def vast() -> dict:
    """De keuzes die vóór het oefenen in het logboek staan en waar de code zich aan houdt."""
    return {
        "jaar": JAAR,
        "zaad": ZAAD,
        "een_op_geen_antwoord": EEN_OP_GEEN_ANTWOORD,
        "een_op_ongeldig": EEN_OP_ONGELDIG,
    }


class AlGeoefend(RuntimeError):
    """In deze map staat al een oefening. Oefenen begint in een lege map."""


def willekeurig_antwoord(vraag: Vraag, nummer: int) -> str | None:
    """Het antwoord van het nepmodel op herhaling ``nummer``: willekeurig, maar bij dezelfde vraag altijd hetzelfde.

    Het volgt uit de SHA-256 van "zaad|vingerafdruk van de vraag|nummer". Soms komt er
    geen antwoord en soms een antwoord dat geen formulier is, zodat ook die paden
    gelopen worden.
    """
    worp = hashlib.sha256(f"{ZAAD}|{vraag.afdruk()}|{nummer}".encode("utf-8")).digest()
    geen, ongeldig, positie, zekerheid = (int.from_bytes(worp[plek : plek + 4], "big") for plek in (0, 4, 8, 12))
    if geen % EEN_OP_GEEN_ANTWOORD == 0:
        return None
    if ongeldig % EEN_OP_ONGELDIG == 0:
        return "Ik weet het niet."
    return (
        f"POSITIE: {positie % 101}\nZEKERHEID: {zekerheid % 101}\n"
        "REDEN: Een willekeurig antwoord van het nepmodel.\nWEERLEGGING: Dit antwoord betekent niets."
    )


@dataclass
class Spel:
    """Eén markt van één deelnemer, één keer nagespeeld."""

    markt: Markt
    uitkomst: Uitkomst
    koersen: list[Koers]  # de handelsdagen van de periode
    gesteld: int  # zoveel vragen gingen in deze run echt naar het model
    uit_het_boek: int  # en zoveel kwamen uit het antwoordenboek


def speel_markt(
    markt: Markt,
    deelnemer: Deelnemer,
    teller: Kostenteller,
    post: str,
    boekpad: str | Path,
    eerste: date,
    laatste: date,
    *,
    antwoord: Callable[[Vraag, int], str | None] = willekeurig_antwoord,
    apart_proces: bool = True,
    logpad: str | Path | None = None,
) -> Spel:
    """Speel één markt na met het nepmodel, op de post en met het maximum aan uitvoer van de deelnemer.

    De kosten van een besluit vallen in de kalendermaand van de handelsdag waar het
    besluit bij hoort. Daarom loopt de klok van de modelkamer hier mee met de wereld.
    """
    wereld = markt.wereld(eerste, laatste)
    model = NepModel(deelnemer.model, antwoord)
    kamer = Modelkamer(model, teller, post, max_uitvoer=deelnemer.max_uitvoer, klok=lambda: wereld.nu - _SECONDE)
    boek = Antwoordenboek(boekpad, kamer)
    uitkomst = speel(
        wereld,
        HANDELAAR,
        markt.instellingen(),
        apart_proces=apart_proces,
        logpad=logpad,
        verboden_paden=markt.veld.verboden_paden,
        model=boek,
    )
    return Spel(markt, uitkomst, markt.dagen(eerste, laatste), len(model.gesteld), boek.uit_het_boek)


# ------------------------------------------------------------------------ narekenen


def is_gevraagd(stap: dict) -> bool:
    """Is bij deze stap een vraag echt gesteld (en niet tegengehouden door het plafond)?"""
    return "model" in stap and not stap["model"]["melding"]


def samengevoegd(stap: dict) -> Samengevoegd:
    """Wat de vaste afspraken van de antwoorden bij deze stap maken, nagerekend uit de teksten."""
    formulieren = []
    for antwoord in stap["model"]["antwoorden"][:HERHALINGEN]:
        tekst = antwoord.get("tekst")
        formulieren.append(lees_of_niets(tekst)[0] if isinstance(tekst, str) else None)
    formulieren += [None] * (HERHALINGEN - len(formulieren))
    return voeg_samen(formulieren)


def controleer_vragen(spel: Spel) -> list[str]:
    """Op elke handelsdag van de markt precies één vraag: de vaste opdracht, vijf keer."""
    stappen = spel.uitkomst.stappen
    if len(stappen) != len(spel.koersen):
        return [f"{len(stappen)} stappen op {len(spel.koersen)} handelsdagen"]
    problemen = []
    opdracht = vingerafdruk(OPDRACHT.encode("utf-8"))
    for stap, koers in zip(stappen, spel.koersen):
        dag = dag_van(koers).isoformat()
        if stap["nu"] != tijd_naar_tekst(koers.tijd):
            problemen.append(f"{dag}: de stap valt op {stap['nu']} en niet op het slot van die dag")
        elif "model" not in stap:
            problemen.append(f"{dag}: er is geen vraag gesteld")
        elif stap["model"]["melding"]:
            problemen.append(f"{dag}: de vraag is tegengehouden ({stap['model']['melding']})")
        elif stap["model"]["vraag"]["opdracht"] != opdracht or stap["model"]["vraag"]["herhalingen"] != HERHALINGEN:
            problemen.append(f"{dag}: de vraag is niet de vaste opdracht met {HERHALINGEN} herhalingen")
        elif len(stap["model"]["antwoorden"]) != HERHALINGEN:
            problemen.append(f"{dag}: {len(stap['model']['antwoorden'])} antwoorden in plaats van {HERHALINGEN}")
    return problemen


def controleer_dossiers(spel: Spel) -> list[str]:
    """Het dossier dat het model kreeg is letter voor letter wat uit de koersen tot en met die dag volgt.

    Het hoofdproces stelt het dossier zelf nog eens op: uit zijn eigen koersen, de
    positie in de wereld en de besluiten tot dan toe. Een koers van een latere dag, een
    verkeerde positie of een vergeten besluit geeft een ander dossier.
    """
    markt = spel.markt
    sloten = [(dag_van(koers), koers.slot) for koers in markt.koersen]
    if any(niet_later >= later for (niet_later, _), (later, _) in zip(sloten, sloten[1:])):
        return [f"de koersen van {markt.naam} hebben twee koersen op één dag"]
    plek = {koers.tijd: nummer for nummer, koers in enumerate(markt.koersen)}
    problemen, besluiten = [], []
    for stap, koers, stand in zip(spel.uitkomst.stappen, spel.koersen, spel.uitkomst.verloop):
        if "model" not in stap:
            continue
        vandaag = dag_van(koers)
        verwacht = stel_op(
            sloten[: plek[koers.tijd] + 1],
            markt=markt.regel_in_dossier,
            kosten_per_kant=markt.kosten_per_kant,
            positie=min(1.0, max(0.0, stand.belegd)),
            laatste_besluiten=besluiten,
            wachtdagen=markt.wachtdagen,
        )
        if stap["model"]["vraag"]["dossier"] != verwacht:
            problemen.append(f"{vandaag}: het dossier is niet wat uit de koersen tot en met die dag volgt")
        besluiten.insert(0, (vandaag, samengevoegd(stap).positie))
        del besluiten[LAATSTE_BESLUITEN:]
    return problemen


def controleer_besluiten(spel: Spel) -> list[str]:
    """Het besluit van de handelaar is wat de vaste afspraken van de vijf antwoorden maken."""
    instrument = spel.markt.naam
    problemen = []
    for stap, koers, stand in zip(spel.uitkomst.stappen, spel.koersen, spel.uitkomst.verloop):
        if "model" not in stap:
            continue
        dag, besluit, samen = dag_van(koers).isoformat(), stap["besluit"], samengevoegd(stap)
        if samen.positie is None:
            if besluit["doel"] is not None:
                problemen.append(f"{dag}: een voorstel zonder groep van {MIN_EENS} antwoorden die het eens zijn")
            continue
        verschil = abs(samen.positie - stand.belegd)
        mag_doel, mag_niets = verschil > DREMPEL - _RAND, verschil < DREMPEL + _RAND
        if besluit["doel"] is None and not mag_niets:
            problemen.append(f"{dag}: geen voorstel, terwijl de wijziging boven de drempel ligt")
        elif besluit["doel"] is not None and not mag_doel:
            problemen.append(f"{dag}: een voorstel voor een wijziging onder de drempel")
        elif besluit["doel"] is not None and besluit["doel"] != {instrument: samen.positie}:
            problemen.append(f"{dag}: het voorstel is niet de middelste positie van de geldige antwoorden")
        elif besluit["zekerheid"] != samen.zekerheid or besluit["weerlegging"] != samen.weerlegging:
            problemen.append(f"{dag}: de zekerheid of de weerlegging is niet die van de antwoorden")
    return problemen


def controleer_uitvoering(spel: Spel) -> list[str]:
    """De bewakers en de uitvoering: geen short, geen hefboom, een latere koers, de wachttijd en de kosten."""
    markt, uitkomst = spel.markt, spel.uitkomst
    problemen = []
    for stap in uitkomst.stappen:
        if not stap["oordeel"]["akkoord"]:
            problemen.append(f"{stap['nu']}: de bewakers weigerden een voorstel ({stap['oordeel']['reden']})")
    for stand in uitkomst.verloop:
        if not -1e-9 <= stand.belegd <= 1.0 + 1e-9:
            problemen.append(f"{tijd_naar_tekst(stand.tijd)}: de positie ligt buiten 0 tot 100 procent")
    bij_tijd = {koers.tijd: koers for koers in markt.koersen}
    tijden = [koers.tijd for koers in markt.koersen]
    stuks, vorige = 0.0, None
    for uitvoering in uitkomst.uitvoeringen:
        wanneer = tijd_naar_tekst(uitvoering.tijd)
        koers = bij_tijd.get(uitvoering.tijd)
        if koers is None:
            problemen.append(f"{wanneer}: een order op een moment zonder koers")
            continue
        if not uitvoering.besloten_op < uitvoering.tijd:
            problemen.append(f"{wanneer}: uitgevoerd tegen een koers die er bij het besluit al was")
        if markt.veld.uitvoerprijs == "slot":
            prijs_klopt = uitvoering.prijs == koers.slot
        else:
            prijs_klopt = uitvoering.prijs == koers.open and koers.opent >= uitvoering.besloten_op
        if not prijs_klopt:
            problemen.append(f"{wanneer}: de prijs is niet de eerstvolgende koers na het besluit")
        if abs(uitvoering.kosten - abs(uitvoering.waarde) * markt.kosten_per_kant) > 1e-9 * max(1.0, abs(uitvoering.waarde)):
            problemen.append(f"{wanneer}: de kosten zijn niet die van deze markt")
        stuks += uitvoering.stuks
        if stuks < -1e-9:
            problemen.append(f"{wanneer}: er is meer verkocht dan er was")
        if vorige is not None and markt.wachtdagen:
            tussen = sum(1 for tijd in tijden if vorige < tijd <= uitvoering.tijd)
            if tussen < markt.wachtdagen:
                problemen.append(f"{wanneer}: een order binnen {markt.wachtdagen} handelsdagen na de vorige")
        vorige = uitvoering.tijd
    return problemen


def posten_van(pad: Path, post: str) -> list[dict]:
    if not pad.exists():
        return []
    regels = [json.loads(regel) for regel in pad.read_text(encoding="utf-8").splitlines() if regel.strip()]
    return [regel for regel in regels if regel["speler"] == post]


def controleer_kasboek(pad: str | Path, post: str, spellen: Sequence[Spel], plafond: float) -> tuple[list[str], dict]:
    """Het kasboek telt elke aanroep één keer, in de nagespeelde maand, en blijft onder het maandplafond."""
    pad = Path(pad)
    posten = posten_van(pad, post)
    gevraagd = [stap for spel in spellen for stap in spel.uitkomst.stappen if is_gevraagd(stap)]
    aantal = sum(len(stap["model"]["antwoorden"]) for stap in gevraagd)
    bedrag = sum(stap["model"]["dollar"] for stap in gevraagd)
    per_maand: dict[str, float] = {}
    for regel in posten:
        per_maand[regel["tijd"][:7]] = per_maand.get(regel["tijd"][:7], 0.0) + regel["dollar"]
    gespeeld = {dag_van(koers).isoformat()[:7] for spel in spellen for koers in spel.koersen}

    problemen = []
    if len(posten) != aantal:
        problemen.append(f"{len(posten)} posten in het kasboek op {aantal} aanroepen")
    if abs(sum(regel["dollar"] for regel in posten) - bedrag) > 1e-9:
        problemen.append("het kasboek telt een ander bedrag dan de verslagen van de modelkamer")
    for maand in sorted(set(per_maand) - gespeeld):
        problemen.append(f"kosten geboekt in {maand}, een maand die niet is nagespeeld")
    for maand, som in sorted(per_maand.items()):
        if som > plafond + 1e-12:
            problemen.append(f"{maand}: {som:.4f} dollar ligt boven het maandplafond van {plafond:.2f}")
    opnieuw = Kostenteller(pad, {post: plafond})
    for spel in spellen:
        for koers in spel.koersen[:1] + spel.koersen[-1:]:
            maand = dag_van(koers).isoformat()[:7]
            if abs(opnieuw.uitgegeven(post, koers.tijd - _SECONDE) - per_maand.get(maand, 0.0)) > 1e-9:
                problemen.append(f"{maand}: het kasboek telt na opnieuw laden een ander bedrag")
    cijfers = {
        "posten": len(posten),
        "verzonnen_dollar": sum(per_maand.values()),
        "duurste_maand_dollar": max(per_maand.values(), default=0.0),
        "maandplafond_dollar": plafond,
    }
    return sorted(set(problemen)), cijfers


def kern(spel: Spel) -> list[tuple]:
    """Wat twee runs gelijk moeten hebben: per stap het moment, de ketting van het zicht, het besluit en het oordeel."""
    return [(stap["nu"], stap["dossier"], stap["besluit"], stap["oordeel"]) for stap in spel.uitkomst.stappen]


def controleer_herhaling(eerst: Spel, opnieuw: Spel) -> list[str]:
    """Een tweede keer naspelen vraagt niets opnieuw: alles komt uit het antwoordenboek en geeft hetzelfde."""
    problemen = []
    if opnieuw.gesteld:
        problemen.append(f"{opnieuw.gesteld} vragen zijn bij de tweede keer opnieuw aan het model gesteld")
    if opnieuw.uit_het_boek != sum(is_gevraagd(stap) for stap in eerst.uitkomst.stappen):
        problemen.append("niet elke vraag van de eerste keer kwam bij de tweede keer uit het boek")
    if kern(eerst) != kern(opnieuw):
        problemen.append("de tweede keer gaf andere besluiten dan de eerste")
    if eerst.uitkomst.uitvoeringen != opnieuw.uitkomst.uitvoeringen:
        problemen.append("de tweede keer gaf andere orders dan de eerste")
    return problemen


def tel(spel: Spel) -> dict:
    """De aantallen van één markt. Geen waarde van de rekening en geen rendement."""
    gevraagd = [stap for stap in spel.uitkomst.stappen if is_gevraagd(stap)]
    teksten = [antwoord.get("tekst") for stap in gevraagd for antwoord in stap["model"]["antwoorden"]]
    samen = [samengevoegd(stap) for stap in gevraagd]
    return {
        "handelsdagen": len(spel.koersen),
        "vragen": len(gevraagd),
        "antwoorden": len(teksten),
        "geen_antwoord": sum(tekst is None for tekst in teksten),
        "geldige_formulieren": sum(deel.geldig for deel in samen),
        "groep_van_drie": sum(deel.positie is not None for deel in samen),
        "geen_groep": sum(deel.positie is None for deel in samen),
        "voorstellen": sum(stap["besluit"]["doel"] is not None for stap in spel.uitkomst.stappen),
        "orders": len(spel.uitkomst.uitvoeringen),
    }


# ------------------------------------------------------------------------- de arena


def beoordeel(problemen: Sequence[str]) -> dict:
    return {"klopt": not problemen, "aantal_problemen": len(problemen), "problemen": list(problemen[:MAX_GEMELD])}


def oefen(
    markten: Sequence[Markt],
    uit: str | Path,
    *,
    eerste: date,
    laatste: date,
    deelnemers: Sequence[Deelnemer] = (A1, A2),
    antwoord: Callable[[Vraag, int], str | None] = willekeurig_antwoord,
    apart_proces: bool = True,
) -> dict:
    """Laat elke deelnemer elke markt naspelen met het nepmodel en reken alles na.

    ``markten`` hebben alleen koersen die hier gebruikt mogen worden: wie op een oud
    jaar oefent, geeft ze zonder kluis. Per deelnemer loopt elke markt twee keer: de
    tweede keer moet alles uit het antwoordenboek komen. In ``uit`` komen het kasboek, de
    antwoordenboeken, de logbestanden van de runs en het verslag.
    """
    uit = Path(uit)
    if uit.exists() and any(uit.iterdir()):
        raise AlGeoefend(f"{uit} is niet leeg: oefenen begint in een lege map")
    uit.mkdir(parents=True, exist_ok=True)
    posten = {deelnemer.naam: f"{deelnemer.naam}-{ARENA}" for deelnemer in deelnemers}
    teller = Kostenteller(uit / KASBOEK, {posten[deelnemer.naam]: deelnemer.maandplafond for deelnemer in deelnemers})

    per_deelnemer, kernen = {}, {}
    for deelnemer in deelnemers:
        post, boekpad = posten[deelnemer.naam], uit / f"boek-{ARENA}-{deelnemer.naam}.jsonl"
        spellen = [
            speel_markt(
                markt, deelnemer, teller, post, boekpad, eerste, laatste, antwoord=antwoord, apart_proces=apart_proces,
                logpad=uit / f"run-{ARENA}-{deelnemer.naam}-{markt.naam}.jsonl",
            )
            for markt in markten
        ]
        na_eerste_keer = len(posten_van(uit / KASBOEK, post))
        opnieuw = [
            speel_markt(markt, deelnemer, teller, post, boekpad, eerste, laatste, antwoord=antwoord, apart_proces=apart_proces)
            for markt in markten
        ]

        herhaling = [probleem for eerst, weer in zip(spellen, opnieuw) for probleem in controleer_herhaling(eerst, weer)]
        if len(posten_van(uit / KASBOEK, post)) != na_eerste_keer:
            herhaling.append("de tweede keer schreef nieuwe posten in het kasboek")
        kasboek, kosten = controleer_kasboek(uit / KASBOEK, post, spellen, deelnemer.maandplafond)

        def alle(controle: Callable[[Spel], list[str]]) -> dict:
            return beoordeel([f"{spel.markt.naam}, {probleem}" for spel in spellen for probleem in controle(spel)])

        controles = {
            "elke_handelsdag_een_vraag_met_vijf_antwoorden": alle(controleer_vragen),
            "dossier_is_wat_op_die_dag_bekend_was": alle(controleer_dossiers),
            "besluit_volgt_uit_de_vijf_antwoorden": alle(controleer_besluiten),
            "bewakers_en_uitvoering": alle(controleer_uitvoering),
            "kasboek_klopt_en_blijft_onder_het_maandplafond": beoordeel(kasboek),
            "tweede_keer_komt_alles_uit_het_boek": beoordeel(herhaling),
        }
        per_deelnemer[deelnemer.naam] = {
            "model": deelnemer.model,
            "post": post,
            "markten": {spel.markt.naam: tel(spel) for spel in spellen},
            "kosten": kosten,
            "controles": controles,
            "werkt": all(controle["klopt"] for controle in controles.values()),
        }
        kernen[deelnemer.naam] = [kern(spel) for spel in spellen]

    # Het nepmodel antwoordt voor elke deelnemer hetzelfde. Dan horen ook de besluiten gelijk te zijn.
    eerste_naam = deelnemers[0].naam
    ongelijk = [f"{naam} besloot anders dan {eerste_naam}" for naam in kernen if kernen[naam] != kernen[eerste_naam]]
    verslag = {
        "arena": ARENA,
        "eerste": eerste.isoformat(),
        "laatste": laatste.isoformat(),
        "zaad": ZAAD,
        "apart_proces": apart_proces,
        "deelnemers": per_deelnemer,
        "gelijke_antwoorden_geven_gelijke_besluiten": beoordeel(ongelijk),
    }
    verslag["werkt"] = not ongelijk and all(deel["werkt"] for deel in per_deelnemer.values())
    verslag["samenvatting"] = samenvatting(verslag)
    (uit / VERSLAG).write_bytes(vaste_json(verslag) + b"\n")
    return verslag


def duizend(aantal: int) -> str:
    return f"{aantal:,}".replace(",", ".")


def in_dollar(bedrag: float) -> str:
    return f"{bedrag:.2f}".replace(".", ",")


def samenvatting(verslag: dict) -> str:
    regels = [
        f"Oefenen op {verslag['eerste']} tot en met {verslag['laatste']} met een nepmodel dat willekeurig antwoordt. "
        "Geen echt model, geen bewijs, geen rendement."
    ]
    for naam, deel in verslag["deelnemers"].items():
        kosten = deel["kosten"]
        regels.append(f"  {naam} (met het tarief en het plafond van {deel['model']}):")
        for markt, cijfers in deel["markten"].items():
            regels.append(
                f"    {markt}: {cijfers['handelsdagen']} handelsdagen, {cijfers['vragen']} vragen, "
                f"{duizend(cijfers['antwoorden'])} antwoorden waarvan {duizend(cijfers['geldige_formulieren'])} een geldig "
                f"formulier; {cijfers['groep_van_drie']} keer een groep van drie, {cijfers['voorstellen']} voorstellen, "
                f"{cijfers['orders']} orders"
            )
        regels.append(
            f"    verzonnen modelkosten: {in_dollar(kosten['verzonnen_dollar'])} dollar in {duizend(kosten['posten'])} posten; "
            f"de duurste maand {in_dollar(kosten['duurste_maand_dollar'])} dollar, het maandplafond is "
            f"{in_dollar(kosten['maandplafond_dollar'])}"
        )
        for controle, oordeel in deel["controles"].items():
            tekst = controle.replace("_", " ")
            if oordeel["klopt"]:
                regels.append(f"    klopt: {tekst}")
            else:
                regels.append(f"    KLOPT NIET: {tekst} ({oordeel['aantal_problemen']} problemen)")
                regels += [f"      {probleem}" for probleem in oordeel["problemen"]]
    gelijk = verslag["gelijke_antwoorden_geven_gelijke_besluiten"]
    if len(verslag["deelnemers"]) > 1:
        regels.append(
            "  klopt: gelijke antwoorden geven gelijke besluiten"
            if gelijk["klopt"]
            else "  KLOPT NIET: gelijke antwoorden geven gelijke besluiten: " + "; ".join(gelijk["problemen"])
        )
    regels.append(f"  De opstelling werkt: {'ja' if verslag['werkt'] else 'NEE'}")
    return "\n".join(regels)
