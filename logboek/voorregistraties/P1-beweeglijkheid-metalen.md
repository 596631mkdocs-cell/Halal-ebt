# P1: beweeglijkheid sturen, vier metalen

Vastgelegd op 11 december 2026 (UTC), na akkoord van Mohamed en vóór de eerste dag. Aanpassen kan
alleen met een nieuwe regel in het logboek, en alleen vóór de eerste test.

## De regel

Eerste handelsdag van de maand (en op de eerste dag, 14 december 2026), met alleen koersen van vóór
die dag: voor elk metaal het gewicht 0,25 x min(1; v252 / v63), met v63 en v252 de standaardafwijking
van de laatste 63 en 252 beschikbare dagrendementen. Wat niet belegd is, staat contant. Kopen en
verkopen naar dat gewicht van het vermogen van dat moment.

## Speelveld en begin

Fysiek gedekte WisdomTree-fondsen die de oefenrekening van Trading 212 aanbiedt, in euro: goud
(PHAUa_EQ), zilver (PHAGa_EQ), platina (VZLAd_EQ) en palladium (VZLBd_EQ). Alleen kopen en
verkopen tegen contant: geen hefboom, geen short, niets anders. Papieren kasboek, begin 1.000
euro, op de eerste dag verdeeld als 250 euro per metaal volgens de regel hieronder.
Eerste dag: maandag 14 december 2026. Besluit en uitvoering op de koers van de oefenrekening
(`currentPrice`) bij de run van 10:10 Amsterdamse tijd; is die metaalbeurs dan dicht, dan de koers
van de eerste run erna. Kosten: 0,2 procent van de omzet per order (spread plus wisselkosten,
hetzelfde als in de ijking). Geen modellen: de regel is deterministisch.

Het mandje van vasthouden: 250 euro per metaal op de eerste dag gekocht, daarna niet herschikt.

Dossier voor de beweeglijkheid: dagrendementen uit de NAV-exports van WisdomTree (goud, zilver,
platina, palladium; tot en met 9 december 2026), daarna uit de dagkoersen die de run zelf vastlegt.
Dagen zonder koers tellen niet mee. De NAV-exports staan in /mnt/project-files/halal-ebt/data-live/
(goud, zilver) en data-ronde2/wisdomtree/ (platina, palladium).

## Meetmomenten en wat telt

Meetdagen: 13 maart 2027, 13 juni 2027 en 13 december 2027 (3, 6 en 12 maanden). Per meetdag:
rendement en diepste val van de regel en van het mandje, na kosten. De regel heet "rustig" als zijn
rendement minstens 75 procent van dat van het mandje is (bij verlies: niet meer verlies) en zijn
diepste val hooguit 3/4 van die van het mandje. Dit is GEEN bewijs: op kunstmatige markten kan zo'n
toets een regel als deze niet bewijzen (ijking, 10 december 2026: een werkende regel slaagt in 2
tot 4 procent van de gevallen). Een uitkomst is hooguit een aanwijzing. Mohamed koos op 11 december
2026 om op papier mee te lopen in plaats van te bewijzen.

## Bronnen en kanttekeningen
- Harvey, Hoyle, Korgaonkar, Rattray, Sargaison en Van Hemert (2018), "The Impact of Volatility
  Targeting", Journal of Portfolio Management: de winst in Sharpe geldt voor aandelen en krediet; bij
  grondstoffen is ze verwaarloosbaar, de kans op extreme verliezen wordt wel kleiner.
- Moreira en Muir (2017), Journal of Finance: voor aandelenfactoren.
- Cederburg, O'Doherty, Wang en Yan (2020), Journal of Financial Economics: buiten de steekproef
  winnen beweeglijkheidsportefeuilles niet van de ongestuurde, behalve bij kosten die dit nog
  verslechteren (Barroso en Detzel).
Alleen de samenvattingen zijn gelezen. Wie aan de andere kant zit: beleggers die na een schok te
laat afstoten of bijkopen. Verwachting: iets minder rendement, 10 tot 30 procent kleinere diepste val.
