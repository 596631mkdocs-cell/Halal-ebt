# E270: seizoensmomentum

Vastgelegd op 2026-12-20 (UTC), onder de doorlopende toestemming van Mohamed (kaart 17 december 18:50 UTC; "Ga ff door met strategieën testen tot ik het doe" van 18 december 21:14 UTC) en vóór de eerste run. Aanpassen kan alleen met een nieuwe regel in het logboek, en alleen vóór de eerste test.

Arena: historische zeef op 2012-01-01 tot en met 2022-12-31 met onderzoek/zeef_metalen.py (regel "E270"); de kluis (2023 tot en met 9 december 2026) blijft dicht. Databron en kosten zijn die van PH (logboekregels 74 tot en met 76). Familie: nieuwe informatie naast de vier koersen: dollarkoers (EUR/USD van de ECB), ECB-depositorente en kalender (seizoen) (ronde E267 tot en met E272).

## De regel
Vier metalen (goud, zilver, platina, palladium), long only, fysiek gedekt. Eerste handelsdag van de maand, met de koersen tot en met de dag ervoor. Per metaal het gemiddelde dagrendement in dezelfde kalendermaand als de beslismaand, over alle eerdere jaren in de data (vanaf december 2010); de twee hoogste 0,35, de twee andere 0,15. Zolang er minder dan 15 dagen van die maand zijn: gelijk gewicht 0,25. Uitvoering tegen het slot van de beslisdag, 0,2 procent kosten per order. Vasthouden is het gelijke mandje van vier metalen, één keer gekocht. Alle lengtes en drempels liggen nu vast.

## Test en lat
Eén snelle zeef, de hoofdvariant, 2012 tot en met 2022. Lat (Mohamed, 17 december 21:22 UTC): rendement minstens 100 procent van dat van het mandje en diepste val hooguit 3/4 van die van het mandje; eis 5 tegen 199 cyclisch verschoven patronen (hooguit 9 even goed). Eén poging.

## Rekensom vooraf (kunstmatige markten, 100 per geval, uitvoer ronde2/ijking-E267-E272-uitvoer.txt)
Slagen (lat en eis 5 samen) in 0.0 tot 1.0 procent van de kunstmatige gevallen. De toets heeft onder deze lat weinig kracht: zakken zegt hier weinig, slagen zou veel zeggen.

## Eerlijkheid vooraf
- Na ongeveer 323 pogingen op dezelfde data is een doorkomer vooral toeval; pas de kluis of papier bevestigt. Nieuwe families: voor het eerst gebruikt een regel iets anders dan de metaalkoersen zelf (EUR/USD en de depositorente uit de ECB-bestanden van data-live/ecb, met alleen waarden tot en met de dag vóór de beslisdag). De rekensom gebruikt een kunstmatige wisselkoers en rente zonder samenhang met de metalen. De rente veranderde in 2012-2022 maar een paar keer (verlagingen 2012-2019, verhogingen vanaf juli 2022), dus E271 en E272 hebben weinig wissels en eis 5 is daar zwak. Een doorkomer wordt naast een nulmeting gelegd.
- Er is geen logische reden vooraf nodig (afgesproken op 16 december 2026).
