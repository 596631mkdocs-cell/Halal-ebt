# E18: MACD

Vastgelegd op 17 december 2026 (UTC), na akkoord van Mohamed (kaart van 14:55 UTC, ronde E17 tot en met E21) en vóór de eerste run. Aanpassen kan alleen met een nieuwe regel in het logboek, en alleen vóór de eerste test.

Arena: historische zeef op 2012-01-01 tot en met 2022-12-31 met onderzoek/zeef_metalen.py (regel "E18"); de kluis (2023 tot en met 9 december 2026) blijft dicht. Databron, kosten en lat zijn die van PH (logboekregels 74 tot en met 76). Familie: klassieke grafiekindicator (trendoscillator). Ronde van vijf: E17 tot en met E21, tekst in het voorstel van 17 december 2026. Alleen slotkoersen (geen hoog en laag).

## De regel
Vier metalen (goud, zilver, platina, palladium), long only, fysiek gedekt. Eerste handelsdag van de maand, met de koersen tot en met de dag ervoor. Per metaal: EMA van 12 dagen min EMA van 26 dagen van het slot (reeks van de laatste 250 dagen, begonnen bij de eerste waarde); signaallijn = EMA van 9 dagen van de MACD. Ligt de MACD boven de signaallijn, dan is het metaal 'in' (0,25), anders 'uit' (0,125). De rest staat contant. Uitvoering tegen het slot van de beslisdag, 0,2 procent kosten per order. Vasthouden is het gelijke mandje van vier metalen, één keer gekocht. Alle lengtes en drempels liggen nu vast.

## Test
Eén snelle zeef, de hoofdvariant, 2012 tot en met 2022. Lat 'rust' voor mandjes: rendement minstens 75 procent van het mandje en diepste val hooguit 3/4 van die van het mandje; eis 5 tegen 199 cyclisch verschoven patronen (hooguit 9 even goed). Eén poging.

## Rekensom vooraf (kunstmatige markten, 120 per geval, uitvoer ronde2/ijking-E17-E21-uitvoer.txt)
Zonder echt patroon slaagt deze regel (lat en eis 5 samen) in 2,6 tot 8 procent van de gevallen; met een trendeffect van Sharpe 0,3 in 2 procent. Een geslaagde zeef is dus een aanwijzing, geen bewijs.

## Eerlijkheid vooraf
- Dit is de vierde ronde van vijf op dezelfde data (samen met E1 tot en met E16 eenentwintig pogingen in deze zoektocht): de kans dat minstens één door toeval slaagt is boven 70 procent. Een overlever gaat eerst op papier meelopen en telt pas daarna mee.
- Dagelijkse signalen die maandelijks worden gelezen; ze zijn bedacht voor korte termijn. Er is geen logische reden vooraf (afgesproken op 16 december 2026).
