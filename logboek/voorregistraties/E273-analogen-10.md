# E273: analogen 10

Vastgelegd op 2026-12-20 (UTC), onder de doorlopende toestemming van Mohamed (kaart 17 december 18:50 UTC; "Ga ff door met strategieën testen tot ik het doe" van 18 december 21:14 UTC) en vóór de eerste run. Aanpassen kan alleen met een nieuwe regel in het logboek, en alleen vóór de eerste test.

Arena: historische zeef op 2012-01-01 tot en met 2022-12-31 met onderzoek/zeef_metalen.py (regel "E273"); de kluis (2023 tot en met 9 december 2026) blijft dicht. Databron en kosten zijn die van PH (logboekregels 74 tot en met 76). Familie: voorspellen uit het verleden (analogen, regressie), online beleggen (exponentiated gradient, beste vaste verdeling achteraf) en portefeuille-optimalisatie (grootste spreidingsverhouding, grootste Sharpe met krimp) (ronde E273 tot en met E279).

## De regel
Vier metalen (goud, zilver, platina, palladium), long only, fysiek gedekt. Eerste handelsdag van de maand, met de koersen tot en met de dag ervoor. Kenmerken per metaal: koersverandering over 21, 63 en 126 dagen. Van alle eerdere maandstarts (minstens 252 dagen geschiedenis, en de 21 dagen erna al voorbij) de 10 waarvan de kenmerken van alle vier metalen samen het dichtst bij nu liggen (kwadratische afstand); de twee metalen met het hoogste gemiddelde rendement in de 21 dagen na die analogen 0,35, de twee andere 0,15. Minder dan 24 voorbeelden: gelijk gewicht 0,25. Uitvoering tegen het slot van de beslisdag, 0,2 procent kosten per order. Vasthouden is het gelijke mandje van vier metalen, één keer gekocht. Alle lengtes en drempels liggen nu vast.

## Test en lat
Eén snelle zeef, de hoofdvariant, 2012 tot en met 2022. Lat (Mohamed, 17 december 21:22 UTC): rendement minstens 100 procent van dat van het mandje en diepste val hooguit 3/4 van die van het mandje; eis 5 tegen 199 cyclisch verschoven patronen (hooguit 9 even goed). Eén poging.

## Rekensom vooraf (kunstmatige markten, 100 per geval, uitvoer ronde2/ijking-E273-E279-uitvoer.txt)
Slagen (lat en eis 5 samen) in 0.0 tot 1.1 procent van de kunstmatige gevallen. De toets heeft onder deze lat weinig kracht: zakken zegt hier weinig, slagen zou veel zeggen.

## Eerlijkheid vooraf
- Na ongeveer 335 pogingen op dezelfde data is een doorkomer vooral toeval; pas de kluis of papier bevestigt. Nieuwe families: de regels leren uit de hele geschiedenis tot de dag ervoor (vanaf december 2010) in plaats van één vaste indicator. Een doorkomer wordt naast een nulmeting gelegd.
- Er is geen logische reden vooraf nodig (afgesproken op 16 december 2026).
