# E327: Sortino 126

Vastgelegd op 2026-12-20 (UTC), onder de doorlopende toestemming van Mohamed (kaart 17 december 18:50 UTC; "Ga ff door met strategieën testen tot ik het doe" van 18 december 21:14 UTC) en vóór de eerste run. Aanpassen kan alleen met een nieuwe regel in het logboek, en alleen vóór de eerste test.

Arena: historische zeef op 2012-01-01 tot en met 2022-12-31 met onderzoek/zeef_metalen.py (regel "E327"); de kluis (2023 tot en met 9 december 2026) blijft dicht. Databron en kosten zijn die van PH (logboekregels 74 tot en met 76). Familie: prestatieverhoudingen per metaal (Sortino, Omega, Calmar, winst/pijn, staartverhouding, Rachev, opwaarts potentieel), zonder rem (ronde E327 tot en met E333).

## De regel
Vier metalen (goud, zilver, platina, palladium), long only, fysiek gedekt. Eerste handelsdag van de maand, met de koersen tot en met de dag ervoor. Gemiddeld dagrendement gedeeld door de neerwaartse afwijking (wortel van het gemiddelde kwadraat van de negatieve dagen, nul voor de positieve) over 126 dagen; de twee hoogste 0,35, de twee andere 0,15. Uitvoering tegen het slot van de beslisdag, 0,2 procent kosten per order. Vasthouden is het gelijke mandje van vier metalen, één keer gekocht. Alle lengtes en drempels liggen nu vast.

## Test en lat
Eén snelle zeef, de hoofdvariant, 2012 tot en met 2022. Lat (Mohamed, 17 december 21:22 UTC): rendement minstens 100 procent van dat van het mandje en diepste val hooguit 3/4 van die van het mandje; eis 5 tegen 199 cyclisch verschoven patronen (hooguit 9 even goed). Eén poging.

## Rekensom vooraf (kunstmatige markten, 100 per geval, uitvoer ronde2/ijking-E327-E333-uitvoer.txt)
Slagen (lat en eis 5 samen) in 0.0 tot 3.3 procent van de kunstmatige gevallen. De toets heeft onder deze lat weinig kracht: zakken zegt hier weinig, slagen zou veel zeggen.

## Eerlijkheid vooraf
- Na ongeveer 384 pogingen op dezelfde data is een doorkomer vooral toeval; pas de kluis of papier bevestigt. Op Mohameds keuze van 20 december 14:43 UTC ("Toch doorgaan met wat er nog is") en zijn "doorgaan" van 14:49 UTC; verwant aan E223 (gewicht naar Sharpe). Een doorkomer wordt naast nulmeting N1 gelegd (willekeurige kanteling 0,35/0,15 zonder rem: 0 van 400).
- Er is geen logische reden vooraf nodig (afgesproken op 16 december 2026).
