# E280: ADX op slotkoersen

Vastgelegd op 2026-12-20 (UTC), onder de doorlopende toestemming van Mohamed (kaart 17 december 18:50 UTC; "Ga ff door met strategieën testen tot ik het doe" van 18 december 21:14 UTC) en vóór de eerste run. Aanpassen kan alleen met een nieuwe regel in het logboek, en alleen vóór de eerste test.

Arena: historische zeef op 2012-01-01 tot en met 2022-12-31 met onderzoek/zeef_metalen.py (regel "E280"); de kluis (2023 tot en met 9 december 2026) blijft dicht. Databron en kosten zijn die van PH (logboekregels 74 tot en met 76). Familie: klassieke indicatoren deel 2 (ADX, Aroon, CCI, Williams %R, TRIX, Ichimoku, KAMA, Hull, Keltner; alleen slotkoersen, want hoog/laag ontbreekt in de NAV) en permutatie-entropie (ronde E280 tot en met E289).

## De regel
Vier metalen (goud, zilver, platina, palladium), long only, fysiek gedekt. Eerste handelsdag van de maand, met de koersen tot en met de dag ervoor. +DM en -DM uit de dagverandering van het slot, ware beweging = absolute dagverandering, alles Wilder-gemiddeld over 14; ADX = Wilder-gemiddelde (14) van |+DI - -DI| / (+DI + -DI). Score (+DI - -DI) maal ADX; de twee hoogste 0,35, de twee andere 0,15. Uitvoering tegen het slot van de beslisdag, 0,2 procent kosten per order. Vasthouden is het gelijke mandje van vier metalen, één keer gekocht. Alle lengtes en drempels liggen nu vast.

## Test en lat
Eén snelle zeef, de hoofdvariant, 2012 tot en met 2022. Lat (Mohamed, 17 december 21:22 UTC): rendement minstens 100 procent van dat van het mandje en diepste val hooguit 3/4 van die van het mandje; eis 5 tegen 199 cyclisch verschoven patronen (hooguit 9 even goed). Eén poging.

## Rekensom vooraf (kunstmatige markten, 100 per geval, uitvoer ronde2/ijking-E280-E289-uitvoer.txt)
Slagen (lat en eis 5 samen) in 0.0 tot 4.5 procent van de kunstmatige gevallen. De toets heeft onder deze lat weinig kracht: zakken zegt hier weinig, slagen zou veel zeggen.

## Eerlijkheid vooraf
- Na ongeveer 342 pogingen op dezelfde data is een doorkomer vooral toeval; pas de kluis of papier bevestigt. Nieuwe indicatoren die nog niet getest waren (E17-E21 en D1-D5 waren RSI, MACD, Bollinger, stochastiek en kanaaldoorbraak). Omdat de NAV alleen een slotkoers heeft, gebruiken ze slotkoersen voor hoog en laag. Een doorkomer wordt naast nulmeting N1 gelegd (willekeurige kanteling 0,35/0,15 zonder rem: 0 van 400 haalden de lat).
- Er is geen logische reden vooraf nodig (afgesproken op 16 december 2026).
