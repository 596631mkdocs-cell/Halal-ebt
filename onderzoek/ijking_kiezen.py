"""Ontwerpproef voor de toets voor kiezen tussen metalen op de lat 'rust' (nog geen code in de toets zelf).

Vasthouden = gelijk mandje van 4 metalen, één keer gekocht en niet herschikt. De regel geeft elke maand per
metaal een gewicht (som hooguit 1, de rest is contant). Beoordeeld wordt:
  rustig:   rendement >= 75 procent van het mandje en diepste val <= 3/4 van die van het mandje, over heel de
            periode en in minstens 3 van 4 vensters (alleen als het mandje positief rendement had; anders geen oordeel);
  eis 5:    de score van de regel (diepste val van de regel / die van het mandje, mits het rendement behouden
            blijft, anders 5) is beter dan die van alle op 9 na van 199 cyclisch verschoven versies van hetzelfde
            gewichtenpatroon (zelfde belegde deel en zelfde aantal wissels, willekeurig moment).
Regels: ``beweeglijkheid`` (gewicht 0,25 x min(1, normale / recente beweeglijkheid)), ``toeval`` (elke maand per metaal
kans 0,8 belegd), ``momentum2`` (de 2 sterkste over 12 maanden, elk 0,5).
Gebruik: python onderzoek/ijking_kiezen.py [markten per geval]   (numpy nodig)
"""
from __future__ import annotations

import os
import sys
import zlib

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ijking_groepstoets as g  # noqa: E402
import zeef_metalen as zm  # noqa: E402

DPM, DEV_M, PRE_M, M = g.DPM, g.DEV_M, g.PRE_M, 4
KOSTEN, VERSIES, HOOGUIT = g.KOSTEN, 199, 9
TERUGVAL = 0.75  # gekozen door Mohamed op 2026-12-10 voor een mandje (was 2/3)


