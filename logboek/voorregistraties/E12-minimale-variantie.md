# E12: minimale variantie

Vastgelegd op 17 december 2026 (UTC), na akkoord van Mohamed (kaart van 14:31 UTC, ronde E12 tot en met E16) en vóór de eerste run. Aanpassen kan alleen met een nieuwe regel in het logboek, en alleen vóór de eerste test.

Arena: historische zeef op 2012-01-01 tot en met 2022-12-31 met onderzoek/zeef_metalen.py (regel "E12"); de kluis (2023 tot en met 9 december 2026) blijft dicht. Databron, kosten en lat zijn die van PH (logboekregels 74 tot en met 76). Familie: portefeuilleoptimalisatie. Ronde van vijf: E12 tot en met E16, tekst in het voorstel van 17 december 2026.

## De regel
Vier metalen (goud, zilver, platina, palladium), long only, fysiek gedekt. Eerste handelsdag van de maand, met de koersen tot en met de dag ervoor. Gewichten evenredig met de oplossing x van (covariantiematrix van de dagrendementen van de laatste 252 dagen) x = kolom enen; negatieve waarden worden 0 en de rest wordt zo genormeerd dat de gewichten samen 1 zijn. Geen contant. Uitvoering tegen het slot van de beslisdag, 0,2 procent kosten per order. Vasthouden is het gelijke mandje van vier metalen, één keer gekocht. Alle lengtes en drempels liggen nu vast.

## Test
Eén snelle zeef, de hoofdvariant, 2012 tot en met 2022. Lat 'rust' voor mandjes: rendement minstens 75 procent van het mandje en diepste val hooguit 3/4 van die van het mandje; eis 5 tegen 199 cyclisch verschoven patronen (hooguit 9 even goed). Eén poging.

## Rekensom vooraf (kunstmatige markten, 120 per geval, uitvoer ronde2/ijking-E12-E16-uitvoer.txt)
Zonder echt patroon slaagt deze regel (lat en eis 5 samen) in 0 tot 4,5 procent van de gevallen; met een trendeffect van Sharpe 0,3 in 1 procent. Een geslaagde zeef is sterk bewijs, maar de zeef vindt een echt patroon van deze soort ook zelden.

## Eerlijkheid vooraf
- Dit is de derde ronde van vijf op dezelfde data (samen met E1 tot en met E11 zestien pogingen in deze zoektocht): de kans dat minstens één door toeval slaagt is ruim 60 procent. Een overlever gaat eerst op papier meelopen en telt pas daarna mee.
- Er is geen logische reden vooraf; het is een combinatie van bekende indicatoren (afgesproken op 16 december 2026).
