# Q1 tot en met Q8: acht maandregels op 1990 tot en met 2010

Vastgelegd op 27 december 2026 (UTC), voordat het koersbestand binnen was. Mohamed koos die dag op twee kaarten: om 13:23 UTC "Ja, leg vast en test" (E254, E208 en E216 één keer op koersen van 1990 tot en met 2010) en om 13:32 UTC "Acht regels, ruimere lat": "Ook E242, E256, twee versies zonder palladium en een trendregel. Val hooguit 85% van vasthouden; toevalstoets kijkt naar rendement per val." Aanpassen kan alleen met een nieuwe regel in het logboek, en alleen vóór de eerste test.

## Waarom
De regels zijn gekozen op 2012 tot en met 2022, na honderden pogingen op dezelfde jaren. Van 1990 tot en met 2010 is in dit project nog geen enkele regeluitslag bekeken. Mohamed vroeg E242 en E256 mee te nemen, zonder palladium te testen, de lat opnieuw te beoordelen en regels op de trend te combineren.

## Data
Dagelijkse Londense fixings in dollar van goud, zilver, platina en palladium (Kaggle, lsind18/daily-london-metal-fix-prices), door Mohamed aangeleverd. De middagfixing waar die bestaat, anders de enige fixing. Alleen dagen waarop alle vier een koers hebben. Alles na 31 december 2010 wordt bij het lezen weggegooid. In dollar, omdat de euro pas vanaf 1999 bestaat.

Eerst een controle zonder regeluitslag (onderzoek/zeef_historie.py controle): gaten, uitschieters en de vergelijking met de NAV van WisdomTree. Het bestand komt met zijn vingerafdruk in het logboek. Een duidelijke tikfout in de koers mag alleen vóór de eerste poging worden geschrapt, met een regel in het logboek. Klopt het bestand niet, dan wordt er niet getest.

## De regels
Long only, fysiek gedekt. Beslissing op de eerste koersdag van de maand met koersen tot en met de dag ervoor, uitvoering tegen de fixing van de beslisdag, 0,2 procent kosten per order. De eerste maand is de eerste met 253 eerdere koersdagen. De twee gekozen metalen krijgen 0,5 elk, de rest is contant.
- Keuze "val": de kleinste diepste val over 126 dagen. Keuze "ulcer": de kleinste ulcerindex over 126 dagen. Keuze "som": de laagste som van beide rangen.
- Breedterem: staan er twee of meer metalen niet boven hun gemiddelde van 63 dagen, dan alles maal 0,75. Met vier metalen is dat de rem van E216; met drie metalen betekent het minder dan twee van drie erboven.

| Naam | Regel | Keuze | Rem | Metalen |
|---|---|---|---|---|
| Q1 | E254 | ulcer | geen | vier |
| Q2 | E208 | val | geen | vier |
| Q3 | E216 | val | breedterem | vier |
| Q4 | E242 | ulcer | breedterem | vier |
| Q5 | E256 | som | breedterem | vier |
| Q6 | E242 zonder palladium | ulcer | breedterem | goud, zilver, platina |
| Q7 | E256 zonder palladium | som | breedterem | goud, zilver, platina |
| Q8 | E256 met trap | som | drie of vier metalen erboven 1, twee 0,75, minder 0,5 | vier |

## Test en lat
Eén poging per regel. Vasthouden is het gelijke mandje van de metalen van die regel, één keer gekocht. Een regel slaagt als hij alle eisen haalt:
1. Rendement minstens dat van het mandje. Q6 en Q7 moeten ook minstens het rendement van goud alleen halen.
2. Diepste val hooguit 85 procent van die van het mandje.
3. Hooguit 9 van 199 cyclisch verschoven versies hebben minstens evenveel log-rendement gedeeld door diepste val.

Had het mandje geen positief rendement, dan is er geen oordeel. De nieuwe lat geldt niet met terugwerkende kracht: regels die eerder zakten, blijven gezakt.

Daarna, ongeacht de uitslag, een nulmeting: 400 willekeurige regels van dezelfde soort (twee metalen op een willekeurige mix van zes maten, willekeurige rem, zaad 6) langs dezelfde lat. Een doorkomer die niet bij de beste 5 procent van die 400 hoort op log-rendement gedeeld door diepste val, melden we als effect van de periode.

## Rekensom vooraf
1.000 kunstmatige markten van 236 maanden per geval (onderzoek/zeef_historie.py kunstmatig 1000; uitvoer toets-1990-2010/rekensom-Q1-Q8.txt). Zonder voorspelbaarheid slaagt een regel in 0,4 tot 3,8 procent van de gevallen, en minstens een van de acht in 4,8 tot 13,3 procent. Met een echte, trage trend slagen de regels met vier metalen in 25 tot 33 procent en die zonder palladium in 16 procent. Zakken bewijst dus niet dat een regel niets kan.

## Eerlijkheid vooraf
- De acht regels lijken sterk op elkaar en tellen niet als acht losse bewijzen. Eén doorkomer van de acht kan toeval zijn.
- De grote lijn van de metaalprijzen over deze jaren is algemeen bekend; de uitslag van regels op deze jaren niet.
- De producten bestonden toen nog niet. Een fixing is geen uitvoerprijs; de spread in palladium en platina was in de jaren negentig waarschijnlijk groter dan nu.
- Q6, Q7 en Q8 zijn nieuw en nooit op andere jaren getest. Slagen ze, dan volgt eerst een toets op 2012 tot en met 2022.
- De kluis (2023 en later) blijft dicht.
