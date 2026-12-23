# U19: macd uur

Vastgelegd op 2026-12-23 (UTC), vóór de eerste run, in de thread "Test regels met meer beslismomenten" (Mohamed, 20 december 2026: "1 nieuwe met dus meer mogelijkheden om te beslissen"; "het gaat niet om de ochtend"). Aanpassen kan alleen met een nieuwe regel in het logboek, en alleen vóór de eerste test.

Arena: historische zeef op 2012-01-01 tot en met 2022-12-31 met onderzoek/zeef_uur.py (regel "U19", metaal goud); de kluis (2023 tot nu) blijft dicht.

## Data en kosten
Uurkaarsen van Dukascopy (biedkoers, dollar, /mnt/project-files/halal-ebt/data-intradag/dukascopy/XAUUSD_uur.csv (opgehaald 20-21 december 2026, tak dukascopy-data van Halal-ebt-live)), alleen uren met handel. Uitvoering alleen in de beursuren van de ETC (09:00-17:30 Amsterdam): een besluit na uur t gaat in tegen de opening van het eerstvolgende uur dat tussen 09:00 en 17:00 Amsterdam begint. Kosten: 0.0006 per retour (half per kant; schatting uit het verslag binnen de dag, 20 december 2026). Vasthouden: één keer kopen en houden.

## De regel
Eén metaal (goud), long only, fysiek gedekt: helemaal in of helemaal uit, nooit short of geleend. Begint "in". MACD = exponentieel gemiddelde van 48 uur min dat van 104 uur, signaal = exponentieel gemiddelde van 36 uur van de MACD. Uit als de MACD onder het signaal en onder nul ligt, weer in als de MACD boven het signaal komt. Alle lengtes en drempels liggen nu vast.

## Test en lat
Eén snelle zeef, de hoofdvariant. Lat (Mohamed, 17 december 21:22 UTC), hier tegen vasthouden van hetzelfde metaal: rendement minstens dat van vasthouden en diepste val hooguit 3/4 daarvan; eis 5 tegen 199 cyclisch verschoven versies van dezelfde gewenste-positiereeks (hooguit 9 even goed). Eén poging.

## Rekensom vooraf
Op dezelfde 100 toevalsmarkten (53 zonder oordeel): U21 slaagde in 2 van de 47 met oordeel (4 procent); U18, U19, U20 en U22 nooit (U20 haalde de lat in 2 maar niet eis 5). Voor de ronde samen ongeveer 4 procent kans op een toevalstreffer.

## Eerlijkheid vooraf
- Na ongeveer 466 pogingen in dit project is een doorkomer vooral toeval; pas de kluis of papier bevestigt, en een doorkomer gaat ook tegen een nulmeting.
- Mohamed (23 december 2026 11:26 UTC): 'blijf de uur koersen rekenen'. Klassieke indicatoren op uren die nog niet getest zijn (Bollinger, MACD, kruising van gemiddelden, stochastiek, schokuur). De kluis van goud blijft dicht (al twee keer gebruikt en het verloop gezien); een doorkomer gaat tegen een nulmeting en daarna ongewijzigd naar zilver.
- Er is geen logische reden vooraf nodig (afgesproken op 16 december 2026).
