# U3: beweeglijkheidsrem uur

Vastgelegd op 2026-12-22 (UTC), vóór de eerste run, in de thread "Test regels met meer beslismomenten" (Mohamed, 20 december 2026: "1 nieuwe met dus meer mogelijkheden om te beslissen"; "het gaat niet om de ochtend"). Aanpassen kan alleen met een nieuwe regel in het logboek, en alleen vóór de eerste test.

Arena: historische zeef op 2012-01-01 tot en met 2022-12-31 met onderzoek/zeef_uur.py (regel "U3", metaal goud); de kluis (2023 tot nu) blijft dicht.

## Data en kosten
Uurkaarsen van Dukascopy (biedkoers, dollar, /mnt/project-files/halal-ebt/data-intradag/dukascopy/XAUUSD_uur.csv (opgehaald 20-21 december 2026, tak dukascopy-data van Halal-ebt-live)), alleen uren met handel. Uitvoering alleen in de beursuren van de ETC (09:00-17:30 Amsterdam): een besluit na uur t gaat in tegen de opening van het eerstvolgende uur dat tussen 09:00 en 17:00 Amsterdam begint. Kosten: 0.0006 per retour (half per kant; schatting uit het verslag binnen de dag, 20 december 2026). Vasthouden: één keer kopen en houden.

## De regel
Eén metaal (goud), long only, fysiek gedekt: helemaal in of helemaal uit, nooit short of geleend. Begint "in". Beweeglijkheid = wortel uit het gemiddelde gekwadrateerde uurrendement van de laatste 24 uur; maatstaf = de mediaan daarvan over de 1.440 uur ervoor, elke 24 uur bijgewerkt. Uit als de beweeglijkheid boven 2 maal de maatstaf komt, weer in als hij onder 1,3 maal zakt. Alle lengtes en drempels liggen nu vast.

## Test en lat
Eén snelle zeef, de hoofdvariant. Lat (Mohamed, 17 december 21:22 UTC), hier tegen vasthouden van hetzelfde metaal: rendement minstens dat van vasthouden en diepste val hooguit 3/4 daarvan; eis 5 tegen 199 cyclisch verschoven versies van dezelfde gewenste-positiereeks (hooguit 9 even goed). Eén poging.

## Rekensom vooraf
Op 100 toevalsmarkten zonder voorsprong (uurrendementen met goudachtige beweeglijkheid per uur van de dag en wisselende rustige en drukke periodes, 11 jaar, zelfde kosten en uitvoering; geen echte koers gebruikt) had vasthouden in 53 geen positief rendement (geen oordeel). Van de 47 met oordeel haalde U1 de lat in 3 en slaagde in 2 (4 procent), U3 1 en 1 (2 procent), U2, U4 en U5 nooit. Kans op een toevalstreffer per regel dus 0 tot 4 procent; voor de hele ronde van vijf ongeveer 6 procent. Het onderscheidend vermogen bij een echte voorsprong is niet berekend; met ongeveer 2.800 handelsdagen is een voorsprong per retour van enkele basispunten aantoonbaar (verslag binnen de dag), maar de lat vraagt vooral een kleinere val bij minstens hetzelfde rendement.

## Eerlijkheid vooraf
- Na ongeveer 445 pogingen in dit project is een doorkomer vooral toeval; pas de kluis of papier bevestigt, en een doorkomer gaat ook tegen een nulmeting.
- De meting dag tegen nacht (21 december, op dezelfde periode) is vóór deze ronde bekeken: goud steeg vooral buiten de beursuren. U4 is mede daardoor ingegeven en heeft dus extra kans op een toevalstreffer.
- Er is geen logische reden vooraf nodig (afgesproken op 16 december 2026).
