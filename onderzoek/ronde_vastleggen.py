# Hulpscript: leg een ronde van tien regels vast (voorregistratie-md + logboek). Gebruik: PYTHONPATH=src python onderzoek/ronde_vastleggen.py spec.json (zie de spec-vorm in het script: van, tot, datum, aantal, familie, extra, regels {naam: [slug, tekst]}); de rekensom-uitvoer moet in /mnt/project-files/halal-ebt/ronde2/ijking-E<van>-E<tot>-uitvoer.txt staan.
import re,collections,hashlib,json,sys
from halal_ebt.logboek import Logboek
spec=json.load(open(sys.argv[1]))  # {"van":137,"tot":146,"familie":"...","regels":{"E137":[slug,tekst],...},"aantal":N}
rek=f"ronde2/ijking-E{spec['van']}-E{spec['tot']}-uitvoer.txt"
d=collections.defaultdict(list)
for l in open("/mnt/project-files/halal-ebt/"+rek):
    m=re.search(r"(E\d+)\s+beoordeeld.*zonder vensters\)\s+([\d.]+)%",l)
    if m:d[m[1]].append(float(m[2]))
sha=hashlib.sha256(open("onderzoek/zeef_metalen.py","rb").read()).hexdigest()
l=Logboek("logboek/logboek.jsonl")
for k,(slug,tekst) in spec["regels"].items():
    v=d[k] or [0.0]
    fn=f"{k}-{slug}.md"
    md=f"""# {k}: {slug.replace('-',' ')}

Vastgelegd op {spec['datum']} (UTC), onder de doorlopende toestemming van Mohamed (kaart 17 december 18:50 UTC; "Ga ff door met strategieën testen tot ik het doe" van 18 december 21:14 UTC) en vóór de eerste run. Aanpassen kan alleen met een nieuwe regel in het logboek, en alleen vóór de eerste test.

Arena: historische zeef op 2012-01-01 tot en met 2022-12-31 met onderzoek/zeef_metalen.py (regel "{k}"); de kluis (2023 tot en met 9 december 2026) blijft dicht. Databron en kosten zijn die van PH (logboekregels 74 tot en met 76). Familie: {spec['familie']} (ronde E{spec['van']} tot en met E{spec['tot']}).

## De regel
Vier metalen (goud, zilver, platina, palladium), long only, fysiek gedekt. Eerste handelsdag van de maand, met de koersen tot en met de dag ervoor. {tekst} Uitvoering tegen het slot van de beslisdag, 0,2 procent kosten per order. Vasthouden is het gelijke mandje van vier metalen, één keer gekocht. Alle lengtes en drempels liggen nu vast.

## Test en lat
Eén snelle zeef, de hoofdvariant, 2012 tot en met 2022. Lat (Mohamed, 17 december 21:22 UTC): rendement minstens 100 procent van dat van het mandje en diepste val hooguit 3/4 van die van het mandje; eis 5 tegen 199 cyclisch verschoven patronen (hooguit 9 even goed). Eén poging.

## Rekensom vooraf (kunstmatige markten, 100 per geval, uitvoer {rek})
Slagen (lat en eis 5 samen) in {min(v)} tot {max(v)} procent van de kunstmatige gevallen. De toets heeft onder deze lat weinig kracht: zakken zegt hier weinig, slagen zou veel zeggen.

## Eerlijkheid vooraf
- Na ongeveer {spec['aantal']} pogingen op dezelfde data is een doorkomer vooral toeval; pas de kluis of papier bevestigt. {spec.get('extra','')}
- Er is geen logische reden vooraf nodig (afgesproken op 16 december 2026).
"""
    open("logboek/voorregistraties/"+fn,"w").write(md)
    l.registreer_hypothese(k,md.splitlines()[0][2:],"voorregistraties/"+fn,spec["datum"])
    l.leg_vast(k,"inrichting",{"databron_en_kosten":"zoals PH (logboekregel 74 tot en met 76)","kluis_geopend":False,"lat":{"eis5":"hooguit 9 van 199 even goed","rendement_minstens_deel_van_mandje":1.0,"val_hooguit_deel_van_mandje":0.75},"periode":["2012-01-01","2022-12-31"],"rekensom":f"zie {rek}","script":"onderzoek/zeef_metalen.py","script_sha256":sha,"toestemming":"Mohamed, 2026-12-17 21:22 UTC, kaart: Rendement 100%, val hooguit 3/4; volgende rondes zonder kaart; 2026-12-18 21:14 UTC: doorgaan met strategieen testen"})
    l.registreer_poging(k,{"arena":"historisch","regel":k,"zeef":True},"2012-01-01","2022-12-31")
