# E4: marktbreedte

Vastgelegd op 17 december 2026 (UTC), na akkoord van Mohamed (kaart van 14:10 UTC, ronde E2 tot en met E6) en vóór de eerste run. Aanpassen kan alleen met een nieuwe regel in het logboek, en alleen vóór de eerste test.

Arena: historische zeef op 2012-01-01 tot en met 2022-12-31 met onderzoek/zeef_metalen.py (regel "E4"); de kluis (2023 tot en met 9 december 2026) blijft dicht. Databron, kosten en lat zijn die van PH (logboekregels 74 tot en met 76). Familie: regime. Ronde van vijf: E2 tot en met E6, tekst in het voorstel van 17 december 2026.

## De regel
Vier metalen (goud, zilver, platina, palladium), long only, fysiek gedekt. Eerste handelsdag van de maand, met de koersen tot en met de dag ervoor. Elk metaal krijgt 0,25 als minstens 2 van de 4 metalen boven hun gemiddelde van de laatste 210 dagen staan; anders krijgt elk metaal 0,125 (de helft staat contant). Uitvoering tegen het slot van de beslisdag, 0,2 procent kosten per order. Vasthouden is het gelijke mandje van vier metalen, één keer gekocht. Alle lengtes en drempels liggen nu vast.

## Test
Eén snelle zeef, de hoofdvariant, 2012 tot en met 2022. Lat 'rust' voor mandjes: rendement minstens 75 procent van het mandje en diepste val hooguit 3/4 van die van het mandje; eis 5 tegen 199 cyclisch verschoven patronen (hooguit 9 even goed). Eén poging.

## Rekensom vooraf (kunstmatige markten, 120 per geval, uitvoer ronde2/ijking-E2-E6-uitvoer.txt)
Zonder echt patroon slaagt deze regel (lat en eis 5 samen) in 7 tot 12 procent van de gevallen; met een trendeffect van Sharpe 0,3 in 6,5 procent. Een geslaagde zeef is dus zwak bewijs: deze regel slaagt ook zonder echt patroon relatief vaak, omdat een rem of halve belegging de val mechanisch verkleint.

## Eerlijkheid vooraf
- Dit is poging 1 van een ronde van vijf op dezelfde data: de kans dat minstens één van de vijf door toeval slaagt is ruim 20 procent. Een overlever gaat eerst op papier meelopen en telt pas daarna mee.
- Er is geen logische reden vooraf; het is een combinatie van bekende indicatoren (afgesproken op 16 december 2026).
