# U11: schommelstop uur

Vastgelegd op 2026-12-22 (UTC), vóór de eerste run, in de thread "Test regels met meer beslismomenten" (Mohamed, 20 december 2026: "1 nieuwe met dus meer mogelijkheden om te beslissen"; "het gaat niet om de ochtend"). Aanpassen kan alleen met een nieuwe regel in het logboek, en alleen vóór de eerste test.

Arena: historische zeef op 2012-01-01 tot en met 2022-12-31 met onderzoek/zeef_uur.py (regel "U11", metaal goud); de kluis (2023 tot nu) blijft dicht.

## Data en kosten
Uurkaarsen van Dukascopy (biedkoers, dollar, /mnt/project-files/halal-ebt/data-intradag/dukascopy/XAUUSD_uur.csv (opgehaald 20-21 december 2026, tak dukascopy-data van Halal-ebt-live)), alleen uren met handel. Uitvoering alleen in de beursuren van de ETC (09:00-17:30 Amsterdam): een besluit na uur t gaat in tegen de opening van het eerstvolgende uur dat tussen 09:00 en 17:00 Amsterdam begint. Kosten: 0.0006 per retour (half per kant; schatting uit het verslag binnen de dag, 20 december 2026). Vasthouden: één keer kopen en houden.

## De regel
Eén metaal (goud), long only, fysiek gedekt: helemaal in of helemaal uit, nooit short of geleend. Begint "in". Uit als het slot onder het hoogste slot van de laatste 240 uur min 40 maal de gemiddelde absolute uurverandering van de laatste 240 uur zakt; weer in als het slot het hoogste slot van de laatste 120 uur haalt. Alle lengtes en drempels liggen nu vast.

## Test en lat
Eén snelle zeef, de hoofdvariant. Lat (Mohamed, 17 december 21:22 UTC), hier tegen vasthouden van hetzelfde metaal: rendement minstens dat van vasthouden en diepste val hooguit 3/4 daarvan; eis 5 tegen 199 cyclisch verschoven versies van dezelfde gewenste-positiereeks (hooguit 9 even goed). Eén poging.

## Rekensom vooraf
Op dezelfde 100 toevalsmarkten (53 zonder oordeel): U11 en U12 slaagden elk in 2 van de 47 met oordeel (4 procent), U15 in 3 (6 procent), U13 en U14 nooit. Voor de ronde samen ongeveer 10 procent kans op een toevalstreffer.

## Eerlijkheid vooraf
- Na ongeveer 456 pogingen in dit project is een doorkomer vooral toeval; pas de kluis of papier bevestigt, en een doorkomer gaat ook tegen een nulmeting.
- Ronde drie komt na U9 (geslaagd op 2012-2022, gezakt op de kluis) en N3. U11 en U12 zijn uit dezelfde hoek als U9 (kanalen en stops). De kluis van goud is voor U9 geopend en daarbij is het verloop van goud in 2023-2026 gezien (piek januari 2026, daarna een val van 38 procent); een kluistoets van een regel uit deze ronde is daardoor zwakker bewijs dan voorheen.
- Er is geen logische reden vooraf nodig (afgesproken op 16 december 2026).
