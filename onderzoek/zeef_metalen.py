"""De snelle zeef voor regels op vier metalen (goud, zilver, platina, palladium), op historische koersen.

Eén run per regel: de hoofdvariant, over de hele ontwikkelperiode, met het gewone kostenmodel. Vasthouden is het
gelijke mandje, één keer gekocht. De regel beslist op de eerste handelsdag van de maand met de koersen tot en met de
laatste handelsdag van de maand ervoor en voert uit tegen het slot van de eerste handelsdag van de maand (een dag
vertraging, nooit vooruitkijken). Een run is "rustig" als het rendement na kosten minstens 75 procent van dat van het
mandje is en de diepste val hooguit 3/4 van die van het mandje (de lat 'rust', mandje-maat van 10 december 2026, geen
vensters). Eis 5: de score (diepste val gedeeld door die van het mandje, mits het rendement behouden blijft, anders 5) is
beter dan die van alle op 9 na van 199 cyclisch verschoven versies van hetzelfde gewichtenpatroon. Heeft het mandje geen
positief rendement, dan is er geen oordeel.

    python onderzoek/zeef_metalen.py kunstmatig            # proef op kunstmatige koersen, geen echte data
    python onderzoek/zeef_metalen.py echt DATA PERIODE_BEGIN PERIODE_EIND REGEL [REGEL ...]

``DATA`` is de map die ``halal_ebt.papier.nav_reeksen`` leest (bevat data-live/ en data-ronde2/). Heeft numpy nodig.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import date

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
from halal_ebt import laders, papier  # noqa: E402

KOSTEN, VERSIES, HOOGUIT = 0.002, 199, 9
BEHOUD = float(os.environ.get("BEHOUD", "1.0"))  # rendement minstens zoveel van het mandje; 0,75 tot 2026-12-17 21:22 UTC, daarna 1,0 (Mohamed)
NAMEN = papier.NAMEN
DAGELIJKS = {"D1": "E17", "D2": "E18", "D3": "E19", "D4": "E20", "D5": "E21", "D6": "E36", "D7": "E33", "D8": "E11", "D9": "E26", "D10": "E16"}  # dezelfde tekst, elke handelsdag
_EXTRA: dict[str, np.ndarray] = {}  # wisselkoers en rente per handelsdag, gevuld door echte_data()
_NOOD: dict[str, bool] = {}  # E2: welke metalen door de noodrem uit staan

COMBI = {  # naam: (soort, onderdelen)
    "E47": ("vol", ["E37"]), "E48": ("vol", ["E42"]), "E49": ("vol", ["E45"]),
    "E67": ("gem", ["E37", "E42"]), "E68": ("gem", ["E37", "E27"]), "E69": ("gem", ["E37", "E29"]),
    "E70": ("gem", ["E37", "E33"]), "E71": ("gem", ["E42", "E45"]), "E72": ("gem", ["E37", "E42", "E45", "E46"]),
    "E73": ("gem", ["E45", "E46"]), "E74": ("gem", ["E27", "E46"]), "E75": ("gem", ["E37", "E45", "E29"]),
    "E76": ("gem", ["E37", "E42", "E27", "E29"]),
    "E77": ("gembreedte", ["E37", "E33"], 3, 0.75), "E78": ("gembreedte", ["E37", "E42", "E45", "E46"], 3, 0.75),
    "E79": ("gembreedte", ["E42", "E45"], 3, 0.75), "E80": ("gembreedte", ["E37", "E27"], 3, 0.75),
    "E81": ("gembreedte", ["E37", "E42"], 3, 0.75), "E82": ("gembreedte", ["E37", "E33"], 2, 0.5),
    "E83": ("gembreedte", ["E37", "E42", "E45", "E46"], 2, 0.5), "E84": ("gembreedte", ["E42", "E45"], 2, 0.5),
    "E85": ("gemrem", ["E37", "E33"], 0.15, 0.75), "E86": ("gemrem", ["E37", "E42", "E45", "E46"], 0.15, 0.75),
    "E127": ("gem", ["E120", "E125"]), "E128": ("gem", ["E119", "E120", "E125"]),
    "E129": ("gembreedte", ["E125"], 3, 0.75), "E130": ("gembreedte", ["E120"], 3, 0.75),
    "E131": ("gemrem", ["E125"], 0.15, 0.75), "E132": ("gemrem", ["E120"], 0.15, 0.75),
    "E133": ("gem", ["E125", "E111"]), "E134": ("gem", ["E120", "E111"]),
    "E135": ("gembreedte", ["E120", "E125"], 3, 0.75), "E136": ("vol", ["E125"]),
    "E137": ("gembreedte", ["E125"], 4, 0.75), "E138": ("gembreedte", ["E125"], 3, 0.5),
    "E139": ("gemrem", ["E129"], 0.15, 0.75), "E140": ("gembreedte", ["E133"], 3, 0.75),
    "E141": ("gembreedte", ["E136"], 3, 0.75), "E142": ("gembreedte", ["E119"], 3, 0.75),
    "E143": ("gembreedte", ["E111"], 3, 0.75), "E144": ("gembreedte", ["E123"], 3, 0.75),
    "E145": ("gembreedte", ["E121"], 3, 0.75), "E146": ("gembreedte", ["E107"], 3, 0.75),
    "E163": ("gembreedte", ["E125", "E111", "E120"], 3, 0.75), "E164": ("gembreedte", ["E120", "E111"], 3, 0.75),
    "E165": ("gembreedte", ["E125", "E150"], 3, 0.75), "E166": ("gem", ["E150", "E125"]),
    "E168": ("gembreedte", ["E150"], 3, 0.75), "E169": ("gem", ["E150", "E111"]),
    "E170": ("gem", ["E150", "E120"]), "E171": ("gembreedte", ["E150", "E120"], 3, 0.75),
    "E172": ("gem", ["E150", "E125", "E120"]), "E173": ("vol", ["E150"]),
    "E174": ("gembreedte", ["E166"], 3, 0.75), "E175": ("gemrem", ["E166"], 0.15, 0.75),
    "E176": ("gem", ["E150", "E119"]),
    "E227": ("gembreedte", ["E222"], 3, 0.75), "E228": ("gembreedte", ["E224"], 3, 0.75),
    "E229": ("gembreedte", ["E225"], 3, 0.75), "E230": ("gembreedte", ["E226"], 3, 0.75),
    "E231": ("gembreedte", ["E223"], 3, 0.75), "E232": ("gembreedte", ["E217"], 3, 0.75),
    "E233": ("gembreedte", ["E221"], 3, 0.75), "E234": ("gembreedte", ["E152"], 3, 0.75),
    "E235": ("gembreedte", ["E154"], 3, 0.75), "E236": ("gembreedte", ["E204"], 3, 0.75),
    "E97": ("gembreedte", ["E94"], 3, 0.75), "E98": ("gembreedte", ["E94"], 2, 0.5),
    "E99": ("gem", ["E94", "E37"]), "E100": ("gem", ["E94", "E46"]), "E101": ("gem", ["E94", "E27"]),
    "E102": ("vol", ["E94"]), "E103": ("gem", ["E94", "E42", "E45"]), "E106": ("gemrem", ["E94"], 0.15, 0.75),
    "E317": ("gem", ["E260", "E300"]), "E318": ("gem", ["E260", "E313"]), "E319": ("gem", ["E296", "E300"]),
    "E320": ("gem", ["E300", "E313", "E314"]), "E321": ("gem", ["E260", "E300", "E313", "E314"]),
    "E322": ("gem", ["E296", "E260"]), "E323": ("gem", ["E296", "E260", "E300", "E313", "E314"]),
    "E347": ("absorptierem", ["E335"]),
    "E324": ("absorptierem", ["E300"]), "E325": ("absorptierem", ["E260"]), "E326": ("absorptierem", ["E313"]),
    "E50": ("gem", ["E37", "E45"]), "E51": ("gem", ["E37", "E42", "E45"]),
    "E52": ("breedte", ["E37"]), "E53": ("gem", ["E37", "E46"]), "E54": ("gem", ["E42", "E46"]),
    "E55": ("gem", ["E37", "E40", "E46"]), "E56": ("rem", ["E37"]),
}

ROBUUST = {  # naam: (basis, terugblik reversal, breedte-gemiddelde, minimaal boven, factor, hoog, laag); E52 = (E37, 21, 63, 3, 0.5, 0.35, 0.15)
    "E57": ("E37", 42, 63, 3, 0.5, 0.35, 0.15), "E58": ("E37", 10, 63, 3, 0.5, 0.35, 0.15),
    "E59": ("E37", 21, 126, 3, 0.5, 0.35, 0.15), "E60": ("E37", 21, 42, 3, 0.5, 0.35, 0.15),
    "E61": ("E37", 21, 63, 2, 0.5, 0.35, 0.15), "E62": ("E37", 21, 63, 3, 0.25, 0.35, 0.15),
    "E63": ("E37", 21, 63, 3, 0.5, 0.30, 0.20), "E64": ("E37", 21, 63, 3, 0.5, 0.40, 0.10),
    "E65": ("E42", 21, 63, 3, 0.5, 0.35, 0.15), "E66": ("E45", 21, 63, 3, 0.5, 0.35, 0.15),
}


def nieuw_w(naam: str, H: np.ndarray, RR: np.ndarray) -> np.ndarray:
    """Gewichten (4,) voor E27 tot en met E36. H (4, dagen) koersen, RR (4, dagen-1) dagrendementen, oud naar nieuw,
    metalen in de volgorde van NAMEN (goud, zilver, platina, palladium)."""
    mom = H[:, -22] / H[:, -252]  # 12-1 momentum
    if naam in ("E104", "E105"):  # omkering over 126 resp. 42 dagen: de twee metalen met de laagste koersverandering 0,35, de twee andere 0,15
        dagen = 126 if naam == "E104" else 42
        w = np.full(4, 0.15)
        w[np.argsort(H[:, -1] / H[:, -1 - dagen] - 1)[:2]] = 0.35
        return w
    if naam in ("E87", "E88", "E89", "E90", "E91", "E92", "E93", "E94", "E95", "E96"):
        r21 = H[:, -1] / H[:, -22] - 1
        hoog, laag = 0.35, 0.15
        w = np.full(4, laag)
        if naam == "E87":  # achterblijvers: de twee metalen die het meest achterblijven bij goud over 63 dagen
            r63 = H[:, -1] / H[:, -64] - 1
            ach = r63[0] - r63
            ach[0] = -np.inf
            w[np.argsort(-ach)[:2]] = hoog
        elif naam == "E88":  # omkering gecorrigeerd voor beweeglijkheid: koersverandering 21 dagen gedeeld door standaardafwijking 63 dagen
            z = r21 / RR[:, -63:].std(1)
            w[np.argsort(z)[:2]] = hoog
        elif naam == "E89":  # omkering op de val vanaf het hoogste slot van de laatste 21 dagen
            val = H[:, -1] / H[:, -21:].max(1) - 1
            w[np.argsort(val)[:2]] = hoog
        elif naam == "E90":  # rang op omkering plus rang op 12-1 momentum, de twee beste samen
            rang_om = np.argsort(np.argsort(r21))  # laagste verandering krijgt rang 0
            rang_mo = np.argsort(np.argsort(-mom))  # hoogste momentum krijgt rang 0
            w[np.argsort(rang_om + rang_mo, kind="stable")[:2]] = hoog
        elif naam == "E91":  # negatieve autocorrelatie (dagrendementen, 252 dagen, vertraging 1): de twee laagste
            x = RR[:, -252:]
            ac = np.array([np.corrcoef(x[i, 1:], x[i, :-1])[0, 1] for i in range(4)])
            w[np.argsort(ac)[:2]] = hoog
        elif naam == "E92":  # omkering gecorrigeerd voor de markt: koersverandering 21 dagen min mandje-index over 21 dagen
            m = np.cumprod(1 + RR[:, -21:].mean(0))[-1] - 1
            w[np.argsort(r21 - m)[:2]] = hoog
        elif naam == "E93":  # omkering over 5 dagen
            w[np.argsort(H[:, -1] / H[:, -6] - 1)[:2]] = hoog
        elif naam == "E94":  # omkering over 63 dagen
            w[np.argsort(H[:, -1] / H[:, -64] - 1)[:2]] = hoog
        elif naam == "E95":  # omkering alleen als de spreiding tussen de vier 21-daagse veranderingen boven 2 procent ligt, anders gelijk gewicht
            if r21.std() > 0.02:
                w[np.argsort(r21)[:2]] = hoog
            else:
                w = np.full(4, 0.25)
        else:  # E96: omkering maal omgekeerde beweeglijkheid
            w[np.argsort(r21)[:2]] = hoog
            w = w / RR[:, -126:].std(1)
        return w / w.sum()
    if naam in tuple(f"E{i}" for i in range(107, 117)):  # ronde E107 tot en met E116: risicofamilie (beweeglijkheid, val), geen omkering
        vol = lambda d: RR[:, -d:].std(1)
        niv = lambda d: np.cumprod(1 + RR[:, -d:].mean(0))
        if naam == "E107":  # omgekeerde beweeglijkheid 63 dagen, samen 1
            w = 1 / vol(63)
        elif naam == "E108":  # idem 126 dagen
            w = 1 / vol(126)
        elif naam in ("E109", "E110"):  # doelbeweeglijkheid op het mandje (63 dagen), 15 resp. 10 procent per jaar, nooit meer dan 1
            doel = 0.15 if naam == "E109" else 0.10
            m = RR[:, -63:].mean(0).std() * np.sqrt(252)
            return np.full(4, 0.25) * min(1.0, doel / m)
        elif naam == "E111":  # de twee metalen met de laagste beweeglijkheid (63 dagen) 0,35, de twee andere 0,15
            w = np.full(4, 0.15)
            w[np.argsort(vol(63))[:2]] = 0.35
        elif naam in ("E112", "E113"):  # val vanaf het hoogste slot van 252 dagen: diepste twee (E112) resp. minst diepe twee (E113) 0,35
            val = H[:, -1] / H[:, -252:].max(1) - 1
            w = np.full(4, 0.15)
            w[np.argsort(val if naam == "E112" else -val)[:2]] = 0.35
        elif naam == "E114":  # gelijk gewicht; staat het mandje meer dan 12 procent onder zijn top van 126 dagen, dan de helft
            n = niv(126)
            return np.full(4, 0.25) * (0.5 if n[-1] < 0.88 * n.max() else 1.0)
        elif naam == "E115":  # de twee metalen met de kleinste zwaarste dagdaling in 126 dagen 0,35, de twee andere 0,15
            w = np.full(4, 0.15)
            w[np.argsort(-RR[:, -126:].min(1))[:2]] = 0.35
        else:  # E116: omgekeerde beweeglijkheid (63 dagen) maal gelijk gewicht-rem: helft als de beweeglijkheid van het mandje boven zijn 252-daags mediaan ligt
            w = 1 / vol(63)
            w = w / w.sum()
            m = np.array([RR[:, i - 21:i].mean(0).std() for i in range(21, RR.shape[1] + 1)])
            return w * (0.5 if m[-1] > np.median(m) else 1.0)
        return w / w.sum()
    if naam in tuple(f"E{i}" for i in range(117, 127)):  # ronde E117 tot en met E126: verhoudingen, scheefheid, correlatie, gemengd
        kant = lambda k: (lambda w: (w.__setitem__(np.asarray(k), 0.35), w)[1])(np.full(4, 0.15))
        r252 = H[:, -1] / H[:, -252] - 1
        if naam == "E117":  # verhouding goud/zilver boven zijn mediaan van 252 dagen: zilver 0,35 en goud 0,15; anders omgekeerd
            q = H[0] / H[1]
            w = np.full(4, 0.25)
            w[:2] = (0.15, 0.35) if q[-1] > np.median(q) else (0.35, 0.15)
        elif naam == "E118":  # idem voor platina/palladium
            q = H[2] / H[3]
            w = np.full(4, 0.25)
            w[2:] = (0.15, 0.35) if q[-1] > np.median(q) else (0.35, 0.15)
        elif naam == "E119":  # risicogecorrigeerde 252-daagse koersverandering: de twee hoogste 0,35
            w = kant(np.argsort(-r252 / RR[:, -252:].std(1))[:2])
        elif naam == "E120":  # laagste scheefheid van de dagrendementen (252 dagen): de twee laagste 0,35
            x = RR[:, -252:]
            sk = ((x - x.mean(1, keepdims=True)) ** 3).mean(1) / x.std(1) ** 3
            w = kant(np.argsort(sk)[:2])
        elif naam == "E121":  # minst gecorreleerd met de rest (126 dagen): de twee laagste 0,35
            c = np.corrcoef(RR[:, -126:])
            w = kant(np.argsort((c.sum(1) - 1) / 3)[:2])
        elif naam == "E122":  # omgekeerde diepste val binnen 252 dagen, samen 1
            niv = H[:, -252:] / np.maximum.accumulate(H[:, -252:], axis=1)
            w = 1 / (1 - niv.min(1) + 0.02)
        elif naam == "E123":  # korte beweeglijkheid (21 dagen) gedeeld door lange (252): de twee laagste verhoudingen 0,35
            w = kant(np.argsort(RR[:, -21:].std(1) / RR[:, -252:].std(1))[:2])
        elif naam == "E124":  # beweeglijkheid van het mandje (21 dagen) onder zijn 25e percentiel van 252 dagen: volledig, anders 0,8
            m = np.array([RR[:, i - 21:i].mean(0).std() for i in range(21, RR.shape[1] + 1)])
            return np.full(4, 0.25) * (1.0 if m[-1] < np.percentile(m, 25) else 0.8)
        elif naam == "E125":  # de twee metalen met het kleinste verschil tussen 63- en 252-daagse koersverandering 0,35
            w = kant(np.argsort(np.abs((H[:, -1] / H[:, -64] - 1) - r252 / 4))[:2])
        else:  # E126: vaste gewichten, goud 0,4 en de rest 0,2
            return np.array([0.4, 0.2, 0.2, 0.2])
        return w / w.sum()
    if naam in tuple(f"E{i}" for i in range(147, 157)):  # ronde E147 tot en met E156: continue weging en neerwaartse beweeglijkheid
        kant = lambda k: (lambda w: (w.__setitem__(np.asarray(k), 0.35), w)[1])(np.full(4, 0.15))
        r252 = H[:, -1] / H[:, -252] - 1
        d = np.abs((H[:, -1] / H[:, -64] - 1) - r252 / 4)
        neer = lambda n: np.sqrt((np.minimum(RR[:, -n:], 0) ** 2).mean(1))
        if naam in ("E147", "E148"):  # gewicht omgekeerd evenredig met (verschil 63-daagse en kwart van 252-daagse verandering + 0,02 resp. 0,05)
            w = 1 / (d + (0.02 if naam == "E147" else 0.05))
        elif naam == "E150":  # de twee metalen met de kleinste diepste val in 126 dagen 0,35
            niv = H[:, -126:] / np.maximum.accumulate(H[:, -126:], axis=1)
            w = kant(np.argsort(-niv.min(1))[:2])
        elif naam == "E151":  # 63-daagse verandering gedeeld door neerwaartse beweeglijkheid: de twee hoogste 0,35
            w = kant(np.argsort(-(H[:, -1] / H[:, -64] - 1) / neer(63))[:2])
        elif naam == "E152":  # de twee metalen met de laagste neerwaartse beweeglijkheid (126 dagen) 0,35
            w = kant(np.argsort(neer(126))[:2])
        elif naam == "E153":  # omgekeerde neerwaartse beweeglijkheid (126 dagen)
            w = 1 / neer(126)
        elif naam == "E154":  # laagste welving (kurtosis) van de dagrendementen, 252 dagen: de twee laagste 0,35
            x = RR[:, -252:]
            ku = ((x - x.mean(1, keepdims=True)) ** 4).mean(1) / x.std(1) ** 4
            w = kant(np.argsort(ku)[:2])
        elif naam == "E155":  # kleinste verhouding tussen de spanwijdte van 21 en van 252 dagen: de twee laagste 0,35
            sp = lambda n: H[:, -n:].max(1) / H[:, -n:].min(1) - 1
            w = kant(np.argsort(sp(21) / sp(252))[:2])
        elif naam == "E156":  # het metaal met de hoogste beweeglijkheid (63 dagen) krijgt 0, de andere drie 1/3
            w = np.ones(4)
            w[np.argmax(RR[:, -63:].std(1))] = 0.0
        else:  # E149: E147 met breedterem 3 van 4 maal 0,75
            w = 1 / (d + 0.02)
            w = w / w.sum()
            boven = sum(H[i, -1] > H[i, -63:].mean() for i in range(4))
            return w * (1.0 if boven >= 3 else 0.75)
        return w / w.sum()
    if naam in tuple(f"E{i}" for i in range(157, 163)):  # ronde E157 tot en met E166: lange omkering en samengestelde rangen
        kant = lambda k: (lambda w: (w.__setitem__(np.asarray(k), 0.35), w)[1])(np.full(4, 0.15))
        rang = lambda x: np.argsort(np.argsort(x))
        d = np.abs((H[:, -1] / H[:, -64] - 1) - (H[:, -1] / H[:, -252] - 1) / 4)
        sk = lambda x: ((x - x.mean(1, keepdims=True)) ** 3).mean(1) / x.std(1) ** 3
        if naam in ("E157", "E158"):  # koers gedeeld door 252-daags gemiddelde: de twee laagste (E157) resp. hoogste (E158) 0,35
            q = H[:, -1] / H[:, -252:].mean(1)
            w = kant(np.argsort(q if naam == "E157" else -q)[:2])
        elif naam == "E159":  # laagste correlatie met het mandje over 63 dagen: de twee laagste 0,35
            m = RR[:, -63:].mean(0)
            w = kant(np.argsort([np.corrcoef(RR[i, -63:], m)[0, 1] for i in range(4)])[:2])
        elif naam == "E160":  # som van rangen: lage beweeglijkheid 63 dagen, lage neerwaartse beweeglijkheid 126 dagen, lage scheefheid 252 dagen
            neer = np.sqrt((np.minimum(RR[:, -126:], 0) ** 2).mean(1))
            w = kant(np.argsort(rang(RR[:, -63:].std(1)) + rang(neer) + rang(sk(RR[:, -252:])), kind="stable")[:2])
        elif naam == "E161":  # som van rangen: kleine afwijking van E125 en lage beweeglijkheid 63 dagen
            w = kant(np.argsort(rang(d) + rang(RR[:, -63:].std(1)), kind="stable")[:2])
        else:  # E162: som van rangen: kleine afwijking van E125 en lage scheefheid 252 dagen
            w = kant(np.argsort(rang(d) + rang(sk(RR[:, -252:])), kind="stable")[:2])
        return w / w.sum()
    if naam == "E167":  # omgekeerd evenredig met het kwadraat van de beweeglijkheid over 63 dagen, samen 1
        w = 1 / RR[:, -63:].std(1) ** 2
        return w / w.sum()
    if naam in tuple(f"E{i}" for i in range(177, 187)):  # ronde E177 tot en met E186: belegde deel stapsgewijs naar de breedte van de markt
        boven = lambda n: sum(H[i, -1] > H[i, -n:].mean() for i in range(4))
        if naam in ("E177", "E178", "E179"):  # gelijk gewicht maal (0,5 + 0,5 maal aandeel metalen boven hun gemiddelde van 63, 126 resp. 252 dagen)
            n = {"E177": 63, "E178": 126, "E179": 252}[naam]
            return np.full(4, 0.25) * (0.5 + 0.5 * boven(n) / 4)
        if naam == "E180":  # gelijk gewicht maal (0,75 + 0,25 maal aandeel boven 21-daags gemiddelde)
            return np.full(4, 0.25) * (0.75 + 0.25 * boven(21) / 4)
        if naam == "E181":  # E125 maal (0,5 + 0,5 maal aandeel boven 63-daags gemiddelde)
            return nieuw_w("E125", H, RR) * (0.5 + 0.5 * boven(63) / 4)
        if naam == "E182":  # E150 maal (0,5 + 0,5 maal aandeel boven 63-daags gemiddelde)
            return nieuw_w("E150", H, RR) * (0.5 + 0.5 * boven(63) / 4)
        if naam == "E183":  # gelijk gewicht maal (1 min 0,25 maal aantal metalen dat in 21 dagen meer dan 5 procent daalde)
            slecht = sum(H[i, -1] / H[i, -22] - 1 < -0.05 for i in range(4))
            return np.full(4, 0.25) * (1 - 0.25 * slecht)
        if naam == "E184":  # gelijk gewicht; 0,6 als het mandje in 63 dagen daalde, anders 1
            m = np.cumprod(1 + RR[:, -63:].mean(0))[-1]
            return np.full(4, 0.25) * (0.6 if m < 1 else 1.0)
        if naam == "E185":  # E111 maal (0,5 + 0,5 maal aandeel boven 63-daags gemiddelde)
            return nieuw_w("E111", H, RR) * (0.5 + 0.5 * boven(63) / 4)
        if naam == "E186":  # E120 maal (0,5 + 0,5 maal aandeel boven 63-daags gemiddelde)
            return nieuw_w("E120", H, RR) * (0.5 + 0.5 * boven(63) / 4)
    if naam in tuple(f"E{i}" for i in range(187, 197)):  # ronde E187 tot en met E196: de trapsgewijze rem van E182 met andere instellingen en basisregels
        def trap(w, n, laag):
            boven = sum(H[i, -1] > H[i, -n:].mean() for i in range(4))
            return w * (laag + (1 - laag) * boven / 4)
        if naam == "E187":
            return trap(nieuw_w("E150", H, RR), 126, 0.5)
        if naam == "E188":
            return trap(nieuw_w("E150", H, RR), 21, 0.5)
        if naam == "E189":
            return trap(nieuw_w("E150", H, RR), 63, 0.25)
        if naam == "E190":
            return trap(nieuw_w("E150", H, RR), 63, 0.75)
        if naam == "E191":
            return trap(nieuw_w("E166", H, RR), 63, 0.5)
        if naam == "E192":
            return trap(nieuw_w("E111", H, RR), 126, 0.5)
        if naam == "E193":
            return trap(nieuw_w("E170", H, RR), 63, 0.5)
        if naam == "E194":
            return trap(nieuw_w("E173", H, RR), 63, 0.5)
        if naam == "E195":  # E182 met bovendien de valrem van E175 (mandje meer dan 15 procent onder zijn top van 252 dagen: maal 0,75)
            niv = np.cumprod(1 + RR[:, -252:].mean(0))
            return trap(nieuw_w("E150", H, RR), 63, 0.5) * (0.75 if niv[-1] < 0.85 * niv.max() else 1.0)
        # E196: E150 maal (0,5 plus 0,5 maal het aandeel metalen met een positieve 21-daagse koersverandering)
        pos = sum(H[i, -1] > H[i, -22] for i in range(4))
        return nieuw_w("E150", H, RR) * (0.5 + 0.5 * pos / 4)
    if naam in tuple(f"E{i}" for i in range(197, 207)):  # ronde E197 tot en met E206: dagpatronen (aandeel stijgdagen, autocorrelatie, gemiddelde dagbeweging)
        kant = lambda k: (lambda w: (w.__setitem__(np.asarray(k), 0.35), w)[1])(np.full(4, 0.15))
        stijg = lambda n: (RR[:, -n:] > 0).mean(1)
        if naam == "E197":  # vaste belegging 0,8 gelijk gewicht (controle op de waarde van beleggen met rest contant)
            return np.full(4, 0.2)
        if naam == "E198":  # de twee metalen met het hoogste aandeel stijgdagen (126 dagen) 0,35
            return kant(np.argsort(-stijg(126))[:2]) / 1.0
        if naam == "E199":  # de twee metalen met het laagste aandeel stijgdagen (126 dagen) 0,35
            return kant(np.argsort(stijg(126))[:2]) / 1.0
        if naam == "E200":  # laagste verhouding tussen beweeglijkheid van 21 en van 63 dagen: de twee laagste 0,35
            return kant(np.argsort(RR[:, -21:].std(1) / RR[:, -63:].std(1))[:2]) / 1.0
        if naam == "E201":  # hoogste autocorrelatie (126 dagen, vertraging 1): de twee hoogste 0,35
            x = RR[:, -126:]
            ac = np.array([np.corrcoef(x[i, 1:], x[i, :-1])[0, 1] for i in range(4)])
            return kant(np.argsort(-ac)[:2]) / 1.0
        if naam == "E202":  # omgekeerde gemiddelde absolute dagbeweging (63 dagen), samen 1
            w = 1 / np.abs(RR[:, -63:]).mean(1)
            return w / w.sum()
        if naam == "E203":  # de twee metalen met het kleinste verschil tussen het gemiddelde en de mediaan van de dagrendementen (126 dagen) 0,35
            x = RR[:, -126:]
            return kant(np.argsort(np.abs(x.mean(1) - np.median(x, axis=1)) / x.std(1))[:2]) / 1.0
        if naam == "E204":  # de twee metalen met de kleinste diepste val binnen 252 dagen 0,35
            niv = H[:, -252:] / np.maximum.accumulate(H[:, -252:], axis=1)
            return kant(np.argsort(-niv.min(1))[:2]) / 1.0
        if naam == "E205":  # E150 met een ruimere kanteling: 0,4 en 0,1
            niv = H[:, -126:] / np.maximum.accumulate(H[:, -126:], axis=1)
            w = np.full(4, 0.1)
            w[np.argsort(-niv.min(1))[:2]] = 0.4
            return w
        # E206: de twee metalen met het kleinste verschil tussen laagste en hoogste maandrendement (6 maanden van 21 dagen) 0,35
        m = np.array([[H[i, -1 - 21 * b] / H[i, -22 - 21 * b] - 1 for b in range(6)] for i in range(4)])
        return kant(np.argsort(m.max(1) - m.min(1))[:2]) / 1.0
    if naam in tuple(f"E{i}" for i in range(207, 217)):  # ronde E207 tot en met E216: E150 met sterkere kanteling (hoog/laag) en remmen
        def kanteling(hoog, laag, n=126):
            niv = H[:, -n:] / np.maximum.accumulate(H[:, -n:], axis=1)
            w = np.full(4, laag)
            w[np.argsort(-niv.min(1))[:2]] = hoog
            return w
        def trap(w, n, ondergrens):
            boven = sum(H[i, -1] > H[i, -n:].mean() for i in range(4))
            return w * (ondergrens + (1 - ondergrens) * boven / 4)
        boven3 = sum(H[i, -1] > H[i, -63:].mean() for i in range(4)) >= 3
        if naam == "E207":
            return kanteling(0.45, 0.05)
        if naam == "E208":
            return kanteling(0.5, 0.0)
        if naam == "E209":
            return trap(kanteling(0.4, 0.1), 63, 0.5)
        if naam == "E210":
            return trap(kanteling(0.4, 0.1), 63, 0.75)
        if naam == "E211":
            return kanteling(0.4, 0.1) * (1.0 if boven3 else 0.75)
        if naam == "E212":
            return trap(kanteling(0.4, 0.1), 126, 0.75)
        if naam == "E213":
            return kanteling(0.4, 0.1, 252)
        if naam == "E214":
            niv = np.cumprod(1 + RR[:, -252:].mean(0))
            return kanteling(0.4, 0.1) * (0.75 if niv[-1] < 0.85 * niv.max() else 1.0)
        if naam == "E215":
            return trap(kanteling(0.5, 0.0), 63, 0.75)
        return kanteling(0.5, 0.0) * (1.0 if boven3 else 0.75)
    if naam in tuple(f"E{i}" for i in range(217, 227)):  # ronde E217 tot en met E226: paren, vertraagde rangen, rangsommen over horizons
        kant = lambda k: (lambda w: (w.__setitem__(np.asarray(k), 0.35), w)[1])(np.full(4, 0.15))
        rang = lambda x: np.argsort(np.argsort(x))
        r = lambda n: H[:, -1] / H[:, -1 - n] - 1
        par = {"E217": (0, 2), "E218": (0, 3), "E219": (1, 3), "E220": (1, 2)}
        if naam in par:  # verhouding van twee metalen boven haar mediaan van 252 dagen: het tweede metaal 0,35 en het eerste 0,15, anders omgekeerd; de andere twee 0,25
            a, b = par[naam]
            q = H[a] / H[b]
            w = np.full(4, 0.25)
            w[a], w[b] = (0.15, 0.35) if q[-1] > np.median(q) else (0.35, 0.15)
            return w / w.sum()
        if naam == "E221":  # de twee metalen met de laagste 63-daagse verandering van drie maanden geleden (dag -64 tot -127) 0,35
            return kant(np.argsort(H[:, -64] / H[:, -127] - 1)[:2]) / 1.0
        if naam == "E222":  # de twee metalen met de laagste beweeglijkheid over 252 dagen 0,35
            return kant(np.argsort(RR[:, -252:].std(1))[:2]) / 1.0
        if naam == "E223":  # gewicht evenredig met max(0,01; 252-daagse verandering gedeeld door beweeglijkheid)
            w = np.maximum(0.01, r(252) / RR[:, -252:].std(1))
            return w / w.sum()
        if naam == "E224":  # dip in een stijgende markt: rang van 252-daagse verandering (hoog goed) min rang van 21-daagse (laag goed): de twee hoogste 0,35
            return kant(np.argsort(-(rang(r(252)) - rang(r(21))), kind="stable")[:2]) / 1.0
        if naam == "E225":  # idem met 63 dagen in plaats van 21
            return kant(np.argsort(-(rang(r(252)) - rang(r(63))), kind="stable")[:2]) / 1.0
        # E226: gemiddelde rang over de verandering van 21, 63, 126 en 252 dagen: de twee hoogste 0,35
        return kant(np.argsort(-sum(rang(r(n)) for n in (21, 63, 126, 252)), kind="stable")[:2]) / 1.0
    if naam in tuple(f"E{i}" for i in range(237, 247)):  # ronde E237 tot en met E246: de drawdown-keuze van E216 met andere vensters en andere maten
        boven3 = sum(H[i, -1] > H[i, -63:].mean() for i in range(4)) >= 3
        rem = 1.0 if boven3 else 0.75
        def dd(n):
            return H[:, -n:] / np.maximum.accumulate(H[:, -n:], axis=1)
        def twee(score):  # de twee metalen met de hoogste score krijgen 0,5 elk
            w = np.zeros(4)
            w[np.argsort(-score, kind="stable")[:2]] = 0.5
            return w
        vensters = {"E237": 63, "E238": 189, "E239": 252, "E240": 84}
        if naam in vensters:
            return twee(dd(vensters[naam]).min(1)) * rem
        if naam == "E241":  # huidige val vanaf het hoogste slot van 126 dagen (kleinste val beste)
            return twee(H[:, -1] / H[:, -126:].max(1)) * rem
        if naam == "E242":  # ulcerindex: wortel van het gemiddelde kwadraat van de val over 126 dagen (kleinste beste)
            return twee(-np.sqrt(((1 - dd(126)) ** 2).mean(1))) * rem
        if naam == "E243":  # aandeel dagen binnen 5 procent van het hoogste slot over 126 dagen (hoogste beste)
            return twee((dd(126) >= 0.95).mean(1)) * rem
        if naam == "E244":  # E182 met venster 252
            niv = dd(252)
            w = np.full(4, 0.15)
            w[np.argsort(-niv.min(1))[:2]] = 0.35
            boven = sum(H[i, -1] > H[i, -63:].mean() for i in range(4))
            return w * (0.5 + 0.5 * boven / 4)
        if naam == "E245":  # de drie metalen met de kleinste diepste val 126 dagen 1/3 elk, met breedterem
            w = np.zeros(4)
            w[np.argsort(-dd(126).min(1), kind="stable")[:3]] = 1 / 3
            return w * rem
        return twee(dd(126).min(1))  # E246: E216 zonder breedterem
    if naam in tuple(f"E{i}" for i in range(247, 257)):  # ronde E247 tot en met E256: samenstellingen met de ulcerindex en de val-rang
        boven3 = sum(H[i, -1] > H[i, -63:].mean() for i in range(4)) >= 3
        rem = 1.0 if boven3 else 0.75
        rang = lambda x: np.argsort(np.argsort(x))
        def dd(n):
            return H[:, -n:] / np.maximum.accumulate(H[:, -n:], axis=1)
        ulcer = lambda n: np.sqrt(((1 - dd(n)) ** 2).mean(1))
        sk = lambda x: ((x - x.mean(1, keepdims=True)) ** 3).mean(1) / x.std(1) ** 3
        def twee(score, hoog=0.5, laag=0.0):  # de twee metalen met de hoogste score
            w = np.full(4, laag)
            w[np.argsort(-score, kind="stable")[:2]] = hoog
            return w
        if naam == "E247":  # som van rangen: kleinste diepste val 126 en laagste beweeglijkheid 63
            return twee(-(rang(-dd(126).min(1)) + rang(RR[:, -63:].std(1)))) * rem
        if naam == "E248":  # som van rangen: kleinste diepste val 126 en laagste scheefheid 252
            return twee(-(rang(-dd(126).min(1)) + rang(sk(RR[:, -252:])))) * rem
        if naam == "E249":
            return twee(-ulcer(252)) * rem
        if naam == "E250":
            return twee(-ulcer(63)) * rem
        if naam == "E251":
            return twee(-ulcer(189)) * rem
        if naam == "E252":  # de drie metalen met de kleinste ulcerindex 126, 1/3 elk
            w = np.zeros(4)
            w[np.argsort(ulcer(126), kind="stable")[:3]] = 1 / 3
            return w * rem
        if naam == "E253":  # ulcerindex 126, kanteling 0,35/0,15 met trapsgewijze rem
            boven = sum(H[i, -1] > H[i, -63:].mean() for i in range(4))
            return twee(-ulcer(126), 0.35, 0.15) * (0.5 + 0.5 * boven / 4)
        if naam == "E254":  # ulcerindex 126 zonder rem
            return twee(-ulcer(126))
        if naam == "E255":  # ulcerindex 126 met breedterem en valrem
            niv = np.cumprod(1 + RR[:, -252:].mean(0))
            return twee(-ulcer(126)) * rem * (0.75 if niv[-1] < 0.85 * niv.max() else 1.0)
        return twee(-(rang(-dd(126).min(1)) + rang(ulcer(126)))) * rem  # E256: som van rangen van diepste val en ulcerindex 126
    if naam in tuple(f"E{i}" for i in range(257, 267)):  # ronde E257 tot en met E266: nieuwe families (loterij, beweeglijkheid van beweeglijkheid, versnelling, variantieverhouding, asymmetrische bèta, spreiding en scheefheid als belegd deel, winst/verlies-verhouding, leiderschap, kromming); geen breedterem
        def twee(score):  # de twee metalen met de hoogste score 0,35, de twee andere 0,15
            w = np.full(4, 0.15)
            w[np.argsort(-score, kind="stable")[:2]] = 0.35
            return w
        if naam == "E257":  # loterij: de twee metalen met de kleinste grootste dagstijging over 21 dagen
            return twee(-RR[:, -21:].max(1))
        if naam == "E258":  # beweeglijkheid van beweeglijkheid: spreiding van de 21-daagse beweeglijkheid (12 blokken van 21 dagen) gedeeld door het gemiddelde, de twee laagste
            b = np.array([RR[:, -21 * (k + 1) : len(RR[0]) - 21 * k].std(1) for k in range(11)])
            return twee(-(b.std(0) / b.mean(0)))
        if naam == "E259":  # versnelling: koersverandering laatste 63 dagen min die van de 63 dagen ervoor, de twee hoogste
            return twee((H[:, -1] / H[:, -64]) - (H[:, -64] / H[:, -127]))
        if naam == "E260":  # variantieverhouding: beweeglijkheid van 5-daagse rendementen gedeeld door die van dagrendementen x wortel 5 (250 dagen), de twee hoogste (meest trendmatig)
            lr = np.log(H[:, -251:])
            v5 = np.diff(lr[:, ::5], axis=1).var(1)
            v1 = np.diff(lr, axis=1).var(1) * 5
            return twee(v5 / v1)
        if naam == "E261":  # asymmetrische bèta: bèta op stijgdagen min bèta op daaldagen van het mandje (250 dagen), de twee hoogste
            x = RR[:, -250:]
            m = x.mean(0)
            def beta(sel):
                mm = m[sel] - m[sel].mean()
                return ((x[:, sel] - x[:, sel].mean(1, keepdims=True)) * mm).mean(1) / (mm ** 2).mean()
            return twee(beta(m > 0) - beta(m <= 0))
        if naam == "E262":  # spreiding als belegd deel: gelijk gewicht; 0,75 belegd als de spreiding van de 21-daagse koersverandering tussen de metalen boven de mediaan van het afgelopen jaar ligt
            sp = [np.std(H[:, -1 - k] / H[:, -22 - k]) for k in range(0, 230, 5)]
            return np.full(4, 0.25) * (0.75 if sp[0] > np.median(sp) else 1.0)
        if naam == "E263":  # scheefheid van het mandje als belegd deel: gelijk gewicht; 0,75 belegd als de scheefheid van de mandje-dagrendementen over 63 dagen negatief is
            m = RR[:, -63:].mean(0)
            s = ((m - m.mean()) ** 3).mean() / m.std() ** 3
            return np.full(4, 0.25) * (0.75 if s < 0 else 1.0)
        if naam == "E264":  # winst/verlies-verhouding: gemiddelde stijgdag gedeeld door gemiddelde daaldag (126 dagen), de twee hoogste
            x = RR[:, -126:]
            op = np.array([x[i][x[i] > 0].mean() for i in range(4)])
            neer = np.array([-x[i][x[i] < 0].mean() for i in range(4)])
            return twee(op / neer)
        if naam == "E265":  # leiderschap: hoe vaak het metaal in de laatste 12 blokken van 21 dagen bij de twee sterkste hoorde, de twee hoogste
            tel = np.zeros(4)
            for k in range(11):
                r = H[:, -1 - 21 * k] / H[:, -22 - 21 * k]
                tel[np.argsort(-r, kind="stable")[:2]] += 1
            return twee(tel)
        # E266: kromming: tweedegraads fit van de log-koers over 126 dagen, de twee met de grootste positieve kromming
        t = np.arange(126)
        return twee(np.array([np.polyfit(t, np.log(H[i, -126:]), 2)[0] for i in range(4)]))
    if naam in tuple(f"E{i}" for i in range(280, 290)):  # ronde E280 tot en met E289: klassieke indicatoren deel 2 (alleen slotkoersen), plus permutatie-entropie
        def twee(score):  # de twee metalen met de hoogste score 0,35, de twee andere 0,15
            w = np.full(4, 0.15)
            w[np.argsort(-score, kind="stable")[:2]] = 0.35
            return w
        def ema(x, n):  # exponentieel gemiddelde langs de laatste as, alfa 2/(n+1)
            a, uit = 2 / (n + 1), np.empty_like(x)
            uit[..., 0] = x[..., 0]
            for t in range(1, x.shape[-1]):
                uit[..., t] = a * x[..., t] + (1 - a) * uit[..., t - 1]
            return uit
        def wilder(x, n):
            a, uit = 1 / n, np.empty_like(x)
            uit[..., 0] = x[..., 0]
            for t in range(1, x.shape[-1]):
                uit[..., t] = a * x[..., t] + (1 - a) * uit[..., t - 1]
            return uit
        d = np.diff(H, axis=1)
        if naam == "E280":  # ADX op slotkoersen (14): (+DI min -DI) maal ADX, de twee hoogste
            tr = wilder(np.abs(d), 14)
            pdi, mdi = wilder(np.maximum(d, 0), 14) / tr, wilder(np.maximum(-d, 0), 14) / tr
            dx = np.abs(pdi - mdi) / (pdi + mdi + 1e-12)
            return twee((pdi[:, -1] - mdi[:, -1]) * wilder(dx, 14)[:, -1])
        if naam == "E281":  # Aroon 25: (dagen sinds laagste min dagen sinds hoogste) / 25, de twee hoogste
            x = H[:, -26:]
            return twee((x[:, ::-1].argmin(1) - x[:, ::-1].argmax(1)) / 25)
        if naam == "E282":  # CCI 20 op slotkoersen: de twee laagste (meest oververkocht)
            x = H[:, -20:]
            md = np.abs(x - x.mean(1, keepdims=True)).mean(1)
            return twee(-(x[:, -1] - x.mean(1)) / (0.015 * md))
        if naam == "E283":  # Williams %R 14 op slotkoersen: de twee laagste
            x = H[:, -14:]
            return twee(-(x[:, -1] - x.min(1)) / (x.max(1) - x.min(1) + 1e-12))
        if naam == "E284":  # TRIX 15: verandering van het drievoudig exponentieel gemiddelde van de log-koers, de twee hoogste
            t3 = ema(ema(ema(np.log(H), 15), 15), 15)
            return twee(t3[:, -1] - t3[:, -2])
        if naam == "E285":  # Ichimoku op slotkoersen: slot gedeeld door de bovenkant van de wolk (26 dagen terug berekend), de twee hoogste
            def mid(n, eind):
                x = H[:, eind - n : eind]
                return (x.max(1) + x.min(1)) / 2
            e = H.shape[1] - 26
            span_a = (mid(9, e) + mid(26, e)) / 2
            span_b = mid(52, e)
            return twee(H[:, -1] / np.maximum(span_a, span_b))
        if naam == "E286":  # KAMA (10, 2, 30): slot gedeeld door KAMA, de twee hoogste
            k = H[:, 10].copy()
            for t in range(11, H.shape[1]):
                er = np.abs(H[:, t] - H[:, t - 10]) / (np.abs(np.diff(H[:, t - 10 : t + 1], axis=1)).sum(1) + 1e-12)
                sc = (er * (2 / 3 - 2 / 31) + 2 / 31) ** 2
                k = k + sc * (H[:, t] - k)
            return twee(H[:, -1] / k)
        if naam == "E287":  # Hull-gemiddelde 55: helling over de laatste 5 dagen, de twee hoogste
            def wma(x, n):
                g = np.arange(1, n + 1, dtype=float)
                return np.stack([x[:, t - n + 1 : t + 1] @ g / g.sum() for t in range(n - 1, x.shape[1])], 1)
            ruw = 2 * wma(H, 27)[:, -(H.shape[1] - 54):] - wma(H, 55)
            hull = wma(ruw, 7)
            return twee(hull[:, -1] / hull[:, -6] - 1)
        if naam == "E288":  # Keltner 20 (gemiddelde 20, plus en min 2 x gemiddelde absolute dagbeweging 20): plaats in het kanaal, de twee laagste
            m = ema(H, 20)[:, -1]
            atr = np.abs(d[:, -20:]).mean(1)
            return twee(-(H[:, -1] - m) / (2 * atr))
        # E289: permutatie-entropie (orde 3, 126 dagen): de twee metalen met de laagste entropie (meest voorspelbaar patroon)
        x = H[:, -128:]
        ent = np.zeros(4)
        for i in range(4):
            pat = np.array([tuple(np.argsort(x[i, t : t + 3])) for t in range(126)])
            _, tel = np.unique(pat, axis=0, return_counts=True)
            p_ = tel / tel.sum()
            ent[i] = -(p_ * np.log(p_)).sum()
        return twee(-ent)
    if naam in tuple(f"E{i}" for i in range(290, 296)):  # ronde E290 tot en met E295: Kelly-dosering, regimemodellen (mengsel, verborgen Markov), Hurst
        def twee(score):
            w = np.full(4, 0.15)
            w[np.argsort(-score, kind="stable")[:2]] = 0.35
            return w
        def hmm_onrustig(x, iters=30):  # verborgen Markov-model met 2 normale toestanden (Baum-Welch); gefilterde kans op de onrustige toestand op de laatste dag
            mu, sd = np.array([x.mean(), x.mean()]), np.array([x.std() * 0.7, x.std() * 1.5])
            A, pi = np.array([[0.95, 0.05], [0.05, 0.95]]), np.array([0.5, 0.5])
            for _ in range(iters):
                b = np.exp(-0.5 * ((x[:, None] - mu) / sd) ** 2) / sd + 1e-300
                al, c = np.zeros((len(x), 2)), np.zeros(len(x))
                al[0] = pi * b[0]; c[0] = al[0].sum(); al[0] /= c[0]
                for t in range(1, len(x)):
                    al[t] = (al[t - 1] @ A) * b[t]; c[t] = al[t].sum(); al[t] /= c[t]
                be = np.ones((len(x), 2))
                for t in range(len(x) - 2, -1, -1):
                    be[t] = A @ (b[t + 1] * be[t + 1]) / c[t + 1]
                g = al * be; g /= g.sum(1, keepdims=True)
                xi = (al[:-1, :, None] * A[None] * (b[1:] * be[1:])[:, None, :]) / c[1:, None, None]
                A = xi.sum(0) / xi.sum((0, 2))[:, None]
                pi = g[0]
                mu = (g * x[:, None]).sum(0) / g.sum(0)
                sd = np.sqrt((g * (x[:, None] - mu) ** 2).sum(0) / g.sum(0)) + 1e-9
            return al[-1, int(np.argmax(sd))]
        if naam == "E290":  # Kelly op het mandje: belegd deel = gemiddeld / variantie van de mandje-dagrendementen over 252 dagen, begrensd tussen 0,5 en 1; gelijk gewicht
            m = RR[:, -252:].mean(0)
            return np.full(4, 0.25) * float(np.clip(m.mean() / m.var(), 0.5, 1.0))
        if naam == "E291":  # Kelly per metaal over 252 dagen: gemiddeld / variantie, begrensd tussen 0 en 0,5; som hooguit 1 (anders geschaald)
            x = RR[:, -252:]
            f = np.clip(x.mean(1) / x.var(1), 0, 0.5)
            return f / max(1.0, f.sum())
        if naam == "E292":  # half-Kelly per metaal over 126 dagen, begrensd tussen 0 en 0,5; som hooguit 1
            x = RR[:, -126:]
            f = np.clip(0.5 * x.mean(1) / x.var(1), 0, 0.5)
            return f / max(1.0, f.sum())
        if naam == "E293":  # verborgen Markov op het mandje (250 dagen): kans op de onrustige toestand boven 0,5: gelijk gewicht maal 0,75
            return np.full(4, 0.25) * (0.75 if hmm_onrustig(RR[:, -250:].mean(0)) > 0.5 else 1.0)
        if naam == "E294":  # verborgen Markov per metaal (250 dagen): de twee metalen met de kleinste kans op hun onrustige toestand 0,35
            return twee(-np.array([hmm_onrustig(RR[i, -250:]) for i in range(4)]))
        # E295: Hurst-exponent (herschaald bereik, vensters 8, 16, 32, 64, 125 dagen over 250 dagen): de twee hoogste 0,35
        def hurst(x):
            ns, rs = [8, 16, 32, 64, 125], []
            for n in ns:
                v = []
                for k in range(len(x) // n):
                    y = x[k * n : (k + 1) * n]
                    z = np.cumsum(y - y.mean())
                    if y.std() > 0:
                        v.append((z.max() - z.min()) / y.std())
                rs.append(np.mean(v))
            return np.polyfit(np.log(ns), np.log(rs), 1)[0]
        return twee(np.array([hurst(RR[i, -250:]) for i in range(4)]))
    if naam in tuple(f"E{i}" for i in range(296, 302)):  # ronde E296 tot en met E301: marktstructuur (absorptieverhouding, turbulentie) en voorlopers tussen metalen
        x = RR[:, -250:]
        def turb(t, n=250):  # Mahalanobis-afstand van de dagrendementen op dag t tot de verdeling van de n dagen ervoor (Kritzman en Li)
            ref = RR[:, t - n : t]
            d = RR[:, t] - ref.mean(1)
            return float(d @ np.linalg.solve(np.cov(ref), d))
        def absorptie(blok):  # aandeel van de variantie in de grootste eigenwaarde
            ev = np.linalg.eigvalsh(np.cov(blok))
            return ev[-1] / ev.sum()
        if naam == "E296":  # absorptieverhouding over 63 dagen hoger dan over 250 dagen: gelijk gewicht maal 0,75
            return np.full(4, 0.25) * (0.75 if absorptie(x[:, -63:]) > absorptie(x) else 1.0)
        if naam == "E297":  # absorptieverhouding over 21 dagen min die over 126 dagen groter dan 0,1: gelijk gewicht maal 0,75
            return np.full(4, 0.25) * (0.75 if absorptie(x[:, -21:]) - absorptie(x[:, -126:]) > 0.1 else 1.0)
        n_ = RR.shape[1]
        if naam == "E298":  # turbulentie: gemiddelde Mahalanobis-afstand over de laatste 10 dagen (tegen 120 dagen ervoor) boven 2 maal het aantal metalen: maal 0,75
            m = np.mean([turb(n_ - 1 - k, 120) for k in range(10)])
            return np.full(4, 0.25) * (0.75 if m > 8 else 1.0)
        if naam == "E299":  # turbulentie zonder samenhang-deel: alleen de 20 dagen; boven het 80e percentiel van de afgelopen 120 dagen: maal 0,75
            reeks = np.array([turb(n_ - 1 - k, 120) for k in range(120)])[::-1]
            gem = np.convolve(reeks, np.ones(20) / 20, mode="valid")
            return np.full(4, 0.25) * (0.75 if gem[-1] > np.percentile(gem, 80) else 1.0)
        if naam == "E300":  # voorlopers: per metaal de som van de correlaties van zijn dagrendement met het rendement van de andere drie de dag erna (250 dagen); het metaal dat het meest gevolgd wordt telt niet, de twee metalen die het sterkst volgen op het gisteren van de anderen en wier voorlopers gisteren stegen 0,35
            score = np.zeros(4)
            for i in range(4):
                for j in range(4):
                    if i != j:
                        c = np.corrcoef(x[j, :-1], x[i, 1:])[0, 1]
                        score[i] += c * RR[j, -1]
            w = np.full(4, 0.15)
            w[np.argsort(-score, kind="stable")[:2]] = 0.35
            return w
        # E301: korte turbulentie per metaal: |dagrendement| van de laatste 5 dagen gedeeld door de beweeglijkheid over 250 dagen; de twee rustigste 0,35
        z = np.abs(RR[:, -5:]).mean(1) / x.std(1)
        w = np.full(4, 0.15)
        w[np.argsort(z, kind="stable")[:2]] = 0.35
        return w
    if naam in tuple(f"E{i}" for i in range(307, 317)):  # ronde E307 tot en met E316: kleinere vernieuwingen (robuust momentum, weekpatronen, rangstabiliteit, ladingen)
        def twee(score):
            w = np.full(4, 0.15)
            w[np.argsort(-score, kind="stable")[:2]] = 0.35
            return w
        x = RR[:, -250:]
        if naam == "E307":  # lading op de eerste hoofdcomponent van de dagrendementen (250 dagen): de twee kleinste ladingen 0,35
            ev, vec = np.linalg.eigh(np.corrcoef(x))
            return twee(-np.abs(vec[:, -1]))
        if naam == "E308":  # mediaan dagrendement over 63 dagen: de twee hoogste
            return twee(np.median(RR[:, -63:], 1))
        if naam == "E309":  # getrimd gemiddelde dagrendement over 126 dagen (zonder de 5 procent hoogste en laagste dagen): de twee hoogste
            y = np.sort(RR[:, -126:], 1)[:, 6:-6]
            return twee(y.mean(1))
        if naam == "E310":  # aandeel stijgende weken (vrijdag tot vrijdag benaderd als blokken van 5 dagen) over 50 weken: de twee hoogste
            wk = H[:, -251::5]
            return twee((np.diff(wk, axis=1) > 0).mean(1))
        if naam == "E311":  # rangstabiliteit: hoe vaak het metaal in de laatste 12 blokken van 21 dagen van rang wisselde; de twee stabielste 0,35
            rangen = np.array([np.argsort(np.argsort(-(H[:, -1 - 21 * k] / H[:, -22 - 21 * k]))) for k in range(11)])
            return twee(-(np.diff(rangen, axis=0) != 0).sum(0).astype(float))
        if naam == "E312":  # korte rust: beweeglijkheid over 5 dagen gedeeld door die over 21 dagen, de twee laagste
            return twee(-(RR[:, -5:].std(1) / RR[:, -21:].std(1)))
        if naam == "E313":  # weekomkering: de twee metalen met de laagste koersverandering over de laatste 5 dagen
            return twee(-(H[:, -1] / H[:, -6]))
        if naam == "E314":  # maandrendement-scheefheid: scheefheid van de 12 rendementen over blokken van 21 dagen, de twee laagste
            m = np.array([H[:, -1 - 21 * k] / H[:, -22 - 21 * k] - 1 for k in range(11)])
            sk = ((m - m.mean(0)) ** 3).mean(0) / m.std(0) ** 3
            return twee(-sk)
        if naam == "E315":  # aandeel blokken van 21 dagen met verlies over 11 blokken: de twee laagste
            m = np.array([H[:, -1 - 21 * k] / H[:, -22 - 21 * k] - 1 for k in range(11)])
            return twee(-(m < 0).mean(0))
        # E316: grootste maandwinst min grootste maandverlies (11 blokken van 21 dagen), de twee hoogste
        m = np.array([H[:, -1 - 21 * k] / H[:, -22 - 21 * k] - 1 for k in range(11)])
        return twee(m.max(0) + m.min(0))
    if naam in tuple(f"E{i}" for i in range(327, 334)):  # ronde E327 tot en met E333: prestatieverhoudingen per metaal (Sortino, Omega, Calmar, winst/pijn, staartverhouding, Rachev, opwaarts potentieel)
        def twee(score):
            w = np.full(4, 0.15)
            w[np.argsort(-score, kind="stable")[:2]] = 0.35
            return w
        x = RR[:, -126:]
        if naam == "E327":  # Sortino over 126 dagen: gemiddelde / neerwaartse afwijking
            return twee(x.mean(1) / np.sqrt((np.minimum(x, 0) ** 2).mean(1)))
        if naam == "E328":  # Omega (drempel 0) over 126 dagen: som winsten / som verliezen
            return twee(np.maximum(x, 0).sum(1) / (-np.minimum(x, 0).sum(1)))
        if naam == "E329":  # Calmar over 252 dagen: koersverandering / diepste val
            y = H[:, -252:]
            return twee((y[:, -1] / y[:, 0] - 1) / (1 - y / np.maximum.accumulate(y, axis=1)).max(1))
        if naam == "E330":  # winst/pijn over 11 blokken van 21 dagen: som blokrendementen / som absolute verliesblokken
            m = np.array([H[:, -1 - 21 * k] / H[:, -22 - 21 * k] - 1 for k in range(11)])
            return twee(m.sum(0) / (-np.minimum(m, 0).sum(0) + 1e-9))
        if naam == "E331":  # staartverhouding over 252 dagen: 95e percentiel / absolute 5e percentiel van de dagrendementen
            y = RR[:, -252:]
            return twee(np.percentile(y, 95, axis=1) / -np.percentile(y, 5, axis=1))
        if naam == "E332":  # Rachev (5 procent) over 252 dagen: gemiddelde van de beste 5 procent dagen / absolute gemiddelde van de slechtste 5 procent
            y = np.sort(RR[:, -252:], 1)
            return twee(y[:, -13:].mean(1) / -y[:, :13].mean(1))
        # E333: opwaarts potentieel over 126 dagen: gemiddelde winst boven 0 / neerwaartse afwijking
        return twee(np.maximum(x, 0).mean(1) / np.sqrt((np.minimum(x, 0) ** 2).mean(1)))
    if naam in tuple(f"E{i}" for i in range(334, 340)):  # ronde E334 tot en met E339: stemmen over kantelingen (som van de gewichten, daarna de twee hoogste 0,35)
        delen = {"E334": ["E260", "E300", "E313"], "E335": ["E260", "E300", "E313", "E314", "E333"], "E336": ["E260", "E333"],
                 "E337": ["E300", "E313", "E333"], "E338": ["E260", "E300"], "E339": ["E313", "E314", "E333"]}[naam]
        stem = np.sum([nieuw_w(d, H, RR) for d in delen], axis=0)
        w = np.full(4, 0.15)
        w[np.argsort(-stem, kind="stable")[:2]] = 0.35
        return w
    if naam in tuple(f"E{i}" for i in range(351, 357)):  # gevoeligheid van de absorptierem: E347 (stem over vijf kantelingen) met een andere instelling van de rem
        kort, lang, factor = {"E351": (42, 250, 0.75), "E352": (126, 250, 0.75), "E353": (63, 200, 0.75),
                              "E354": (63, 250, 0.5), "E355": (63, 250, 0.9), "E356": (21, 250, 0.75)}[naam]
        x = RR[:, -lang:]
        def absorptie(blok):
            ev = np.linalg.eigvalsh(np.cov(blok))
            return ev[-1] / ev.sum()
        return nieuw_w("E335", H, RR) * (factor if absorptie(x[:, -kort:]) > absorptie(x) else 1.0)
    if naam in tuple(f"E{i}" for i in range(357, 363)):  # ronde E357 tot en met E362: signaalverwerking (cycli, SSA, AR-voorspelling, Kalman) en verdelingsverschuiving
        def twee(score):
            w = np.full(4, 0.15)
            w[np.argsort(-score, kind="stable")[:2]] = 0.35
            return w
        lg = np.log(H[:, -252:])
        if naam in ("E357", "E358"):  # dominante cyclus (Fourier van de ontdane log-koers over 252 of 126 dagen, perioden 20-126 dagen): de twee met de grootste verwachte stijging over de komende 21 dagen volgens die ene cyclus
            n = 252 if naam == "E357" else 126
            score = np.zeros(4)
            t = np.arange(n)
            for i in range(4):
                y = lg[i, -n:]
                y = y - np.polyval(np.polyfit(t, y, 1), t)
                F = np.fft.rfft(y)
                f = np.fft.rfftfreq(n)
                ok = (f >= 1 / 126) & (f <= 1 / 20)
                k = np.flatnonzero(ok)[np.argmax(np.abs(F[ok]))]
                amp, fase = np.abs(F[k]) * 2 / n, np.angle(F[k])
                golf = lambda tt: amp * np.cos(2 * np.pi * f[k] * tt + fase)
                score[i] = golf(n - 1 + 21) - golf(n - 1)
            return twee(score)
        if naam == "E359":  # SSA (venster 42 dagen, eerste 2 componenten) op de log-koers van 252 dagen: helling van de reconstructie over de laatste 10 dagen, de twee hoogste
            score = np.zeros(4)
            L = 42
            for i in range(4):
                y = lg[i]
                K = len(y) - L + 1
                X = np.stack([y[j : j + L] for j in range(K)], 1)
                U, S, Vt = np.linalg.svd(X, full_matrices=False)
                Xr = (U[:, :2] * S[:2]) @ Vt[:2]
                rec, tel = np.zeros(len(y)), np.zeros(len(y))
                for j in range(K):
                    rec[j : j + L] += Xr[:, j]
                    tel[j : j + L] += 1
                rec /= tel
                score[i] = rec[-1] - rec[-11]
            return twee(score)
        if naam == "E360":  # AR(5) op de dagrendementen (250 dagen, kleinste kwadraten): voorspelde som van de komende 21 dagen, de twee hoogste
            score = np.zeros(4)
            for i in range(4):
                x = RR[i, -250:]
                X = np.c_[np.ones(245), np.stack([x[5 - j - 1 : 250 - j - 1] for j in range(5)], 1)]
                b = np.linalg.lstsq(X, x[5:], rcond=None)[0]
                hist_ = list(x[-5:])
                som = 0.0
                for _ in range(21):
                    v = b[0] + sum(b[1 + j] * hist_[-1 - j] for j in range(5))
                    hist_.append(v)
                    som += v
                score[i] = som
            return twee(score)
        if naam == "E361":  # Kalman, lokaal lineaire trend op de log-koers (ruis: waarneming = variantie dagrendement, helling 1/100 daarvan): geschatte helling gedeeld door haar standaardfout, de twee hoogste
            score = np.zeros(4)
            for i in range(4):
                y = lg[i]
                r = np.var(np.diff(y))
                Q = np.diag([r * 0.1, r * 0.01])
                F_ = np.array([[1.0, 1.0], [0.0, 1.0]])
                xs, Pk = np.array([y[0], 0.0]), np.eye(2) * r
                for obs in y[1:]:
                    xs, Pk = F_ @ xs, F_ @ Pk @ F_.T + Q
                    S_ = Pk[0, 0] + r
                    K_ = Pk[:, 0] / S_
                    xs = xs + K_ * (obs - xs[0])
                    Pk = Pk - np.outer(K_, Pk[0])
                score[i] = xs[1] / np.sqrt(Pk[1, 1])
            return twee(score)
        # E362: verdelingsverschuiving: Kolmogorov-Smirnov-afstand tussen de dagrendementen van de laatste 21 dagen en de 229 dagen daarvoor; de twee kleinste (meest stabiel) 0,35
        score = np.zeros(4)
        for i in range(4):
            a_, b_ = np.sort(RR[i, -21:]), np.sort(RR[i, -250:-21])
            z = np.r_[a_, b_]
            score[i] = np.abs(np.searchsorted(a_, z, side="right") / len(a_) - np.searchsorted(b_, z, side="right") / len(b_)).max()
        return twee(-score)
    if naam in ROBUUST:  # gevoeligheid van E52: basisregel met rem op de breedte, met één afwijkende instelling
        basis, terug, ma, minimaal, factor, hoog, laag = ROBUUST[naam]
        if basis == "E37":
            r = H[:, -1] / H[:, -1 - terug] - 1
            w = np.full(4, laag)
            w[np.argsort(r)[:2]] = hoog
        else:
            w = nieuw_w(basis, H, RR)
        boven = sum(H[i, -1] > H[i, -ma:].mean() for i in range(4))
        return w * (1.0 if boven >= minimaal else factor)
    if naam in COMBI:  # combinaties van eerdere regels (E47 tot en met E56)
        soort, delen = COMBI[naam][0], COMBI[naam][1]
        extra = COMBI[naam][2:]
        ws = [nieuw_w(d, H, RR) for d in delen]
        if soort == "vol":  # eerste regel maal omgekeerde beweeglijkheid (252 dagen), samen 1
            w = ws[0] / RR[:, -252:].std(1)
            return w / w.sum()
        if soort == "gembreedte":  # gemiddelde, daarna vermenigvuldigd met de factor als minder dan het minimum aantal metalen boven het 63-daags gemiddelde staat
            boven = sum(H[i, -1] > H[i, -63:].mean() for i in range(4))
            return np.mean(ws, axis=0) * (1.0 if boven >= extra[0] else extra[1])
        if soort == "gemrem":  # gemiddelde, daarna vermenigvuldigd met de factor als de mandje-index meer dan de drempel onder zijn top van 252 dagen staat
            niv = np.cumprod(1 + RR[:, -252:].mean(0))
            return np.mean(ws, axis=0) * (extra[1] if niv[-1] < (1 - extra[0]) * niv.max() else 1.0)
        if soort == "absorptierem":  # gewichten van de regel maal het belegde deel van E296 (0,75 als de absorptieverhouding over 63 dagen boven die over 250 dagen ligt)
            return ws[0] * nieuw_w("E296", H, RR).sum()
        if soort == "gem":  # gemiddelde van de gewichten
            return np.mean(ws, axis=0)
        if soort == "breedte":  # halveren als minder dan 3 van de 4 metalen boven hun gemiddelde van 63 dagen staan
            boven = sum(H[i, -1] > H[i, -63:].mean() for i in range(4))
            return ws[0] * (1.0 if boven >= 3 else 0.5)
        niv = np.cumprod(1 + RR[:, -252:].mean(0))  # "rem": halveren als de mandje-index >15 procent onder zijn top van 252 dagen staat
        return ws[0] * (0.5 if niv[-1] < 0.85 * niv.max() else 1.0)
    if naam in ("E37", "E38"):  # 1-maands omkering / 1-maands momentum: de twee zwakste resp. sterkste van de laatste 21 dagen
        r21 = H[:, -1] / H[:, -22] - 1
        w = np.full(4, 0.15)
        w[np.argsort(r21 if naam == "E37" else -r21)[:2]] = 0.35
        return w
    if naam == "E39":  # scheefheid: de twee metalen met de hoogste scheefheid van de dagrendementen (252 dagen)
        x = RR[:, -252:]
        sk = ((x - x.mean(1, keepdims=True)) ** 3).mean(1) / x.std(1) ** 3
        w = np.full(4, 0.15)
        w[np.argsort(-sk)[:2]] = 0.35
        return w
    if naam == "E40":  # dikke staarten: het metaal met de hoogste kurtosis 0,1, de rest 0,3
        x = RR[:, -252:]
        ku = ((x - x.mean(1, keepdims=True)) ** 4).mean(1) / x.std(1) ** 4
        w = np.full(4, 0.3)
        w[np.argmax(ku)] = 0.1
        return w
    if naam == "E41":  # dicht bij het laagste slot van 252 dagen (binnen 10 procent): 0,125, anders 0,25
        return np.array([0.125 if H[i, -1] < 1.1 * H[i, -252:].min() else 0.25 for i in range(4)])
    if naam == "E42":  # smalste bandbreedte (hoogste slot gedeeld door laagste slot, 252 dagen): twee smalste 0,35
        bw = H[:, -252:].max(1) / H[:, -252:].min(1)
        w = np.full(4, 0.15)
        w[np.argsort(bw)[:2]] = 0.35
        return w
    if naam == "E43":  # aandeel stijgende dagen over 252 dagen: de twee hoogste 0,35
        aandeel = (RR[:, -252:] > 0).mean(1)
        w = np.full(4, 0.15)
        w[np.argsort(-aandeel)[:2]] = 0.35
        return w
    if naam == "E44":  # trendsterkte: t-waarde van de helling van de log-koers over 126 dagen boven 2: 0,25, anders 0,125
        t = np.arange(126)
        uit = []
        for i in range(4):
            y = np.log(H[i, -126:])
            b = np.polyfit(t, y, 1)
            res = y - np.polyval(b, t)
            se = np.sqrt((res ** 2).sum() / 124 / ((t - t.mean()) ** 2).sum())
            uit.append(0.25 if b[0] / se > 2 else 0.125)
        return np.array(uit)
    if naam == "E45":  # weinig gelijkloop met goud over 63 dagen (correlatie onder 0,5): gewicht 0,35, anders 0,15, daarna samen 1 genormeerd
        c = np.corrcoef(RR[:, -63:])[0]
        w = np.where(c < 0.5, 0.35, 0.15)
        return w / w.sum()  # samen 1
    if naam == "E46":  # omgekeerde bèta ten opzichte van de mandje-index (252 dagen), samen 1
        m = RR[:, -252:].mean(0)
        beta = np.array([np.cov(RR[i, -252:], m)[0, 1] / m.var(ddof=1) for i in range(4)])
        w = 1 / np.clip(beta, 0.1, None)
        return w / w.sum()
    if naam == "E27":  # diversifier
        c = np.corrcoef(RR[:, -252:])
        gem = np.clip((c.sum(1) - 1) / 3, 0.05, None)
        w = 1 / gem
        return w / w.sum()
    if naam == "E28":  # industrieel (platina, palladium) tegen monetair (goud, zilver)
        r63 = H[:, -1] / H[:, -64] - 1
        w = np.full(4, 0.15)
        if r63[2:].mean() > r63[:2].mean():
            w[2:] = 0.35
        else:
            w[:2] = 0.35
        return w
    if naam == "E29":
        w = np.full(4, 0.2)
        w[np.argmax(mom)] = 0.4
        return w
    if naam == "E30":
        w = np.full(4, 0.25)
        w[np.argmin(mom)] = 0.125
        return w
    if naam == "E31":
        iv = 1 / RR[:, -126:].std(1)
        return iv / iv.sum()
    if naam == "E32":
        niv = np.cumprod(1 + RR[:, -22:].mean(0))
        return np.full(4, 0.25 if niv[-1] > 1 else 0.2)
    if naam == "E33":
        dicht = H[:, -252:][:, :].copy()
        nabij = H[:, -1] / dicht.max(1)
        w = np.full(4, 0.15)
        w[np.argsort(-nabij)[:2]] = 0.35
        return w
    if naam == "E34":
        onder = [H[i, -1] < H[i, -210:].mean() for i in (2, 3)]
        return np.array([0.25, 0.25, 0.125, 0.125]) if all(onder) else np.full(4, 0.25)
    if naam == "E35":
        return np.array([0.125 if H[i, -1] < 0.9 * H[i, -63:].max() else 0.25 for i in range(4)])
    # E36
    boven = sum(H[i, -1] > H[i, -63:].mean() for i in range(4))
    return np.full(4, 0.25 if boven >= 3 else 0.125)


CTX_REGELS = tuple(f"E{i}" for i in range(267, 273)) + tuple(f"E{i}" for i in range(273, 280)) + tuple(f"E{i}" for i in range(302, 307)) + tuple(f"E{i}" for i in range(340, 347)) + ("E348", "E349", "E350")  # regels die meer zien dan de vier koersen: wisselkoers, ECB-rente, kalender
_CTX: dict = {}  # per beslissing gezet door zeef(): "maanden" (maand 1-12 per dag), "prijs" (dagen, 4), "eurusd" (dagen,), "rente" (dagen,), "maand" (beslismaand); alles tot en met de dag ervoor


def _maandgrenzen(maanden: np.ndarray) -> np.ndarray:
    """Indexen van de eerste dag van elke (gedeeltelijke) maand in de geschiedenis."""
    return np.flatnonzero(np.r_[True, maanden[1:] != maanden[:-1]])


def _simplex(v: np.ndarray) -> np.ndarray:
    """Projectie op {w >= 0, som 1}."""
    u = np.sort(v)[::-1]
    c = np.cumsum(u) - 1
    k = np.flatnonzero(u - c / np.arange(1, len(v) + 1) > 0)[-1]
    return np.maximum(v - c[k] / (k + 1), 0)


def leer_w(naam: str, c: dict) -> np.ndarray:
    """Gewichten (4,) voor E273 tot en met E279: voorspellen uit het verleden en portefeuilles uit de leer van online beleggen en optimalisatie."""
    P = c["prijs"]
    g = _maandgrenzen(c["maanden"])[1:]  # maandstarts met een hele maand ervoor
    g = g[g >= 252]  # genoeg voorgeschiedenis voor de kenmerken
    def kenmerken(t):  # per metaal: koersverandering 21, 63, 126 dagen tot dag t (exclusief)
        return np.stack([P[t - 1] / P[t - 1 - n] - 1 for n in (21, 63, 126)], 1)
    def twee(score):
        w = np.full(4, 0.15)
        w[np.argsort(-score, kind="stable")[:2]] = 0.35
        return w
    nu = len(P)
    if naam in ("E273", "E274", "E275"):
        voorbeelden = [t for t in g if t + 21 <= nu]  # alleen maanden waarvan de volgende 21 dagen al voorbij zijn
        if len(voorbeelden) < 24:
            return np.full(4, 0.25)
        X = np.array([kenmerken(t) for t in voorbeelden])  # (n, 4, 3)
        Y = np.array([P[t - 1 + 21] / P[t - 1] - 1 for t in voorbeelden])  # (n, 4)
        x_nu = kenmerken(nu)
        if naam == "E274":  # gepoolde lineaire regressie (alle metalen samen) van de volgende 21 dagen op de drie kenmerken
            A = np.c_[np.ones(X.shape[0] * 4), X.reshape(-1, 3)]
            b = np.linalg.lstsq(A, Y.reshape(-1), rcond=None)[0]
            return twee(np.c_[np.ones(4), x_nu] @ b)
        k = 10 if naam == "E273" else 25  # analogen: de k maanden waarvan de toestand van alle vier metalen het meest op nu lijkt
        if naam == "E275":  # met beweeglijkheid over 63 dagen als vierde kenmerk per metaal
            vol = lambda t: (np.diff(P[t - 64 : t], axis=0) / P[t - 64 : t - 1]).std(0)
            X = np.concatenate([X, np.array([vol(t) for t in voorbeelden])[:, :, None] * 10], 2)
            x_nu = np.c_[x_nu, vol(nu) * 10]
        afstand = ((X - x_nu) ** 2).sum((1, 2))
        return twee(Y[np.argsort(afstand, kind="stable")[:k]].mean(0))
    m = np.array([P[b - 1] / P[a - 1] for a, b in zip(g[:-1], g[1:])])  # maandelijkse koersverhoudingen (n, 4), alleen afgesloten maanden
    if naam == "E276":  # exponentiated gradient (Helmbold e.a.), eta 0,5, gelijk gewicht als start, maand voor maand nagespeeld
        w = np.full(4, 0.25)
        for x in m:
            w = w * np.exp(0.5 * x / (w @ x))
            w = w / w.sum()
        return w
    if naam == "E277":  # beste vaste herschikte verdeling achteraf over de laatste 36 afgesloten maanden, op een rooster in stappen van 0,1
        rooster = np.array([(a, b, c_, 10 - a - b - c_) for a in range(11) for b in range(11 - a) for c_ in range(11 - a - b)], float) / 10
        if len(m) < 12:
            return np.full(4, 0.25)
        verm = np.log(rooster @ m[-36:].T).sum(1)
        return rooster[int(np.argmax(verm))]
    R = np.diff(P[-253:], axis=0) / P[-253:-1]
    if naam == "E278":  # grootste spreidingsverhouding (Choueifaty), long only, beweeglijkheid en samenhang over 63 dagen
        S = np.cov(R[-63:].T)
        sd = np.sqrt(np.diag(S))
        w = np.full(4, 0.25)
        for _ in range(500):
            pv = np.sqrt(w @ S @ w)
            grad = sd / pv - (w @ sd) * (S @ w) / pv ** 3
            w = _simplex(w + 0.01 * grad / np.abs(grad).max())
        return w
    # E279: grootste Sharpe met krimp: verwachting = helft eigen gemiddelde over 252 dagen + helft gemiddelde van de vier, samenhang 252 dagen, long only
    mu = R.mean(0)
    mu = 0.5 * mu + 0.5 * mu.mean()
    S = np.cov(R.T)
    w = np.full(4, 0.25)
    for _ in range(500):
        pv = np.sqrt(w @ S @ w)
        grad = mu / pv - (w @ mu) * (S @ w) / pv ** 3
        w = _simplex(w + 0.01 * grad / (np.abs(grad).max() + 1e-12))
    return w


def ctx_w(naam: str, c: dict) -> np.ndarray:
    """Gewichten (4,) voor E267 tot en met E272 uit de context ``c`` (zie _CTX). Volgorde goud, zilver, platina, palladium."""
    if naam in tuple(f"E{i}" for i in range(273, 280)):
        return leer_w(naam, c)
    if naam in ("E348", "E349", "E350"):  # bijna-doorkomers met regelrotatie of patronen, maal het belegde deel van E296 (absorptierem)
        basis = {"E348": "E341", "E349": "E343", "E350": "E345"}[naam]
        Hn = c["prijs"][-253:].T
        return ctx_w(basis, c) * nieuw_w("E296", Hn, np.diff(Hn, axis=1) / Hn[:, :-1]).sum()
    if naam in tuple(f"E{i}" for i in range(344, 347)):  # patronen leren uit de eigen geschiedenis (gepoold over de vier metalen), alleen afgesloten maanden
        P = c["prijs"]
        g = _maandgrenzen(c["maanden"])
        if g[-1] != 0:
            g = np.r_[g, len(P)]  # einde van de laatste afgesloten maand
        m = np.array([P[b - 1] / P[a - 1] - 1 for a, b in zip(g[1:-1], g[2:])])  # maandrendementen (n, 4), oud naar nieuw
        if len(m) < 30:
            return np.full(4, 0.25)
        def twee(score):
            w = np.full(4, 0.15)
            w[np.argsort(-score, kind="stable")[:2]] = 0.35
            return w
        if naam in ("E344", "E345"):  # kans op een stijgende volgende maand gegeven de tekens van de laatste 2 (E344) of 3 (E345) maanden
            k = 2 if naam == "E344" else 3
            teken = (m > 0).astype(int)
            code = sum(teken[k - 1 - j : len(m) - j] * (2 ** j) for j in range(k))  # patroon dat eindigt in maand t (t = k-1 .. n-1)
            volgend = teken[k:]
            tel = np.ones((2 ** k, 2))  # Laplace: 1 erbij
            for c_, v in zip(code[:-1].reshape(-1), volgend.reshape(-1)):
                tel[c_, v] += 1
            kans = tel[:, 1] / tel.sum(1)
            return twee(kans[code[-1]])
        # E346: gemiddeld volgend maandrendement in de cel van (terzijl van het maandrendement, terzijl van het 6-maands rendement), grenzen uit de hele geschiedenis
        r6 = np.array([np.prod(1 + m[t - 5 : t + 1], axis=0) - 1 for t in range(5, len(m))])  # (n-5, 4), eindigt in maand t
        r1 = m[5:]
        q1, q6 = np.quantile(r1[:-1], [1 / 3, 2 / 3]), np.quantile(r6[:-1], [1 / 3, 2 / 3])
        b1, b6 = np.digitize(r1, q1), np.digitize(r6, q6)
        y = m[6:]
        som, n_ = np.zeros((3, 3)), np.zeros((3, 3))
        for i in range(4):
            for t in range(len(y)):
                som[b1[t, i], b6[t, i]] += y[t, i]
                n_[b1[t, i], b6[t, i]] += 1
        verw = som / np.maximum(n_, 1)
        return twee(np.array([verw[b1[-1, i], b6[-1, i]] for i in range(4)]))
    if naam in tuple(f"E{i}" for i in range(340, 344)):  # regelrotatie: volg de kanteling die over de laatste maanden het best werkte (nagespeeld, zonder kosten)
        P = c["prijs"]
        kandidaten = ["E260", "E300", "E313", "E314", "E333"] + (["E37", "E150"] if naam == "E342" else [])
        maanden = 6 if naam == "E341" else 12
        g = _maandgrenzen(c["maanden"])
        g = g[g >= 254]
        if len(g) < maanden + 1:
            return np.full(4, 0.25)
        def w_op(d, t):  # gewichten van kandidaat d op de maandstart t (koersen tot en met dag t-1)
            Hh = P[t - 253 : t].T
            return nieuw_w(d, Hh, np.diff(Hh, axis=1) / Hh[:, :-1])
        perioden = list(zip(g[-maanden - 1 : -1], g[-maanden:]))
        if g[-1] != len(P):
            perioden = list(zip(g[-maanden:], list(g[-maanden + 1 :]) + [len(P)]))
        uitkomst = []
        for d in kandidaten:
            groei = 1.0
            for a_, b_ in perioden:
                groei *= 1 + w_op(d, a_) @ (P[b_ - 1] / P[a_ - 1] - 1)
            uitkomst.append(groei)
        keuze = kandidaten[int(np.argmin(uitkomst) if naam == "E343" else np.argmax(uitkomst))]
        Hn = P[-253:].T
        return nieuw_w(keuze, Hn, np.diff(Hn, axis=1) / Hn[:, :-1])
    if naam in tuple(f"E{i}" for i in range(302, 307)):  # lange horizons (3 tot 4 jaar); gelijk gewicht zolang de geschiedenis te kort is
        P = c["prijs"]
        nodig = 1009 if naam == "E303" else 757
        if len(P) < nodig:
            return np.full(4, 0.25)
        def twee(score):
            w = np.full(4, 0.15)
            w[np.argsort(-score, kind="stable")[:2]] = 0.35
            return w
        if naam == "E302":  # omkering 36 maanden (DeBondt en Thaler): de twee metalen met de laagste koersverandering over 756 dagen 0,35
            return twee(-(P[-1] / P[-757] - 1))
        if naam == "E303":  # omkering 48 maanden (1008 dagen)
            return twee(-(P[-1] / P[-1009] - 1))
        if naam == "E304":  # 12-1 momentum min koersverandering over 756 dagen: de twee hoogste
            return twee((P[-22] / P[-253] - 1) - (P[-1] / P[-757] - 1))
        if naam == "E305":  # koers gedeeld door het gemiddelde slot van 756 dagen: de twee laagste
            return twee(-(P[-1] / P[-756:].mean(0)))
        # E306: mandje (gelijk gewogen index) boven zijn gemiddelde van 756 dagen: gelijk gewicht maal 0,75, anders 0,25 elk
        idx = (P[-756:] / P[-756]).mean(1)
        return np.full(4, 0.25) * (0.75 if idx[-1] > idx.mean() else 1.0)
    P, fx, rente = c["prijs"], c["eurusd"], c["rente"]
    if naam == "E267":  # valuta-kanteling: is de euro over 63 dagen gedaald tegen de dollar, dan goud en zilver 0,35 (platina, palladium 0,15), anders omgekeerd
        w = np.array([0.35, 0.35, 0.15, 0.15])
        return w if fx[-1] < fx[-64] else w[::-1].copy()
    if naam == "E268":  # dollar als belegd deel: gelijk gewicht; staat EUR/USD boven zijn gemiddelde van 200 dagen, dan maal 0,75
        return np.full(4, 0.25) * (0.75 if fx[-1] > fx[-200:].mean() else 1.0)
    if naam == "E269":  # de twee metalen met de kleinste absolute correlatie tussen hun dagrendement in euro en dat van EUR/USD (126 dagen) 0,35
        x = np.diff(P[-127:], axis=0) / P[-127:-1]
        f = np.diff(fx[-127:]) / fx[-127:-1]
        corr = np.array([abs(np.corrcoef(x[:, i], f)[0, 1]) for i in range(4)])
        w = np.full(4, 0.15)
        w[np.argsort(corr, kind="stable")[:2]] = 0.35
        return w
    if naam == "E270":  # seizoensmomentum: gemiddeld dagrendement per metaal in dezelfde kalendermaand in alle eerdere jaren, de twee hoogste 0,35
        x = np.diff(P, axis=0) / P[:-1]
        sel = c["maanden"][1:] == c["maand"]
        w = np.full(4, 0.25)
        if sel.sum() >= 15:
            w = np.full(4, 0.15)
            w[np.argsort(-x[sel].mean(0), kind="stable")[:2]] = 0.35
        return w
    if naam == "E271":  # rente als belegd deel: gelijk gewicht; is de ECB-depositorente hoger dan 182 handelsdagen eerder, dan maal 0,75
        return np.full(4, 0.25) * (0.75 if rente[-1] > rente[-183] else 1.0)
    # E272: rentekanteling: is de depositorente hoger dan 182 handelsdagen eerder, dan platina en palladium 0,35 (goud, zilver 0,15), anders goud en zilver 0,35
    w = np.array([0.15, 0.15, 0.35, 0.35])
    return w if rente[-1] > rente[-183] else w[::-1].copy()


def gewichten_regel(naam: str, hist: dict[str, np.ndarray]) -> dict[str, float]:
    """Gewichten voor één beslismoment uit de dagkoersen tot dan (arrays per metaal, oud naar nieuw)."""
    if naam == "I1":  # 0,25 per metaal als het laatste slot boven het gemiddelde van de laatste 210 dagen ligt
        return {n: 0.25 if hist[n][-1] > hist[n][-210:].mean() else 0.0 for n in NAMEN}
    if naam == "E1":  # ensemble van vijf ja/nee-indicatoren per metaal; gewicht 0,25 x (aantal ja) / 5
        uit = {}
        for n in NAMEN:
            h = hist[n]
            r = np.diff(h) / h[:-1]
            ja = [
                h[-1] > h[-210:].mean(),                      # trend 210 dagen
                h[-22] / h[-253] - 1 > 0,                     # 12-1 momentum (252 dagen min de laatste 21)
                h[-1] / h[-64] - 1 > 0,                       # 63 dagen momentum
                r[-63:].std() < r[-252:].std(),               # rustiger dan het jaar
                h[-1] >= 0.85 * h[-252:].max(),               # niet diep onder de top
            ]
            uit[n] = 0.25 * sum(bool(x) for x in ja) / 5
        return uit
    if naam == "E2":  # noodrem: uit bij >25 procent onder de top van 252 dagen, terug boven het gemiddelde van 63 dagen
        uit = {}
        for n in NAMEN:
            h = hist[n]
            if h[-1] < 0.75 * h[-252:].max():
                _NOOD[n] = True
            elif _NOOD.get(n) and h[-1] > h[-63:].mean():
                _NOOD[n] = False
            uit[n] = 0.0 if _NOOD.get(n) else 0.25
        return uit
    if naam == "E3":  # schrap de zwakste op 12-1 momentum, de drie anderen 1/3
        mom = {n: hist[n][-22] / hist[n][-253] for n in NAMEN}
        zwak = min(NAMEN, key=lambda n: mom[n])
        return {n: 0.0 if n == zwak else 1 / 3 for n in NAMEN}
    if naam == "E4":  # marktbreedte: minstens 2 van 4 boven het 210-daags gemiddelde, anders de helft
        boven = sum(hist[n][-1] > hist[n][-210:].mean() for n in NAMEN)
        return {n: 0.25 if boven >= 2 else 0.125 for n in NAMEN}
    if naam == "E5":  # omgekeerde beweeglijkheid, volledig belegd
        iv = {n: 1 / (np.diff(hist[n][-253:]) / hist[n][-253:-1]).std() for n in NAMEN}
        som = sum(iv.values())
        return {n: iv[n] / som for n in NAMEN}
    if naam == "E6":  # de vijf indicatoren van E1; 0,25 bij minstens 2 ja
        uit = {}
        for n in NAMEN:
            h = hist[n]
            r = np.diff(h) / h[:-1]
            ja = [h[-1] > h[-210:].mean(), h[-22] / h[-253] - 1 > 0, h[-1] / h[-64] - 1 > 0,
                  r[-63:].std() < r[-252:].std(), h[-1] >= 0.85 * h[-252:].max()]
            uit[n] = 0.25 if sum(bool(x) for x in ja) >= 2 else 0.0
        return uit
    if naam in ("E7", "E8", "E9", "E10", "E11"):
        rr = np.array([np.diff(hist[n]) / hist[n][:-1] for n in NAMEN])  # (4, dagen)
        ri = rr.mean(0)  # mandje-index, elke dag herschikt
        niv = np.cumprod(1 + ri)
        if naam == "E7":  # rem op het hele mandje
            if niv[-252:][-1] < 0.85 * niv[-252:].max():
                _NOOD["E7"] = True
            elif _NOOD.get("E7") and niv[-1] > niv[-63:].mean():
                _NOOD["E7"] = False
            return {n: 0.125 if _NOOD.get("E7") else 0.25 for n in NAMEN}
        if naam == "E8":  # beweeglijkheidspiek
            return {n: 0.125 if ri[-21:].std() > 1.5 * ri[-252:].std() else 0.25 for n in NAMEN}
        if naam == "E9":  # mandje op doelrisico 15 procent per jaar
            tot = min(1.0, 0.15 / (ri[-63:].std() * np.sqrt(252)))
            return {n: tot / 4 for n in NAMEN}
        if naam == "E10":  # gelijkloop
            c = np.corrcoef(rr[:, -63:])
            gem = (c.sum() - 4) / 12
            return {n: 0.125 if gem > 0.6 else 0.25 for n in NAMEN}
        goud = hist["goud"]  # E11: goud als voorloper
        rest = 0.25 if goud[-1] > goud[-210:].mean() else 0.125
        return {n: 0.25 if n == "goud" else rest for n in NAMEN}
    if naam in ("E12", "E13", "E14", "E15", "E16"):
        rr = np.array([np.diff(hist[n][-253:]) / hist[n][-253:-1] for n in NAMEN])  # (4, 252)
        if naam == "E12":  # minimale variantie, long only
            w = np.linalg.solve(np.cov(rr), np.ones(4))
            w = np.clip(w, 0, None)
            w = w / w.sum()
        elif naam == "E13":  # rang op rustigheid
            w = np.zeros(4)
            for plek, i in enumerate(np.argsort(rr.std(1))):
                w[i] = (0.4, 0.3, 0.2, 0.1)[plek]
        elif naam == "E14":  # kantelen op momentum
            mom = np.array([hist[n][-22] / hist[n][-253] for n in NAMEN])
            w = np.full(4, 0.15)
            w[np.argsort(-mom)[:2]] = 0.35
        elif naam == "E15":  # schrap de diepst gezakte
            afstand = np.array([hist[n][-1] / hist[n][-252:].max() for n in NAMEN])
            w = np.full(4, 1 / 3)
            w[np.argmin(afstand)] = 0.0
        else:  # E16: E5 plus goud als voorloper
            iv = 1 / rr.std(1)
            w = iv / iv.sum()
            if not hist["goud"][-1] > hist["goud"][-210:].mean():
                w = w * np.array([1.0, 0.5, 0.5, 0.5])
        return {n: float(w[i]) for i, n in enumerate(NAMEN)}
    if naam in ("E17", "E18", "E19", "E20", "E21"):
        uit = {}
        for n in NAMEN:
            h = hist[n]
            if naam == "E17":  # RSI 14 dagen boven 50
                d = np.diff(h[-15:])
                op, neer = np.clip(d, 0, None).mean(), np.clip(-d, 0, None).mean()
                binnen = (100 * op / (op + neer) if op + neer > 0 else 50.0) > 50
            elif naam == "E18":  # MACD boven signaallijn
                x = h[-250:]
                e12, e26, macd = x[0], x[0], []
                for v in x:
                    e12 += (v - e12) * 2 / 13
                    e26 += (v - e26) * 2 / 27
                    macd.append(e12 - e26)
                sig = macd[0]
                for m in macd:
                    sig += (m - sig) * 2 / 10
                binnen = macd[-1] > sig
            elif naam == "E19":  # Bollinger: slot minstens gemiddelde min 1 standaardafwijking (20 sloten)
                c = h[-20:]
                binnen = h[-1] >= c.mean() - c.std()
            elif naam == "E20":  # stochastiek op sloten, 14 dagen
                c = h[-14:]
                binnen = (h[-1] - c.min()) / (c.max() - c.min()) > 0.2 if c.max() > c.min() else True
            else:  # E21: kanaaldoorbraak 100 dagen in, 50 dagen uit, daartussen blijft de stand
                sleutel = "E21" + n
                stand = _NOOD.get(sleutel, True)
                if h[-1] > h[-101:-1].max():
                    stand = True
                elif h[-1] < h[-51:-1].min():
                    stand = False
                _NOOD[sleutel] = stand
                binnen = stand
            uit[n] = 0.25 if binnen else 0.125
        return uit
    if naam in ("E22", "E23", "E24", "E25", "E26"):
        h = np.array([hist[n][-253:] for n in NAMEN])  # (4, 253)
        rr = np.diff(h, axis=1) / h[:, :-1]
        if naam == "E22":  # relatieve waarde: goedkoop ten opzichte van de rest krijgt meer
            lg = np.log(h[:, 1:])
            w = np.zeros(4)
            for i in range(4):
                x = lg[i] - np.delete(lg, i, axis=0).mean(0)
                z = np.clip((x[-1] - x.mean()) / x.std(), -1, 1)
                w[i] = 1 - 0.5 * z
            w = w / w.sum()
        elif naam == "E23":  # omgekeerd momentum
            mom = h[:, -22] / h[:, 0]
            w = np.full(4, 0.15)
            w[np.argsort(mom)[:2]] = 0.35
        elif naam == "E24":  # consistentie: minstens 7 van de laatste 12 blokken van 21 dagen gestegen
            w = np.zeros(4)
            for i in range(4):
                stijgend = sum(h[i, -1 - 21 * b] > h[i, -1 - 21 * (b + 1)] for b in range(12))
                w[i] = 0.25 if stijgend >= 7 else 0.125
        elif naam == "E25":  # staartrisico: het metaal met de slechtste dag krijgt 0,1, de rest 0,3
            w = np.full(4, 0.3)
            w[np.argmin(rr.min(axis=1))] = 0.1
        else:  # E26: dip kopen op het mandje
            niv = np.cumprod(1 + rr.mean(0))
            w = np.full(4, 0.25 if niv[-1] / niv[-22] - 1 < -0.05 else 0.2)
        return {n: float(w[i]) for i, n in enumerate(NAMEN)}
    if naam in CTX_REGELS:
        w = ctx_w(naam, _CTX)
        return {n: float(w[i]) for i, n in enumerate(NAMEN)}
    if naam in tuple(f"E{i}" for i in range(27, 363)):
        H = np.array([hist[n][-253:] for n in NAMEN])
        w = nieuw_w(naam, H, np.diff(H, axis=1) / H[:, :-1])
        return {n: float(w[i]) for i, n in enumerate(NAMEN)}
    rend = {n: np.diff(hist[n]) / hist[n][:-1] for n in NAMEN}
    r = {n: list(rend[n]) for n in NAMEN}
    return {"P1": papier.gewichten_p1, "P3": papier.gewichten_p3, "P4": papier.gewichten_p4}.get(naam, lambda x: papier.gewichten_p2())(r) if naam != "P2" else papier.gewichten_p2()


def waarde_pad(prijs: np.ndarray, uitvoer: list[int], w: np.ndarray, kosten: float = KOSTEN) -> np.ndarray:
    """Waardeverloop per handelsdag. ``w`` (maanden, 4): gewichten, uitgevoerd op de dagindex ``uitvoer[m]``."""
    n = prijs.shape[0]
    stukken, contant = np.zeros(4), 1.0
    waarde = np.empty(n)
    m = 0
    for d in range(n):
        if m < len(uitvoer) and d == uitvoer[m]:
            tot = contant + (stukken * prijs[d]).sum()
            doel = w[m] * tot
            nu = stukken * prijs[d]
            for i in np.argsort(doel - nu):  # eerst verkopen
                verschil = doel[i] - nu[i]
                if verschil < 0:
                    stukken[i] += verschil / prijs[d, i]
                    contant += -verschil * (1 - kosten)
            for i in range(4):
                verschil = doel[i] - stukken[i] * prijs[d, i]
                if verschil > 0:
                    bedrag = min(verschil, contant / (1 + kosten))
                    stukken[i] += bedrag / prijs[d, i]
                    contant -= bedrag * (1 + kosten)
            m += 1
        waarde[d] = contant + (stukken * prijs[d]).sum()
    return waarde


def val(w: np.ndarray) -> float:
    return float((1 - w / np.maximum.accumulate(w)).max())


def zeef(regel: str, dagen: list[date], prijs: np.ndarray, begin: date, eind: date, rng=None, snel: bool = False) -> dict:
    """De snelle zeef voor één regel. ``prijs`` (dagen, 4) in euro, oud naar nieuw, met voorgeschiedenis."""
    rng = rng or np.random.default_rng(0)
    _NOOD.clear()
    idx = [i for i, d in enumerate(dagen) if begin <= d <= eind]
    eerste = idx[0]
    maanden = sorted({(dagen[i].year, dagen[i].month) for i in idx})
    uitvoer = []
    for jr, mnd in maanden:
        uitvoer.append(next(i for i in idx if (dagen[i].year, dagen[i].month) == (jr, mnd)))
    if regel in DAGELIJKS:  # dagelijks: elke handelsdag een beslissing
        uitvoer = idx[:]
    basis = DAGELIJKS.get(regel, regel)
    # beslissing met koersen tot en met de dag ervoor, uitvoering op de beslisdag zelf (slot): een dag vertraging
    w = np.zeros((len(uitvoer), 4))
    for k, u in enumerate(uitvoer):
        hist = {n: prijs[: u, j] for j, n in enumerate(NAMEN)}
        if basis in CTX_REGELS:
            _CTX.update(prijs=prijs[:u], maanden=np.array([d.month for d in dagen[:u]]), maand=dagen[u].month,
                        eurusd=_EXTRA["eurusd"][:u], rente=_EXTRA["rente"][:u])
        gw = gewichten_regel(basis, hist)
        w[k] = [gw[n] for n in NAMEN]
    p = prijs[eerste : idx[-1] + 1]
    uit_rel = [u - eerste for u in uitvoer]
    wr = waarde_pad(p, uit_rel, w)
    mandje = (p / p[0]).mean(axis=1) * (1 - KOSTEN)
    wr, mandje = wr / wr[0], mandje / mandje[0]
    ren_r, ren_m = wr[-1] - 1, mandje[-1] - 1
    uit = {"regel": regel, "begin": begin.isoformat(), "eind": eind.isoformat(), "maanden": len(uitvoer),
           "rendement": ren_r, "rendement_mandje": ren_m, "val": val(wr), "val_mandje": val(mandje)}
    if ren_m <= 0:
        uit["oordeel"] = "geen oordeel (mandje had geen positief rendement)"
        return uit
    nodig = BEHOUD * ren_m
    uit["rustig"] = bool(ren_r >= nodig and val(wr) <= 0.75 * val(mandje))
    if snel and not uit["rustig"]:  # alleen voor de rekensom: eis 5 is niet nodig als de lat al niet gehaald wordt
        uit["geslaagd"], uit["oordeel"] = False, "gezakt"
        return uit
    def score(wp):
        r_ = wp[-1] - 1
        return val(wp) / val(mandje) if r_ >= nodig else 5.0
    s_echt = score(wr)
    verschuif = rng.integers(2, len(uitvoer) - 2, size=VERSIES)
    if np.allclose(w, w[0]):  # vaste gewichten: verschuiven verandert niets, dus de toets op toeval kan niets zeggen
        uit["eis5"] = None
        uit["oordeel"] = "rustig, maar niet van toeval te onderscheiden" if uit["rustig"] else "gezakt"
        return uit
    def pad(wm):
        x = waarde_pad(p, uit_rel, wm)
        return x / x[0]
    s_toeval = np.array([score(pad(np.roll(w, int(s), axis=0))) for s in verschuif])
    uit["eis5_even_goed"] = int((s_toeval <= s_echt).sum())
    uit["eis5"] = uit["eis5_even_goed"] <= HOOGUIT
    uit["geslaagd"] = bool(uit["rustig"] and uit["eis5"])
    uit["oordeel"] = "geslaagd" if uit["geslaagd"] else "gezakt"
    return uit


def echte_data(data: str) -> tuple[list[date], np.ndarray]:
    """Dagkoersen in euro, de dagen waarop alle vier een koers hebben."""
    eurusd = laders.ecb_reeks(os.path.join(data, "data-live", "ecb", "eurusd.csv"), "eurusd")
    per = {}
    for naam, (_, _, pad) in papier.METALEN.items():
        nav = laders.wisdomtree_nav(os.path.join(data, pad))[1]
        per[naam] = {k.tijd.date(): k.slot for k in laders.in_euro(naam, nav, eurusd)}
    gedeeld = sorted(set.intersection(*[set(v) for v in per.values()]))
    # wisselkoers en depositorente per handelsdag: de laatste waarde met een datum tot en met die dag (EUR/USD verschijnt om
    # 16:00 CET, de rente is vooraf aangekondigd); de beslissing gebruikt alleen dagen vóór de beslisdag
    fx = sorted((date.fromisoformat(w.periode), w.waarde) for w in eurusd)
    dfr = sorted((date.fromisoformat(w.periode), w.waarde) for w in laders.ecb_reeks(os.path.join(data, "data-live", "ecb", "depositorente.csv"), "depositorente"))
    def vul(reeks):
        uit, j, laatste = [], 0, np.nan
        for d in gedeeld:
            while j < len(reeks) and reeks[j][0] <= d:
                laatste = reeks[j][1]
                j += 1
            uit.append(laatste)
        return np.array(uit)
    _EXTRA.update(eurusd=vul(fx), rente=vul(dfr))
    return gedeeld, np.array([[per[n][d] for n in NAMEN] for d in gedeeld])


def kunstmatig(zaad: int = 1) -> tuple[list[date], np.ndarray]:
    rng = np.random.default_rng(zaad)
    n = 252 * 14
    dagen = [date.fromordinal(date(2010, 12, 1).toordinal() + i + 2 * (i // 5)) for i in range(n)]
    r = rng.standard_normal((n, 4)) * np.array([0.010, 0.018, 0.014, 0.020]) + 0.0003
    return dagen, 100 * np.exp(np.cumsum(r, axis=0))


def main(a: list[str]) -> int:
    if a[:1] == ["kunstmatig"]:
        dagen, prijs = kunstmatig()
        begin, eind, regels = date(2012, 1, 1), date(2022, 12, 31), list(("P1", "P2", "P3", "P4"))
    elif a[:1] == ["echt"] and len(a) >= 5:
        dagen, prijs = echte_data(a[1])
        begin, eind, regels = date.fromisoformat(a[2]), date.fromisoformat(a[3]), a[4:]
    else:
        print(__doc__)
        return 2
    for regel in regels:
        print(json.dumps(zeef(regel, dagen, prijs, begin, eind), ensure_ascii=False), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
