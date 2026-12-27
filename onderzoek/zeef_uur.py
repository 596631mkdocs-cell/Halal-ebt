"""De snelle zeef voor regels die elk uur kijken, op één metaal (goud of zilver), met uurkaarsen van Dukascopy.

Opzet (vast voor elke U-regel):
- Koers: slot van de uurkaars (bied, dollar). Een regel ziet na elk uur alleen de koersen tot en met dat uur.
- Positie 0 of 1 (long only: helemaal in of helemaal uit, nooit short of geleend).
- Uitvoering: alleen in de beursuren van de ETC (09:00-17:30 Amsterdam). Een besluit na uur t wordt uitgevoerd tegen
  de opening van het eerstvolgende uur dat binnen 09:00-17:00 Amsterdam begint (dus nooit vooruitkijken; een besluit
  van 's nachts wacht tot 09:00).
- Kosten: de helft van de retourspread per kant (goud 6 bp retour, zilver 12 bp retour; verslag binnen de dag).
- Vasthouden: één keer kopen bij het begin (één kant kosten) en houden.
- Lat (Mohamed 17 dec 2026): rendement >= vasthouden, diepste val <= 3/4 van die van vasthouden. Eis 5: de score
  (val / val vasthouden als het rendement de lat haalt, anders 5) is beter dan die van alle op 9 na van 199 cyclisch
  verschoven versies van dezelfde positiereeks. Heeft vasthouden geen positief rendement, dan geen oordeel.

    python onderzoek/zeef_uur.py kunstmatig REGEL [REGEL ...] [--markten N]   # slaagkans op toevalsmarkten
    python onderzoek/zeef_uur.py echt CSV BEGIN EIND METAAL REGEL [REGEL ...] [--afwikkeling DAGEN]  # METAAL = goud | zilver
"""
from __future__ import annotations

import csv
import json
import sys
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import numpy as np

AMS = ZoneInfo("Europe/Amsterdam")
RETOUR = {"goud": 0.0006, "zilver": 0.0012}
VERSIES, HOOGUIT, BEHOUD, VAL_DEEL = 199, 9, 1.0, 0.75
REGELS = tuple(f"U{i}" for i in range(1, 33))
_CONTEXT: dict[str, np.ndarray] = {}  # weekdag en volume voor de regels die ze nodig hebben (U23, U24)


# ---------------------------------------------------------------- regels: positie na elk uur (0 of 1)

def ema(x: np.ndarray, n: int) -> np.ndarray:
    a = 2 / (n + 1)
    uit = np.empty_like(x)
    uit[0] = x[0]
    for i in range(1, len(x)):
        uit[i] = a * x[i] + (1 - a) * uit[i - 1]
    return uit


def rol_max(x: np.ndarray, n: int) -> np.ndarray:
    from numpy.lib.stride_tricks import sliding_window_view
    uit = np.full_like(x, np.nan)
    uit[n - 1:] = sliding_window_view(x, n).max(axis=1)
    return uit


def rol_min(x: np.ndarray, n: int) -> np.ndarray:
    return -rol_max(-x, n)


