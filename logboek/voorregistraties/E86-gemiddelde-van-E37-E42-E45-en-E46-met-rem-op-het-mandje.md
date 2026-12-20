# E86: gemiddelde van E37, E42, E45 en E46 met rem op het mandje

Vastgelegd op 17 december 2026 (UTC; de run is gestart voor middernacht), na akkoord van Mohamed (kaart van 21:22 UTC: lat rendement minstens als vasthouden en diepste val hooguit 3/4, volgende rondes zonder kaart; "70 is heel mooi, blijf doortesten" van 23:57 UTC) en vóór de eerste run. Aanpassen kan alleen met een nieuwe regel in het logboek, en alleen vóór de eerste test.

Arena: historische zeef op 2012-01-01 tot en met 2022-12-31 met onderzoek/zeef_metalen.py (regel "E86"); de kluis (2023 tot en met 9 december 2026) blijft dicht. Databron en kosten zijn die van PH (logboekregels 74 tot en met 76). Familie: kantelregels met mildere rem (ronde E77 tot en met E86).

## De regel
Vier metalen (goud, zilver, platina, palladium), long only, fysiek gedekt. Eerste handelsdag van de maand, met de koersen tot en met de dag ervoor. Het gewicht per metaal is het gemiddelde van de gewichten van E37 (de twee metalen met de laagste koersverandering over 21 handelsdagen 0,35 elk, de twee andere 0,15 elk); E42 (de twee metalen met de kleinste verhouding hoogste gedeeld door laagste slot over 252 dagen 0,35 elk, de twee andere 0,15 elk); E45 (correlatie met goud over 63 dagen onder 0,5: 0,35, anders 0,15, samen op 1 genormeerd); E46 (gewicht evenredig met 1 gedeeld door de bèta ten opzichte van de mandje-index, 252 dagen, samen 1). Staat de mandje-index (gelijk gewogen koers van de vier metalen, dagelijks herschikt, alleen als signaal) meer dan 15 procent onder zijn hoogste slot van de laatste 252 dagen, dan worden alle gewichten vermenigvuldigd met 0,75; de rest staat contant. Uitvoering tegen het slot van de beslisdag, 0,2 procent kosten per order. Vasthouden is het gelijke mandje van vier metalen, één keer gekocht. Alle lengtes en drempels liggen nu vast.

## Test en lat
Eén snelle zeef, de hoofdvariant, 2012 tot en met 2022. Lat (Mohamed, 21:22 UTC): rendement minstens 100 procent van dat van het mandje en diepste val hooguit 3/4 van die van het mandje; eis 5 tegen 199 cyclisch verschoven patronen (hooguit 9 even goed). Eén poging.

## Rekensom vooraf (kunstmatige markten, 100 per geval, uitvoer ronde2/ijking-E77-E86-uitvoer.txt)
Zonder echt patroon slaagt deze regel (lat en eis 5 samen) in 0 tot 1,1 procent van de gevallen; met een trendeffect van Sharpe 0,3 in 0 procent. De toets heeft onder deze lat weinig kracht: zakken zegt hier weinig, slagen zou veel zeggen.

## Eerlijkheid vooraf
- Dit zijn combinaties van regels die op dezelfde data het dichtst bij de lat kwamen: "leren van eerdere uitkomsten", een toevalstreffer is zeer waarschijnlijk. Een overlever telt pas als hij daarna op de kluis of op papier slaagt.
- Er is geen logische reden vooraf (afgesproken op 16 december 2026).
