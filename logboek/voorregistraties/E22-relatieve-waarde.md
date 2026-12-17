# E22: relatieve waarde

Vastgelegd op 17 december 2026 (UTC), na akkoord van Mohamed (kaart van 16:52 UTC, ronde E22 tot en met E26) en vóór de eerste run. Aanpassen kan alleen met een nieuwe regel in het logboek, en alleen vóór de eerste test.

Arena: historische zeef op 2012-01-01 tot en met 2022-12-31 met onderzoek/zeef_metalen.py (regel "E22"); de kluis (2023 tot en met 9 december 2026) blijft dicht. Databron, kosten en lat zijn die van PH (logboekregels 74 tot en met 76). Familie: relatieve waarde. Ronde van vijf: E22 tot en met E26, tekst in het voorstel van 17 december 2026.

## De regel
Vier metalen (goud, zilver, platina, palladium), long only, fysiek gedekt. Eerste handelsdag van de maand, met de koersen tot en met de dag ervoor. Per metaal: x = natuurlijke log van zijn koers min het gemiddelde van de natuurlijke logs van de andere drie metalen, als reeks over de laatste 252 dagen; z = (x nu min gemiddelde van x) gedeeld door de standaardafwijking van x, begrensd tussen -1 en 1. Gewicht evenredig met 1 min 0,5 x z, samen 1 genormeerd. Geen contant. Uitvoering tegen het slot van de beslisdag, 0,2 procent kosten per order. Vasthouden is het gelijke mandje van vier metalen, één keer gekocht. Alle lengtes en drempels liggen nu vast.

## Test
Eén snelle zeef, de hoofdvariant, 2012 tot en met 2022. Lat 'rust' voor mandjes: rendement minstens 75 procent van het mandje en diepste val hooguit 3/4 van die van het mandje; eis 5 tegen 199 cyclisch verschoven patronen (hooguit 9 even goed). Eén poging.

## Rekensom vooraf (kunstmatige markten, 120 per geval, uitvoer ronde2/ijking-E22-E26-uitvoer.txt)
Zonder echt patroon slaagt deze regel (lat en eis 5 samen) in 0 procent van de gevallen; met een trendeffect van Sharpe 0,3 in 0 procent (de regel kan op kunstmatige markten vrijwel nooit slagen). Een geslaagde zeef zou dus sterk bewijs zijn, maar de zeef kan een echt patroon van deze soort vrijwel niet vinden: zakken zegt hier weinig.

## Eerlijkheid vooraf
- Dit is de vijfde ronde van vijf op dezelfde data (samen met E1 tot en met E21 zesentwintig pogingen in deze zoektocht): de kans dat minstens één door toeval slaagt is bijna zeker. Een overlever gaat eerst op papier meelopen en telt pas daarna mee.
- Er is geen logische reden vooraf (afgesproken op 16 december 2026).