def beweeglijkheid(slot: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """24-uurs beweeglijkheid en haar mediaan over de 1.440 uur ervoor (elke 24 uur bijgewerkt; nan in het begin)."""
    n = len(slot)
    r = np.diff(np.log(slot), prepend=np.log(slot[0]))
    v = np.sqrt(np.convolve(r ** 2, np.ones(24), "full")[:n] / 24)
    med = np.full(n, np.nan)
    m = np.nan
    for i in range(n):
        if i >= 1440 and i % 24 == 0:
            m = np.median(v[i - 1440:i])
        med[i] = m
    return v, med


def wens(regel: str, slot: np.ndarray, uur_ams: np.ndarray) -> np.ndarray:
    """Gewenste positie na elk uur (alleen koersen tot en met dat uur). Begint 'in'."""
    n = len(slot)
    pos = np.ones(n)
    if regel in ("U28", "U29", "U30"):  # halve rem: zoals U9, U3, U14, maar 'uit' wordt 0,5 belegd in plaats van 0
        return 0.5 + 0.5 * wens({"U28": "U9", "U29": "U3", "U30": "U14"}[regel], slot, uur_ams)
    if regel == "U31":  # breedte in de tijd: van de laatste 10 blokken van 24 uur, hoeveel met een stijging?
        p = 1.0  # >= 6 -> 1,0; 4-5 -> 0,75; <= 3 -> 0,5; elke 24 uur bijgewerkt
        for i in range(241, n):
            if i % 24 == 0:
                op = sum(slot[i - 24 * k] > slot[i - 24 * (k + 1)] for k in range(10))
                p = 1.0 if op >= 6 else (0.75 if op >= 4 else 0.5)
            pos[i] = p
        return pos
    if regel == "U32":  # fase als U16 (kracht 480 uur, +-1): stijgend 1,0, zijwaarts 0,75, dalend 0,5
        lr = np.diff(np.log(slot), prepend=np.log(slot[0]))
        sd = np.sqrt(np.convolve(lr ** 2, np.ones(480), "full")[:n] / 480)
        for i in range(481, n):
            kracht = np.log(slot[i] / slot[i - 480]) / (sd[i] * np.sqrt(480) + 1e-12)
            pos[i] = 1.0 if kracht > 1 else (0.5 if kracht < -1 else 0.75)
        return pos
    if regel == "U23":  # volumeschok omlaag: uur met > 4x mediaan-volume (240 uur) en een daling > 0,5% -> uit; 24 uur later in
        vol = _CONTEXT["volume"]
        p, wacht = 1.0, 0
        for i in range(241, n):
            if wacht > 0:
                wacht -= 1
                if wacht == 0:
                    p = 1.0
            if i % 24 == 0 or i == 241:
                med = np.median(vol[i - 240:i])
            if p == 1 and vol[i] > 4 * med and slot[i] / slot[i - 1] - 1 < -0.005:
                p, wacht = 0.0, 24
            pos[i] = p
        return pos
    if regel == "U24":  # maandaggat omlaag: ligt het eerste slot van maandag > 1% onder het laatste slot van vrijdag,
        wd = _CONTEXT["weekdag"]  # dan uit tot na het uur 16:00 op dinsdag
        p, vrijdag = 1.0, None
        for i in range(1, n):
            if wd[i] == 4:
                vrijdag = slot[i]
            if wd[i] == 0 and wd[i - 1] != 0 and vrijdag is not None and slot[i] / vrijdag - 1 < -0.01:
                p = 0.0
            if wd[i] == 1 and uur_ams[i] == 16:
                p = 1.0
            pos[i] = p
        return pos
    if regel == "U25":  # trendend en dalend: autocorrelatie (vertraging 1) van uurrendementen over 240 uur > 0,05 en
        lr = np.diff(np.log(slot), prepend=np.log(slot[0]))  # 24-uursrendement < -1% -> uit; in als 24 uur > 0
        p = 1.0
        for i in range(241, n):
            if i % 24 == 0 or i == 241:
                a, b = lr[i - 239:i + 1], lr[i - 240:i]
                ac = np.corrcoef(a, b)[0, 1]
            r24 = slot[i] / slot[i - 24] - 1
            if p == 1 and ac > 0.05 and r24 < -0.01:
                p = 0.0
            elif p == 0 and r24 > 0:
                p = 1.0
            pos[i] = p
        return pos
    if regel == "U26":  # scheefheid: scheefheid van uurrendementen over 480 uur < -1 -> uit; > -0,25 -> in
        lr = np.diff(np.log(slot), prepend=np.log(slot[0]))
        p = 1.0
        for i in range(481, n):
            if i % 24 == 0 or i == 481:
                x = lr[i - 479:i + 1]
                sk = ((x - x.mean()) ** 3).mean() / (x.std() ** 3 + 1e-18)
            if p == 1 and sk < -1:
                p = 0.0
            elif p == 0 and sk > -0.25:
                p = 1.0
            pos[i] = p
        return pos
    if regel == "U27":  # diep dal: uit als het slot meer dan 10% onder het hoogste slot van 1.440 uur ligt; in boven 7%
        hi = rol_max(slot, 1440)
        p = 1.0
        for i in range(1440, n):
            if p == 1 and slot[i] < 0.90 * hi[i]:
                p = 0.0
            elif p == 0 and slot[i] > 0.93 * hi[i]:
                p = 1.0
            pos[i] = p
        return pos
    if regel in ("U18", "U20"):
        def sma(x, k):
            c = np.cumsum(np.r_[0.0, x])
            uit = np.full(len(x), np.nan)
            uit[k - 1:] = (c[k:] - c[:-k]) / k
            return uit
        p = 1.0
        if regel == "U18":  # Bollinger: uit onder gemiddelde(120) - 2 sd(120), weer in boven het gemiddelde
            m = sma(slot, 120)
            sd = np.sqrt(np.maximum(sma(slot ** 2, 120) - m ** 2, 0))
            for i in range(120, n):
                if p == 1 and slot[i] < m[i] - 2 * sd[i]:
                    p = 0.0
                elif p == 0 and slot[i] > m[i]:
                    p = 1.0
                pos[i] = p
        else:  # U20: kruising: uit als gemiddelde(24) onder gemiddelde(240), in erboven
            k, l = sma(slot, 24), sma(slot, 240)
            for i in range(240, n):
                p = 0.0 if k[i] < l[i] else 1.0
                pos[i] = p
        return pos
    if regel == "U19":  # MACD op uren (48, 104, signaal 36): uit als MACD < signaal en MACD < 0, in als MACD > signaal
        macd = ema(slot, 48) - ema(slot, 104)
        sig = ema(macd, 36)
        p = 1.0
        for i in range(104, n):
            if p == 1 and macd[i] < sig[i] and macd[i] < 0:
                p = 0.0
            elif p == 0 and macd[i] > sig[i]:
                p = 1.0
            pos[i] = p
        return pos
    if regel == "U21":  # stochastiek 240 uur: uit als %K < 10, in als %K > 50
        lo, hi = rol_min(slot, 240), rol_max(slot, 240)
        p = 1.0
        for i in range(240, n):
            k = 100 * (slot[i] - lo[i]) / max(hi[i] - lo[i], 1e-12)
            if p == 1 and k < 10:
                p = 0.0
            elif p == 0 and k > 50:
                p = 1.0
            pos[i] = p
        return pos
    if regel == "U22":  # schokuur: uit als één uur meer dan 1,2% zakt; weer in als het slot boven het slot vóór dat uur komt
        p, ref = 1.0, None
        for i in range(1, n):
            if p == 1 and slot[i] / slot[i - 1] - 1 < -0.012:
                p, ref = 0.0, slot[i - 1]
            elif p == 0 and slot[i] > ref:
                p = 1.0
            pos[i] = p
        return pos
    if regel in ("U16", "U17"):  # fase uit de laatste 480 uur: kracht = rendement 480 uur / (uurbeweeglijkheid x wortel 480)
        lr = np.diff(np.log(slot), prepend=np.log(slot[0]))
        sd = np.sqrt(np.convolve(lr ** 2, np.ones(480), "full")[:n] / 480)
        r = np.diff(slot, prepend=slot[0])
        winst, verlies = ema(np.maximum(r, 0), 27), ema(np.maximum(-r, 0), 27)
        rsi = 100 - 100 / (1 + winst / np.maximum(verlies, 1e-12))
        e = ema(slot, 120)
        lo, hi = rol_min(slot, 240), rol_max(slot, 240)
        p = 1.0
        for i in range(481, n):
            kracht = np.log(slot[i] / slot[i - 480]) / (sd[i] * np.sqrt(480) + 1e-12)
            fase = "op" if kracht > 1 else ("af" if kracht < -1 else "vlak")
            if regel == "U16":
                if fase == "op":  # X: in blijven, alleen uit bij paniek (RSI < 20), terug boven 50
                    if p == 1 and rsi[i] < 20:
                        p = 0.0
                    elif p == 0 and rsi[i] > 50:
                        p = 1.0
                elif fase == "af":  # Y: alleen in boven 1,005 x EMA(120 uur), uit onder 0,995 x
                    if p == 1 and slot[i] < 0.995 * e[i]:
                        p = 0.0
                    elif p == 0 and slot[i] > 1.005 * e[i]:
                        p = 1.0
                else:  # Z: terugveren: in als RSI < 35, uit als RSI > 65
                    if p == 0 and rsi[i] < 35:
                        p = 1.0
                    elif p == 1 and rsi[i] > 65:
                        p = 0.0
            else:  # U17: twee fasen: stijgend = in; anders kanaal van 240 uur
                if fase == "op":
                    p = 1.0
                elif p == 1 and slot[i] < lo[i - 1]:
                    p = 0.0
                elif p == 0 and slot[i] > hi[i - 1]:
                    p = 1.0
            pos[i] = p
        return pos
    if regel == "U11":  # schommelstop: uit onder (hoogste slot 240 uur) - 40 x gemiddelde absolute uurverandering
        d = np.abs(np.diff(slot, prepend=slot[0]))  # van 240 uur; weer in bij een nieuw hoogste slot van 120 uur
        gem = np.convolve(d, np.ones(240), "full")[:n] / 240
        h240, h120 = rol_max(slot, 240), rol_max(slot, 120)
        p = 1.0
        for i in range(241, n):
            if p == 1 and slot[i] < h240[i] - 40 * gem[i]:
                p = 0.0
            elif p == 0 and slot[i] >= h120[i]:
                p = 1.0
            pos[i] = p
        return pos
    if regel == "U12":  # bevestiging: alleen uit als U9 (kanaal) en U1 (trend met zone) allebei uit staan
        return np.maximum(wens("U9", slot, uur_ams), wens("U1", slot, uur_ams))
    if regel == "U13":  # zware beursdag: daalt het slot van het 16:00-uur > 1,5% onder het slot van het 08:00-uur,
        p, ref8, wacht = 1.0, None, 0  # dan uit (uitvoering 17:00) en 48 uur later weer in
        for i in range(n):
            u = uur_ams[i]
            if wacht > 0:
                wacht -= 1
                if wacht == 0:
                    p = 1.0
            if u == 8:
                ref8 = slot[i]
            elif u == 16 and ref8 is not None and p == 1 and slot[i] / ref8 - 1 < -0.015:
                p, wacht = 0.0, 48
            pos[i] = p
        return pos
    if regel == "U14":  # paniek: uit als de RSI(14 uur) onder 20 zakt, weer in als hij boven 50 komt
        r = np.diff(slot, prepend=slot[0])
        winst, verlies = ema(np.maximum(r, 0), 27), ema(np.maximum(-r, 0), 27)
        rsi = 100 - 100 / (1 + winst / np.maximum(verlies, 1e-12))
        p = 1.0
        for i in range(n):
            if p == 1 and rsi[i] < 20:
                p = 0.0
            elif p == 0 and rsi[i] > 50:
                p = 1.0
            pos[i] = p
        return pos
    if regel == "U15":  # twee snelheden: uit als 24 uur negatief en 240 uur meer dan 3% negatief; in als 24 uur > +1%
        p = 1.0
        for i in range(241, n):
            r24, r240 = slot[i] / slot[i - 24] - 1, slot[i] / slot[i - 240] - 1
            if p == 1 and r24 < 0 and r240 < -0.03:
                p = 0.0
            elif p == 0 and r24 > 0.01:
                p = 1.0
            pos[i] = p
        return pos
    if regel == "U6":  # beide remmen: uit zodra U1 of U3 uit staat
        return np.minimum(wens("U1", slot, uur_ams), wens("U3", slot, uur_ams))
    if regel == "U7":  # snelle daling: uit als het slot meer dan 2,5% onder dat van 24 uur eerder ligt, in zodra het erboven ligt
        p = 1.0
        for i in range(24, n):
            r24 = slot[i] / slot[i - 24] - 1
            if p == 1 and r24 < -0.025:
                p = 0.0
            elif p == 0 and r24 > 0:
                p = 1.0
            pos[i] = p
        return pos
    if regel == "U8":  # na een nachtdaling overdag uit: slot 08:00-uur > 1% onder het slot van het 16:00-uur ervoor
        p, ref = 1.0, None
        for i in range(n):
            u = uur_ams[i]
            if u == 16:
                ref = slot[i]
                p = 1.0
            elif u == 8 and ref is not None and slot[i] / ref - 1 < -0.01:
                p = 0.0
            pos[i] = p
        return pos
    if regel == "U9":  # kanaal van 240 uur: uit onder het laagste slot van de 240 uur ervoor, in boven het hoogste
        lo, hi = rol_min(slot, 240), rol_max(slot, 240)
        p = 1.0
        for i in range(241, n):
            if p == 1 and slot[i] < lo[i - 1]:
                p = 0.0
            elif p == 0 and slot[i] > hi[i - 1]:
                p = 1.0
            pos[i] = p
        return pos
    if regel == "U10":  # onrustig en dalend: uit als beweeglijkheid > 1,5x mediaan en slot < EMA(24 uur);
        v, med = beweeglijkheid(slot)  # weer in als beweeglijkheid < 1,2x mediaan of slot > 1,005 x EMA(24 uur)
        e = ema(slot, 24)
        p = 1.0
        for i in range(n):
            if np.isnan(med[i]):
                continue
            if p == 1 and v[i] > 1.5 * med[i] and slot[i] < e[i]:
                p = 0.0
            elif p == 0 and (v[i] < 1.2 * med[i] or slot[i] > 1.005 * e[i]):
                p = 1.0
            pos[i] = p
        return pos
    if regel == "U1":  # trend met zone: uit onder 0,995 x EMA(120 uur), weer in boven 1,005 x EMA
        e = ema(slot, 120)
        p = 1.0
        for i in range(n):
            if p == 1 and slot[i] < e[i] * 0.995:
                p = 0.0
            elif p == 0 and slot[i] > e[i] * 1.005:
                p = 1.0
            pos[i] = p
    elif regel == "U2":  # stop met terugkeer: uit bij 4% onder het hoogste slot van 120 uur, in bij een nieuw 48-uurshoog
        h120, h48 = rol_max(slot, 120), rol_max(slot, 48)
        p = 1.0
        for i in range(n):
            if np.isnan(h120[i]):
                pos[i] = p
                continue
            if p == 1 and slot[i] < 0.96 * h120[i]:
                p = 0.0
            elif p == 0 and slot[i] >= h48[i]:
                p = 1.0
            pos[i] = p
    elif regel == "U3":  # beweeglijkheidsrem: uit als de 24-uurs beweeglijkheid > 2x de mediaan van 60 dagen, in onder 1,3x
        r = np.diff(np.log(slot), prepend=np.log(slot[0]))
        v = np.sqrt(np.convolve(r ** 2, np.ones(24), "full")[:n] / 24)
        p = 1.0
        for i in range(n):
            if i >= 1440 and i % 24 == 0:
                med = np.median(v[i - 1440:i])
            if i < 1440:
                pos[i] = p
                continue
            if p == 1 and v[i] > 2.0 * med:
                p = 0.0
            elif p == 0 and v[i] < 1.3 * med:
                p = 1.0
            pos[i] = p
    elif regel == "U4":  # na een grote nachtstijging overdag uit: stijging 17:00 -> 08:00 > 1% dan uit om 09:00, terug om 16:00
        p, ref = 1.0, None
        for i in range(n):
            u = uur_ams[i]
            if u == 16:
                ref = slot[i]  # slot van het uur 16:00-17:00, de laatste kans om vóór 17:30 terug te kopen
                p = 1.0
            elif u == 8 and ref is not None and slot[i] / ref - 1 > 0.01:
                p = 0.0
            pos[i] = p
    elif regel == "U5":  # overkocht: uit als de RSI(14 uur) boven 80 komt, weer in als hij onder 50 zakt
        r = np.diff(slot, prepend=slot[0])
        winst, verlies = ema(np.maximum(r, 0), 27), ema(np.maximum(-r, 0), 27)  # Wilder-gemiddelde = EMA met n=2*14-1
        rsi = 100 - 100 / (1 + winst / np.maximum(verlies, 1e-12))
        p = 1.0
        for i in range(n):
            if p == 1 and rsi[i] > 80:
                p = 0.0
            elif p == 0 and rsi[i] < 50:
                p = 1.0
            pos[i] = p
    else:
        raise ValueError(regel)
    return pos


# ---------------------------------------------------------------- uitvoering en oordeel

def uitvoerbaar(uur_ams: np.ndarray, weekdag: np.ndarray) -> np.ndarray:
    return (uur_ams >= 9) & (uur_ams <= 17) & (weekdag < 5)


def gehouden(pos_wens: np.ndarray, kan: np.ndarray, dagnr: np.ndarray | None = None, afwikkeling: int = 0) -> np.ndarray:
    """Positie tijdens uur i (open -> slot): wat na uur i-1 gewenst was, maar alleen gewijzigd in een uitvoerbaar uur.

    ``afwikkeling`` > 0: na een transactie op beursdag d mag de volgende pas op beursdag d + afwikkeling (de vorige moet
    afgewikkeld zijn; Al Qalam-rapport WisdomTree, juni 2026). ``dagnr`` telt de beursdagen per uur."""
    n = len(pos_wens)
    h = np.empty(n)
    p = pos_wens[0]
    h[0] = p
    vrij = -1
    for i in range(1, n):
        if kan[i] and pos_wens[i - 1] != p and (afwikkeling == 0 or dagnr[i] >= vrij):
            p = pos_wens[i - 1]
            if afwikkeling:
                vrij = dagnr[i] + afwikkeling
        h[i] = p
    return h


def beursdagen(weekdag: np.ndarray) -> np.ndarray:
    """Volgnummer van de (week)dag per uur: telt op bij elke wissel van weekdag."""
    return np.cumsum(np.r_[0, (np.diff(weekdag) != 0).astype(int)])


def pad(open_: np.ndarray, slot: np.ndarray, h: np.ndarray, kant: float) -> np.ndarray:
    """Waarde na elk uur. Tijdens uur i positie h[i]: rendement slot/open van dat uur; tussen uren slot[i-1] -> open[i]."""
    r_uur = slot / open_ - 1
    r_tussen = np.r_[0.0, open_[1:] / slot[:-1] - 1]
    vorige = np.r_[h[0], h[:-1]]  # positie tijdens het gat vóór uur i = positie van uur i-1
    wissel = np.abs(np.diff(np.r_[0.0, h]))  # begin vanaf contant: eerste koop telt
    groei = (1 + vorige * r_tussen) * (1 - wissel * kant) * (1 + h * r_uur)
    return np.cumprod(groei)


def val(w: np.ndarray) -> float:
    return float((1 - w / np.maximum.accumulate(w)).max())


def zeef(regel: str, open_: np.ndarray, slot: np.ndarray, uur_ams: np.ndarray, weekdag: np.ndarray, start: int,
         metaal: str, rng=None, snel: bool = False, afwikkeling: int = 0) -> dict:
    """Zeef op de uren vanaf ``start`` (de uren ervoor zijn voorgeschiedenis voor de regel)."""
    rng = rng or np.random.default_rng(0)
    kant = RETOUR[metaal] / 2
    _CONTEXT["weekdag"] = weekdag
    pw = wens(regel, slot, uur_ams)[start:]
    o, s, u, wd = open_[start:], slot[start:], uur_ams[start:], weekdag[start:]
    kan = uitvoerbaar(u, wd)
    dn = beursdagen(wd)
    h = gehouden(pw, kan, dn, afwikkeling)
    w = pad(o, s, h, kant)
    hold = pad(o, s, np.ones(len(s)), kant)
    ren, ren_h = w[-1] - 1, hold[-1] - 1
    jaren = len(s) / (24 * 5 * 52)
    uit = {"regel": regel, "metaal": metaal, "uren": len(s), "afwikkeling_dagen": afwikkeling, "rendement": ren, "rendement_vasthouden": ren_h,
           "val": val(w), "val_vasthouden": val(hold), "deel_in": float(h.mean()),
           "retour_per_jaar": float(np.abs(np.diff(h)).sum() / 2 / jaren)}
    if ren_h <= 0:
        uit["oordeel"] = "geen oordeel (vasthouden had geen positief rendement)"
        return uit
    nodig = BEHOUD * ren_h
    uit["lat"] = bool(ren >= nodig and val(w) <= VAL_DEEL * val(hold))
    if snel and not uit["lat"]:
        uit["geslaagd"], uit["oordeel"] = False, "gezakt"
        return uit

    def score(wp):
        return val(wp) / val(hold) if wp[-1] - 1 >= nodig else 5.0

    if np.all(pw == pw[0]):
        uit["eis5"], uit["geslaagd"], uit["oordeel"] = None, False, "geen beslissingen"
        return uit
    s_echt = score(w)
    verschuif = rng.integers(24 * 5, len(pw) - 24 * 5, size=VERSIES)
    s_toeval = np.array([score(pad(o, s, gehouden(np.roll(pw, int(k)), kan, dn, afwikkeling), kant)) for k in verschuif])
    uit["eis5_even_goed"] = int((s_toeval <= s_echt).sum())
    uit["eis5"] = uit["eis5_even_goed"] <= HOOGUIT
    uit["geslaagd"] = bool(uit["lat"] and uit["eis5"])
    uit["oordeel"] = "geslaagd" if uit["geslaagd"] else "gezakt"
    return uit


# ---------------------------------------------------------------- data

def lees_csv(pad_: str, begin: date, eind: date, voor_dagen: int = 90):
    """Uurkaarsen met handel (volume > 0) van BEGIN - voorgeschiedenis tot en met EIND. Leest niets na EIND."""
    t, o, c, v = [], [], [], []
    van = begin - timedelta(days=voor_dagen)
    with open(pad_) as f:
        for r in csv.DictReader(f):
            tt = datetime.fromisoformat(r["tijd_utc"].replace("Z", "+00:00"))
            if tt.date() > eind:
                break
            if tt.date() < van or float(r["bied_volume"]) == 0:
                continue
            t.append(tt)
            o.append(float(r["bied_open"]))
            c.append(float(r["bied_slot"]))
            v.append(float(r["bied_volume"]))
    _CONTEXT["volume"] = np.array(v)
    ams = [x.astimezone(AMS) for x in t]
    start = next(i for i, x in enumerate(t) if x.date() >= begin)
    return (np.array(o), np.array(c), np.array([x.hour for x in ams]), np.array([x.weekday() for x in ams]), start)


def kunstmatige_markt(zaad: int, jaren: int = 11, metaal: str = "goud"):
    """Toevalsmarkt zonder voorsprong: uurrendementen normaal, beweeglijkheid per uur van de dag zoals goud ongeveer,
    lichte opwaartse drift (vasthouden positief), dikke staarten via willekeurige beweeglijkheidsperiodes."""
    rng = np.random.default_rng(zaad)
    n = jaren * 52 * 5 * 24
    uur_utc = np.arange(n) % 24
    dag = np.arange(n) // 24
    weekdag = dag % 5
    basis = 0.0012 if metaal == "goud" else 0.0022
    profiel = np.where((uur_utc >= 12) & (uur_utc <= 17), 1.6, np.where((uur_utc >= 7) & (uur_utc < 12), 1.2, 0.7))
    regime = np.repeat(np.exp(rng.normal(0, 0.35, n // (24 * 20) + 1)), 24 * 20)[:n]
    r = rng.normal(0.04 / (52 * 5 * 24), 1, n) * basis * profiel * regime
    slot = 1000 * np.exp(np.cumsum(r))
    _CONTEXT["volume"] = profiel * regime * np.exp(rng.normal(0, 0.5, n)) * (1 + 50 * np.abs(r))
    open_ = np.r_[1000, slot[:-1]]
    uur_ams = (uur_utc + 1) % 24
    start = 24 * 5 * 13  # een kwartaal voorgeschiedenis
    return open_, slot, uur_ams, weekdag, start


def main(a: list[str]) -> int:
    afw = 0
    if "--afwikkeling" in a:
        afw = int(a[a.index("--afwikkeling") + 1])
        a = a[: a.index("--afwikkeling")] + a[a.index("--afwikkeling") + 2:]
    if a[0] == "kunstmatig":
        markten = 100
        if "--markten" in a:
            markten = int(a[a.index("--markten") + 1])
            a = a[: a.index("--markten")]
        for regel in a[1:]:
            lat = geslaagd = geen = 0
            for z in range(markten):
                o, s, u, wd, st = kunstmatige_markt(z)
                x = zeef(regel, o, s, u, wd, st, "goud", rng=np.random.default_rng(z), snel=True, afwikkeling=afw)
                geen += "geen oordeel" in x["oordeel"]
                lat += bool(x.get("lat"))
                geslaagd += bool(x.get("geslaagd"))
            print(json.dumps({"regel": regel, "markten": markten, "zonder_oordeel": geen, "lat": lat, "geslaagd": geslaagd}))
        return 0
    csv_, begin, eind, metaal = a[1], date.fromisoformat(a[2]), date.fromisoformat(a[3]), a[4]
    o, s, u, wd, st = lees_csv(csv_, begin, eind)
    for regel in a[5:]:
        print(json.dumps(zeef(regel, o, s, u, wd, st, metaal, afwikkeling=afw), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
