# D4: stochastiek dagelijks

Vastgelegd op 17 december 2026 (UTC), na akkoord van Mohamed (kaart van 17:28 UTC, dagelijks handelen D1 tot en met D5) en vóór de eerste run. Aanpassen kan alleen met een nieuwe regel in het logboek, en alleen vóór de eerste test.

Arena: historische zeef op 2012-01-01 tot en met 2022-12-31 met onderzoek/zeef_metalen.py (regel "D4"); de kluis (2023 tot en met 9 december 2026) blijft dicht. Databron, kosten en lat zijn die van PH (logboekregels 74 tot en met 76). Familie: klassieke grafiekindicator (stochastiek), nu dagelijks.

## De regel
Precies de tekst van E20 (logboek, voorregistratie E20-*), maar elke handelsdag in plaats van elke eerste handelsdag van de maand: per metaal 'in' (0,25) of 'uit' (0,125), de rest contant, op basis van de slotkoersen tot en met de dag ervoor, uitvoering tegen het slot van die dag. Elke dag worden de gewichten teruggezet naar het doel; kosten 0,2 procent van de omzet per order, dus ook het bijsturen na koersverschuiving telt mee. Alle lengtes en drempels zijn die van E20. Vasthouden is het gelijke mandje van vier metalen, één keer gekocht.

## Test
Eén snelle zeef, de hoofdvariant, 2012 tot en met 2022. Lat 'rust' voor mandjes: rendement minstens 75 procent van het mandje en diepste val hooguit 3/4 van die van het mandje; eis 5 tegen 199 cyclisch verschoven dagpatronen (hooguit 9 even goed). Eén poging.

## Rekensom vooraf (kunstmatige markten, 100 per geval, uitvoer ronde2/ijking-D1-D5-uitvoer.txt)
Zonder echt patroon slaagt deze regel (lat en eis 5 samen) in 0 procent van de gevallen; met een trendeffect van Sharpe 0,3 in 1,1 procent. De regel kan een echt patroon van deze soort vrijwel niet vinden: zakken zegt hier weinig.

## Eerlijkheid vooraf
- Dit zijn vijf extra pogingen op dezelfde data (samen met E1 tot en met E36 en eerdere rondes eenenveertig pogingen in deze zoektocht): een toevalstreffer is bij zoveel pogingen vrijwel zeker. Een overlever telt pas als hij daarna op papier slaagt.
- Er is geen logische reden vooraf (afgesproken op 16 december 2026).
