"""Leg een ronde uurregels vast (voorregistratie-md + hypothese + inrichting + poging) en, met ``uitkomst``, de uitkomsten.

    PYTHONPATH=src python onderzoek/ronde_uur_vastleggen.py vastleggen spec.json
    PYTHONPATH=src python onderzoek/ronde_uur_vastleggen.py uitkomst zeef-uitvoer.jsonl
spec: {"datum", "metaal", "csv", "rekensom" (pad + samenvatting), "aantal", "regels": {naam: [slug, tekst]}, "extra"}
"""
import hashlib
import json
import sys

from halal_ebt.logboek import Logboek

PERIODE = ("2012-01-01", "2022-12-31")


def vastleggen(spec: dict) -> None:
    sha = hashlib.sha256(open("onderzoek/zeef_uur.py", "rb").read()).hexdigest()
    l = Logboek("logboek/logboek.jsonl")
    for k, (slug, tekst) in spec["regels"].items():
        fn = f"{k}-{slug}.md"
        md = f"""# {k}: {slug.replace('-', ' ')}

Vastgelegd op {spec['datum']} (UTC), vóór de eerste run, in de thread "Test regels met meer beslismomenten" (Mohamed, 20 december 2026: "1 nieuwe met dus meer mogelijkheden om te beslissen"; "het gaat niet om de ochtend"). Aanpassen kan alleen met een nieuwe regel in het logboek, en alleen vóór de eerste test.

Arena: historische zeef op {PERIODE[0]} tot en met {PERIODE[1]} met onderzoek/zeef_uur.py (regel "{k}", metaal {spec['metaal']}); de kluis (2023 tot nu) blijft dicht.

## Data en kosten
Uurkaarsen van Dukascopy (biedkoers, dollar, {spec['csv']}), alleen uren met handel. Uitvoering alleen in de beursuren van de ETC (09:00-17:30 Amsterdam): een besluit na uur t gaat in tegen de opening van het eerstvolgende uur dat tussen 09:00 en 17:00 Amsterdam begint. Kosten: {spec['kosten']} per retour (half per kant; schatting uit het verslag binnen de dag, 20 december 2026). Vasthouden: één keer kopen en houden.{(' Afwikkeling: na een transactie mag de volgende pas ' + str(spec['afwikkeling']) + ' beursdagen later (halal, Al Qalam-rapport WisdomTree; zeef met --afwikkeling ' + str(spec['afwikkeling']) + ').') if spec.get('afwikkeling') else ''}

## De regel
Eén metaal ({spec['metaal']}), long only, fysiek gedekt: {spec.get('positie', 'helemaal in of helemaal uit')}, nooit short of geleend. Begint "in". {tekst} Alle lengtes en drempels liggen nu vast.

## Test en lat
Eén snelle zeef, de hoofdvariant. Lat (Mohamed, 17 december 21:22 UTC), hier tegen vasthouden van hetzelfde metaal: rendement minstens dat van vasthouden en diepste val hooguit 3/4 daarvan; eis 5 tegen 199 cyclisch verschoven versies van dezelfde gewenste-positiereeks (hooguit 9 even goed). Eén poging.

## Rekensom vooraf
{spec['rekensom']}

## Eerlijkheid vooraf
- Na ongeveer {spec['aantal']} pogingen in dit project is een doorkomer vooral toeval; pas de kluis of papier bevestigt, en een doorkomer gaat ook tegen een nulmeting.
- {spec['extra']}
- Er is geen logische reden vooraf nodig (afgesproken op 16 december 2026).
"""
        open("logboek/voorregistraties/" + fn, "w").write(md)
        l.registreer_hypothese(k, md.splitlines()[0][2:], "voorregistraties/" + fn, spec["datum"])
        l.leg_vast(k, "inrichting", {
            "databron": f"Dukascopy uurkaarsen {spec['metaal']} (bied, dollar), {spec['csv']}",
            "kosten_retour": spec["kosten"], "kluis_geopend": False, "afwikkeling_dagen": spec.get("afwikkeling", 0),
            "lat": {"eis5": "hooguit 9 van 199 even goed", "rendement_minstens_deel_van_vasthouden": 1.0,
                    "val_hooguit_deel_van_vasthouden": 0.75},
            "periode": list(PERIODE), "rekensom": spec["rekensom_pad"], "script": "onderzoek/zeef_uur.py",
            "script_sha256": sha,
            "toestemming": "Mohamed, 2026-12-20 12:32 UTC: nieuwe chat met meer mogelijkheden om te beslissen; lat van 2026-12-17 21:22 UTC"})
        l.registreer_poging(k, {"arena": "historisch", "regel": k, "zeef": True, "metaal": spec["metaal"],
                                "afwikkeling_dagen": spec.get("afwikkeling", 0)}, *PERIODE)
        print("vastgelegd", k)


def uitkomst(pad: str) -> None:
    l = Logboek("logboek/logboek.jsonl")
    nr = {}
    for r in l.regels():
        if r["soort"] == "poging" and not r["inhoud"].get("kluis"):
            nr[r["inhoud"]["hypothese"]] = r["nr"]
    for line in open(pad):
        r = json.loads(line)
        l.registreer_uitkomst(nr[r["regel"]], {k: r.get(k) for k in (
            "regel", "metaal", "afwikkeling_dagen", "rendement", "rendement_vasthouden", "val", "val_vasthouden", "deel_in",
            "retour_per_jaar", "lat", "eis5", "eis5_even_goed", "oordeel")})
        print(r["regel"], round(r["rendement"], 3), round(r["rendement_vasthouden"], 3), round(r["val"], 3),
              round(r["val_vasthouden"], 3), r.get("eis5_even_goed"), r["oordeel"])


if __name__ == "__main__":
    {"vastleggen": lambda p: vastleggen(json.load(open(p))), "uitkomst": uitkomst}[sys.argv[1]](sys.argv[2])