def gewichten(regel, rng, r_all):
    """(DEV_M, M) gewichten; maand j beslist met alleen de dagen vóór de maand."""
    uit = np.zeros((DEV_M, M))
    uit_nood = np.zeros(M, bool)  # E2: metalen die door de noodrem uit staan
    rem7 = False  # E7: rem op het mandje
    donchian = np.ones(M, bool)  # E21: stand per metaal
    if regel in zm.CTX_REGELS:  # kunstmatige wisselkoers en rente zonder samenhang met de metalen (regel zonder kennis)
        nd = r_all.shape[0]
        fx_k = np.exp(np.cumsum(rng.standard_normal(nd) * 0.005))
        stap = np.where(rng.random(nd // DPM + 1) < 0.1, rng.choice([-0.25, 0.25], nd // DPM + 1), 0.0)
        rente_k = np.repeat(np.cumsum(stap), DPM)[:nd]
        maanden_k = (np.arange(nd) // DPM) % 12 + 1
    for j in range(DEV_M):
        eind = (PRE_M + j) * DPM  # eerste dag van de maand in r_all
        if regel == "toeval":
            uit[j] = 0.25 * (rng.random(M) < 0.8)
        elif regel == "beweeglijkheid":
            recent = r_all[eind - 63 : eind].std(0)
            normaal = r_all[eind - 252 : eind].std(0)
            uit[j] = 0.25 * np.minimum(1.0, normaal / recent)
        elif regel == "ensemble":  # vijf indicatoren per metaal; gewicht 0,25 x aandeel indicatoren dat ja zegt
            for i in range(M):
                k = np.cumprod(1 + r_all[eind - 252 : eind, i])
                rr = r_all[eind - 252 : eind, i]
                ja = [k[-1] > k[-210:].mean(),  # trend
                      k[-22] / k[0] > 1.0,  # 12-1 momentum
                      k[-1] / k[-64] > 1.0,  # 63 dagen
                      rr[-63:].std() < rr.std(),  # rustige beweeglijkheid
                      k[-1] >= 0.85 * k.max()]  # niet diep onder de top
                uit[j, i] = 0.25 * sum(ja) / 5.0
        elif regel == "E2":  # noodrem: uit bij meer dan 25 procent onder de top van 252 dagen, terug boven gemiddelde van 63 dagen
            for i in range(M):
                k = np.cumprod(1 + r_all[eind - 252 : eind, i])
                if k[-1] < 0.75 * k.max():
                    uit_nood[i] = True
                elif uit_nood[i] and k[-1] > k[-63:].mean():
                    uit_nood[i] = False
                uit[j, i] = 0.0 if uit_nood[i] else 0.25
        elif regel == "E3":  # schrap de zwakste op 12-1 momentum, de drie anderen 1/3
            mom = np.array([np.prod(1 + r_all[eind - 252 : eind - 21, i]) for i in range(M)])
            uit[j] = 1 / 3
            uit[j, np.argmin(mom)] = 0.0
        elif regel == "E4":  # marktbreedte: minstens 2 van 4 boven 210-daags gemiddelde, anders helft
            boven = 0
            for i in range(M):
                k = np.cumprod(1 + r_all[eind - 210 : eind, i])
                boven += k[-1] > k.mean()
            uit[j] = 0.25 if boven >= 2 else 0.125
        elif regel == "E5":  # omgekeerde beweeglijkheid, volledig belegd
            iv = 1 / r_all[eind - 252 : eind].std(0)
            uit[j] = iv / iv.sum()
        elif regel == "E6":  # de vijf indicatoren van E1; 0,25 bij minstens 2 ja
            for i in range(M):
                k = np.cumprod(1 + r_all[eind - 252 : eind, i])
                rr = r_all[eind - 252 : eind, i]
                ja = [k[-1] > k[-210:].mean(), k[-22] / k[0] > 1.0, k[-1] / k[-64] > 1.0,
                      rr[-63:].std() < rr.std(), k[-1] >= 0.85 * k.max()]
                uit[j, i] = 0.25 if sum(ja) >= 2 else 0.0
        elif regel in ("E7", "E8", "E9", "E10", "E11"):
            rr = r_all[eind - 252 : eind]
            ri = rr.mean(1)
            niv = np.cumprod(1 + ri)
            if regel == "E7":
                if niv[-1] < 0.85 * niv.max():
                    rem7 = True
                elif rem7 and niv[-1] > niv[-63:].mean():
                    rem7 = False
                uit[j] = 0.125 if rem7 else 0.25
            elif regel == "E8":
                uit[j] = 0.125 if ri[-21:].std() > 1.5 * ri.std() else 0.25
            elif regel == "E9":
                uit[j] = min(1.0, 0.15 / (ri[-63:].std() * np.sqrt(252))) / 4
            elif regel == "E10":
                c = np.corrcoef(rr[-63:].T)
                uit[j] = 0.125 if (c.sum() - M) / (M * (M - 1)) > 0.6 else 0.25
            else:
                k = np.cumprod(1 + rr[:, 0])  # kolom 0 speelt goud
                uit[j] = 0.25
                if not k[-1] > k[-210:].mean():
                    uit[j, 1:] = 0.125
        elif regel in ("E12", "E13", "E14", "E15", "E16"):
            rr = r_all[eind - 252 : eind]
            if regel == "E12":
                w = np.clip(np.linalg.solve(np.cov(rr.T), np.ones(M)), 0, None)
                uit[j] = w / w.sum()
            elif regel == "E13":
                for plek, i in enumerate(np.argsort(rr.std(0))):
                    uit[j, i] = (0.4, 0.3, 0.2, 0.1)[plek]
            elif regel == "E14":
                mom = np.prod(1 + rr[:-21], axis=0)
                uit[j] = 0.15
                uit[j, np.argsort(-mom)[:2]] = 0.35
            elif regel == "E15":
                k = np.cumprod(1 + rr, axis=0)
                uit[j] = 1 / 3
                uit[j, np.argmin(k[-1] / k.max(0))] = 0.0
            else:
                iv = 1 / rr.std(0)
                w = iv / iv.sum()
                k = np.cumprod(1 + rr[:, 0])
                if not k[-1] > k[-210:].mean():
                    w = w * np.array([1.0, 0.5, 0.5, 0.5])
                uit[j] = w
        elif regel in ("E17", "E18", "E19", "E20", "E21"):
            for i in range(M):
                k = np.cumprod(1 + r_all[eind - 250 : eind, i])
                if regel == "E17":
                    d = np.diff(k[-15:])
                    op, neer = np.clip(d, 0, None).mean(), np.clip(-d, 0, None).mean()
                    binnen = (100 * op / (op + neer) if op + neer > 0 else 50.0) > 50
                elif regel == "E18":
                    e12 = e26 = k[0]
                    macd = []
                    for v in k:
                        e12 += (v - e12) * 2 / 13
                        e26 += (v - e26) * 2 / 27
                        macd.append(e12 - e26)
                    sig = macd[0]
                    for m in macd:
                        sig += (m - sig) * 2 / 10
                    binnen = macd[-1] > sig
                elif regel == "E19":
                    c = k[-20:]
                    binnen = k[-1] >= c.mean() - c.std()
                elif regel == "E20":
                    c = k[-14:]
                    binnen = (k[-1] - c.min()) / (c.max() - c.min()) > 0.2
                else:
                    if k[-1] > k[-101:-1].max():
                        donchian[i] = True
                    elif k[-1] < k[-51:-1].min():
                        donchian[i] = False
                    binnen = donchian[i]
                uit[j, i] = 0.25 if binnen else 0.125
        elif regel in ("E22", "E23", "E24", "E25", "E26"):
            rr = r_all[eind - 252 : eind]
            h = np.cumprod(1 + rr, axis=0)  # (252, 4)
            if regel == "E22":
                lg = np.log(h)
                w = np.zeros(M)
                for i in range(M):
                    x = lg[:, i] - np.delete(lg, i, axis=1).mean(1)
                    z = np.clip((x[-1] - x.mean()) / x.std(), -1, 1)
                    w[i] = 1 - 0.5 * z
                uit[j] = w / w.sum()
            elif regel == "E23":
                mom = h[-22] / h[0]
                uit[j] = 0.15
                uit[j, np.argsort(mom)[:2]] = 0.35
            elif regel == "E24":
                for i in range(M):
                    st = sum(h[-1 - 21 * b, i] > h[-1 - 21 * (b + 1), i] for b in range(11))
                    st += h[-1 - 21 * 11, i] > h[0, i]
                    uit[j, i] = 0.25 if st >= 7 else 0.125
            elif regel == "E25":
                uit[j] = 0.3
                uit[j, np.argmin(rr.min(axis=0))] = 0.1
            else:
                niv = np.cumprod(1 + rr.mean(1))
                uit[j] = 0.25 if niv[-1] / niv[-22] - 1 < -0.05 else 0.2
        elif regel in zm.CTX_REGELS:
            P = np.concatenate([np.ones((1, M)), np.cumprod(1 + r_all[:eind], axis=0)])[1:]
            uit[j] = zm.ctx_w(regel, {"prijs": P, "eurusd": fx_k[:eind], "rente": rente_k[:eind], "maanden": maanden_k[:eind], "maand": int(maanden_k[eind])})
        elif regel in tuple(f"E{i}" for i in range(27, 317)):
            rr = r_all[eind - 252 : eind]
            H = np.cumprod(1 + rr, axis=0).T
            uit[j] = zm.nieuw_w(regel, H, rr.T[:, 1:])
        elif regel == "halloween":  # belegd van november tot en met april (de dev-periode begint in januari)
            uit[j] = 0.25 if (j % 12) in (0, 1, 2, 3, 10, 11) else 0.0
        elif regel == "trend10":  # per metaal 0,25 als het slot boven het gemiddelde van de laatste 210 dagen ligt
            for i in range(M):
                koers = np.cumprod(1 + r_all[eind - 210 : eind, i])
                uit[j, i] = 0.25 * (koers[-1] > koers.mean())
        else:  # momentum2
            stand = r_all[eind - 252 : eind].sum(0)
            uit[j, np.argsort(-stand)[:2]] = 0.5
    return uit


def waarde(r, w, kosten=KOSTEN):
    """r (D, M) dagrendementen, w (..., DEV_M, M) -> waardeverloop (..., D+1)."""
    wd = np.repeat(w, DPM, axis=-2)
    vorige = np.concatenate([np.zeros(w.shape[:-2] + (1, M)), w[..., :-1, :]], axis=-2)
    kost = np.repeat(np.abs(w - vorige).sum(-1) * kosten, DPM, axis=-1)
    kost = np.where(np.arange(kost.shape[-1]) % DPM == 0, kost, 0.0)
    f = 1 + (wd * r).sum(-1) - kost
    return np.concatenate([np.ones(w.shape[:-2] + (1,)), np.cumprod(f, axis=-1)], axis=-1)


def val(w):
    return (1 - w / np.maximum.accumulate(w, axis=-1)).max(axis=-1)


def rustig(wr, wv):
    rend, vast, dv = wr[..., -1] - 1, wv[..., -1] - 1, val(wv)
    return (rend >= zm.BEHOUD * vast) & (val(wr) <= TERUGVAL * dv)


def score(wr, wv):
    behoud = (wr[..., -1] - 1) >= zm.BEHOUD * (wv[..., -1] - 1)
    return np.where(behoud, val(wr) / val(wv), 5.0)


def markt(regel, rng, geval):
    r_all = np.expm1(g.paden(rng, geval)[:, :M])
    r = r_all[g.N_PRE :]
    vast = np.concatenate([np.ones((1, M)), np.cumprod(1 + r, axis=0)]).mean(axis=1)  # mandje, één keer gekocht
    w = gewichten(regel, rng, r_all)
    wr = waarde(r, w)
    if vast[-1] <= 1:
        return None  # geen oordeel
    stuk = DEV_M // 4 * DPM
    vensters = sum(rustig(wr[a : a + stuk + 1] / wr[a], vast[a : a + stuk + 1] / vast[a]) for a in range(0, 4 * stuk, stuk))
    heel = bool(rustig(wr, vast))
    s_echt = float(score(wr, vast))
    schuiven = rng.integers(12, DEV_M - 12, size=VERSIES)
    versies = np.stack([np.roll(w, s, axis=0) for s in schuiven])
    s_toeval = score(waarde(r, versies), vast)
    eis5 = int((s_toeval <= s_echt).sum()) <= HOOGUIT
    return heel, vensters >= 3, eis5, heel and eis5


def main(arg):
    n = int(arg[0]) if arg else 60
    onrust = {"samenhang": 0.5, "staarten": 5, "onrust": (0.08, 0.0, 0.90)}
    gevallen = {
        "ruis stijgend": {"drift": 0.08, "samenhang": 0.5},
        "ruis vlak": {"drift": 0.0, "samenhang": 0.5},
        "beweeglijkheid wisselt, stijgend": {"drift": 0.10, **onrust},
        "beweeglijkheid wisselt, stijgend, onrust na dalingen": {"drift": 0.10, "samenhang": 0.5, "staarten": 5, "onrust": (0.03, 0.08, 0.91), "kant": -1, "klap": (0.01, -4.0)},
        "trend Sharpe 0,3, stijgend": {"drift": 0.05, **onrust, "trend": 0.06},
    }
    for naam, geval in gevallen.items():
        for regel in (sys.argv[2:] or ("toeval", "beweeglijkheid", "momentum2", "trend10", "halloween", "ensemble")):
            rng = np.random.default_rng(zlib.crc32((naam + regel).encode()))
            uit = [markt(regel, rng, geval) for _ in range(n)]
            beoordeeld = [u for u in uit if u is not None]
            if not beoordeeld:
                print(f"{naam:<55}{regel:<15}geen oordeel overal", flush=True)
                continue
            a = np.array(beoordeeld, float).mean(0) * 100
            print(f"{naam:<55}{regel:<15} beoordeeld {len(beoordeeld)}/{n}  heel {a[0]:5.1f}%  vensters {a[1]:5.1f}%  eis5 {a[2]:5.1f}%  heel+eis5 (zonder vensters) {a[3]:5.1f}%", flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
