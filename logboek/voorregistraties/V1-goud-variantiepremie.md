# V1: goud bij een hoge variantiepremie

Vastgelegd op 2026-12-26 (UTC), vóór de eerste run. Mohamed koos die dag om 21:39 UTC op een kaart "Ja, leg vast en test" bij: "In goud als de premie boven haar mediaan tot dan toe ligt, anders cash. Maandelijks, 2012-2022, daarna controle op zilver. Kluis blijft dicht." Aanpassen kan alleen met een nieuwe regel in het logboek, en alleen vóór de eerste test.

## Waarom
BIS Working Paper 619 (Ornelas en Mauad, 2017, tabel VII) vond over juni 2008 tot en met december 2014 dat een hogere premie samenging met een hoger goudrendement een maand later (coëfficiënt +0,93, t 2,06, aangepaste R² 7,6 procent; zilver 1,4 procent en t 1,33). Dat is alleen binnen de eigen steekproef gemeten.

## Data
- Verwachte beweeglijkheid: CBOE Gold ETF Volatility Index (FRED, GVZCLS), dagelijks sinds 3 juni 2008. Zilver: VXSLVCLS, 16 maart 2011 tot en met 11 februari 2022, daarna gestopt.
- Koers: NAV van WisdomTree Physical Gold en Physical Silver, in euro omgerekend zoals bij de maandregels (ECB). De werkelijke beweeglijkheid komt uit de dollar-NAV.
- Alles vanaf 1 januari 2023 wordt bij het inlezen weggegooid.

## De regel
Long only, fysiek gedekt: helemaal in of helemaal uit (contant, 0 procent), nooit short of geleend.
1. Op de laatste koersdag van de maand: premie = index min de beweeglijkheid van de laatste 21 dagrendementen (wortel van 252 maal het gemiddelde kwadraat van de logrendementen, in procentpunten).
2. In als de premie strikt boven de mediaan ligt van alle maandpremies sinds het begin van de index tot en met deze maand. Anders uit.
3. Uitvoering tegen de NAV van de eerste koersdag van de maand erna. Kosten: goud 6 basispunten en zilver 12 basispunten per retour, half per kant. Tussen twee orders zit altijd meer dan twee beursdagen, dus de afwikkeling is rond.

## Test en lat
- Poging 1, goud, uitvoering vanaf januari 2012 tot en met december 2022 (132 maanden). Lat (Mohamed, 17 december 21:22 UTC), tegen vasthouden van goud: rendement minstens dat van vasthouden, diepste val hooguit 3/4 daarvan, en eis 5: hooguit 9 van 199 cyclisch verschoven versies even goed. Alleen deze poging bepaalt of V1 slaagt.
- Poging 2, zilver, ongewijzigde regel op de eigen index, januari 2012 tot en met januari 2022 (121 maanden). Dit is een controle en draait ongeacht de uitslag op goud. Had vasthouden geen positief rendement, dan geeft de lat geen oordeel en telt alleen de beschrijving.
- Beschrijvend, zonder oordeel: het gemiddelde maandrendement in in- en uit-maanden met t-waarde, en R², ook voor goud over 2015 tot en met 2022 (na de periode van de studie).

## Rekensom vooraf
1.500 kunstmatige markten per geval (onderzoek/zeef_optiepremie.py kunstmatig; uitvoer optieprijzen/rekensom-V1.txt). V1 slaagt in 3,5 procent zonder verband, 11,3 procent bij R² 1 procent per maand, 18,5 procent bij 3 procent en 33,8 procent bij 7,6 procent. Zakken zegt dus weinig over het verband; daarom staat de beschrijving erbij.

## Eerlijkheid vooraf
- Vóór het vastleggen is gezien hoe vaak de regel in de markt zit: goud 34 procent van de maanden met 48 wissels, zilver 57 procent met 55 wissels. Het rendement is niet bekeken en de regel is er niet op aangepast. Goud zit minder vaak in dan in de rekensom, en dat maakt de rendementseis zwaarder.
- 2012 tot en met 2014 valt samen met de periode van de studie; 2015 tot en met 2022 niet.
- Het koersverloop van goud over 2012 tot en met 2022 is uit eerdere tests bekend, en dit is ongeveer de 476e poging in dit project.
