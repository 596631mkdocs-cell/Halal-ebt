# E1: ensemble van vijf indicatoren op de vier metalen

Vastgelegd op 17 december 2026 (UTC), na akkoord van Mohamed (kaart van 14:03 UTC) en vóór de eerste run. Aanpassen kan alleen met een nieuwe regel in het logboek, en alleen vóór de eerste test.

Arena: historische zeef op 2012-01-01 tot en met 2022-12-31 met onderzoek/zeef_metalen.py (regel "E1"); de kluis (2023 tot en met 9 december 2026) blijft dicht. Databron, kosten en lat zijn die van PH (logboekregels 74 tot en met 76).

Mohamed liet de eis van een logische reden los: puur voorspelling, combineren en testen. De rest van de werkwijze blijft: vooraf vastleggen, lat 'rust' voor mandjes, long only, fysiek gedekt, één zeef, kluis dicht.

## De regel
Eerste handelsdag van de maand, met de koersen tot en met de dag ervoor. Per metaal vijf ja/nee-indicatoren:
1. trend: slot boven het gemiddelde van de laatste 210 dagen;
2. 12-1 momentum: rendement over de laatste 252 dagen min de laatste 21 is positief;
3. korte momentum: rendement over de laatste 63 dagen is positief;
4. rustige beweeglijkheid: standaardafwijking van de laatste 63 dagrendementen lager dan die over 252 dagen;
5. niet diep onder de top: slot minstens 85 procent van het hoogste slot van de laatste 252 dagen.
Gewicht per metaal = 0,25 x (aantal indicatoren dat ja zegt) / 5; de rest staat contant. Uitvoering tegen het slot van de beslisdag, 0,2 procent kosten per order. Vasthouden = gelijk mandje, één keer gekocht. Alle lengtes en drempels liggen nu vast en worden niet aangepast.

## Test
Eén snelle zeef, de hoofdvariant, 2012-01-01 tot en met 2022-12-31 (zoals PH en I1, zelfde data en kosten, kluis dicht). Lat 'rust': rendement minstens 75 procent van het mandje en diepste val hooguit 3/4 van die van het mandje. Eis 5 tegen 199 cyclisch verschoven patronen. Eén poging.

## Rekensom vooraf (300 kunstmatige markten per geval)
- Zonder patroon slaagt het ensemble (lat en eis 5 samen) in 5,7 tot 7,4 procent van de gevallen: iets boven de beloofde 5 procent.
- Met een echt trendeffect (Sharpe 0,3 per metaal) slaagt hij in 26,6 procent.

## Eerlijke verwachting
I1 (alleen trend) zakte op de echte data omdat het te veel rendement liet liggen (8,5 tegen 60,7 procent voor het mandje). Een ensemble in gradaties legt minder vaak alles in contant, maar blijft een trend-achtige regel in een periode waarin metalen vooral omhoog gingen. Mijn schatting: kleine kans dat hij de lat haalt. Dit is geen idee uit de literatuur maar een combinatie van bekende indicatoren; slagen zou een aanwijzing zijn, geen bewijs, en elke extra combinatie die we daarna proberen telt als extra poging (meer pogingen betekent meer kans op toevallig slagen).
