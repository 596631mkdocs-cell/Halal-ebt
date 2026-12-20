# Hulpscript: leg de uitkomsten van een gezeefde ronde in het logboek. Gebruik: PYTHONPATH=src python onderzoek/ronde_uitkomst.py VAN TOT (leest ronde2/zeef-E<van>-E<tot>-uitvoer.jsonl).
import json,sys
from halal_ebt.logboek import Logboek
van,tot=int(sys.argv[1]),int(sys.argv[2])
l=Logboek("logboek/logboek.jsonl"); nr={}
names=[f"E{i}" for i in range(van,tot+1)]
for line in open("logboek/logboek.jsonl"):
    x=json.loads(line)
    if x["soort"]=="poging" and x["inhoud"]["hypothese"] in names and not x["inhoud"]["kluis"]: nr[x["inhoud"]["hypothese"]]=x["nr"]
for line in open(f"/mnt/project-files/halal-ebt/ronde2/zeef-E{van}-E{tot}-uitvoer.jsonl"):
    r=json.loads(line)
    l.registreer_uitkomst(nr[r["regel"]],{k:r.get(k) for k in ("regel","rendement","rendement_mandje","val","val_mandje","rustig","eis5","eis5_even_goed","oordeel")})
    print(r["regel"],round(r["rendement"],3),round(r["val"],3),r.get("eis5_even_goed"),r["oordeel"])
