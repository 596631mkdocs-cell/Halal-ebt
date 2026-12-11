# P3: de twee sterkste metalen houden

Vastgelegd op 11 december 2026 (UTC), na akkoord van Mohamed (kaart van 20:20 UTC) en vóór de eerste dag. Aanpassen kan
alleen met een nieuwe regel in het logboek, en alleen vóór de eerste test.

## De regel

Eerste handelsdag van de maand (en op de eerste dag, 14 december 2026), met alleen koersen van vóór die dag:
rangschik de vier metalen op het rendement over de 252 dagen die 21 dagen eerder eindigen. De twee hoogste krijgen
elk 50 procent van het vermogen, de andere twee niets. Er staat niets contant, behalve wat de kosten kosten.
Dagrendementen zijn de dagrendementen van het dossier (NAV tot en met 9 december 2026, daarna de vastgelegde koersen).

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
- Miffre en Rallis (2007), "Momentum strategies in commodity futures markets", Journal of Banking and Finance;
  Moskowitz, Ooi en Pedersen (2012), "Time series momentum", Journal of Financial Economics. Alleen via samenvattingen gelezen.
  Het bewijs gaat over breed gespreide grondstoffen (tientallen), niet over vier metalen.
Wie aan de andere kant zit: beleggers die te laat op nieuws reageren. Poortscore: matig (3 van 4): de claim is meer
rendement, niet kleinere dalen; de concentratie in twee metalen kan het dal groter maken dan dat van het mandje.
