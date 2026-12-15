# I1: trend over 10 maanden per metaal

Vastgelegd op 15 december 2026 (UTC), na akkoord van Mohamed (kaart van 22:22 UTC) en vóór de eerste run. Aanpassen kan alleen met een nieuwe regel in het logboek, en alleen vóór de eerste test.

Arena: historische zeef op 2012-01-01 tot en met 2022-12-31 met onderzoek/zeef_metalen.py (regel "I1"); de kluis (2023 tot en met 9 december 2026) blijft dicht. Databron, kosten en lat zijn die van PH (logboekregels 74 tot en met 76).

## De regel
Eerste handelsdag van de maand, met de koersen tot en met de dag ervoor: een metaal krijgt 25 procent van het vermogen als zijn slot hoger is dan het gemiddelde van de laatste 210 handelsdagen (ongeveer 10 maanden), anders staat dat deel contant. Uitvoering tegen het slot van de beslisdag, 0,2 procent kosten per order. Vasthouden is het gelijke mandje van vier metalen, één keer gekocht. Lat 'rust' voor mandjes (rendement minstens 75 procent van het mandje, diepste val hooguit 3/4), eis 5 tegen 199 cyclisch verschoven patronen, zoals bij PH.

## Eerlijkheid vooraf
- Dit is een variant van H1 (trend op goud en zilver, gezakt). Verschil: een mandje van vier metalen, de lat 'rust' in plaats van meer rendement, platina en palladium erbij. Jouw werkwijze sluit "varianten van een gezakt idee" uit; hier is het jouw oordeel of dat verschil groot genoeg is.
- Bron: Faber (2007) over 10 maanden en Hurst, Ooi en Pedersen (2017) over een eeuw aan trend. Beide gaan over veel markten die niet samen bewegen, niet over vier metalen. Alleen via samenvattingen gelezen.
- Poortscore: 4 van 4 (a reden, b stand in andere markten, c kosten bij maandelijks handelen, d kleinere dalen met bijna gelijk rendement is juist de claim), maar met de kanttekening dat bewijs voor vier metalen ontbreekt.

## Rekensom vooraf (kunstmatige markten, 300 per geval, onderzoek/ijking_kiezen.py)
- Zonder patroon in de koersen slaagt de regel (lat en eis 5 samen) in 5 tot 9 procent van de gevallen: iets boven de beloofde 5 procent, want trend heeft in een stijgende markt een voordeel in de lat zelf.
- Met een echt trendeffect (Sharpe 0,3 per metaal) slaagt hij in 32 procent.
- Zeef op echte data: slagen is een aanwijzing, zakken zegt weinig. Elke run telt als poging.

## Seizoen
De Halloween-regel (belegd november tot en met april) heb ik ook doorgerekend, maar met de toets op verschoven patronen is hij niet te toetsen: een patroon dat elk jaar terugkeert verschuift naar zichzelf. Daarvoor is een eigen toets nodig; dat bouw ik niet zonder dat de poort hem hoger dan matig scoort.
