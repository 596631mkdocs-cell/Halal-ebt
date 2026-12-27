# U10: onrustig en dalend uur

Vastgelegd op 2026-12-22 (UTC), vóór de eerste run, in de thread "Test regels met meer beslismomenten" (Mohamed, 20 december 2026: "1 nieuwe met dus meer mogelijkheden om te beslissen"; "het gaat niet om de ochtend"). Aanpassen kan alleen met een nieuwe regel in het logboek, en alleen vóór de eerste test.

Arena: historische zeef op 2012-01-01 tot en met 2022-12-31 met onderzoek/zeef_uur.py (regel "U10", metaal goud); de kluis (2023 tot nu) blijft dicht.

## Data en kosten
Uurkaarsen van Dukascopy (biedkoers, dollar, /mnt/project-files/halal-ebt/data-intradag/dukascopy/XAUUSD_uur.csv (opgehaald 20-21 december 2026, tak dukascopy-data van Halal-ebt-live)), alleen uren met handel. Uitvoering alleen in de beursuren van de ETC (09:00-17:30 Amsterdam): een besluit na uur t gaat in tegen de opening van het eerstvolgende uur dat tussen 09:00 en 17:00 Amsterdam begint. Kosten: 0.0006 per retour (half per kant; schatting uit het verslag binnen de dag, 20 december 2026). Vasthouden: één keer kopen en houden.

## De regel
Eén metaal (goud), long only, fysiek gedekt: helemaal in of helemaal uit, nooit short of geleend. Begint "in". Beweeglijkheid en maatstaf als in U3. Uit als de beweeglijkheid boven 1,5 maal de maatstaf ligt en het slot onder het exponentiële gemiddelde van 24 uur; weer in als de beweeglijkheid onder 1,2 maal de maatstaf zakt of het slot boven 1,005 maal dat gemiddelde komt. Alle lengtes en drempels liggen nu vast.

## Test en lat
Eén snelle zeef, de hoofdvariant. Lat (Mohamed, 17 december 21:22 UTC), hier tegen vasthouden van hetzelfde metaal: rendement minstens dat van vasthouden en diepste val hooguit 3/4 daarvan; eis 5 tegen 199 cyclisch verschoven versies van dezelfde gewenste-positiereeks (hooguit 9 even goed). Eén poging.

## Rekensom vooraf
Op dezelfde 100 toevalsmarkten als bij U1-U5 (53 zonder oordeel): U6, U7, U8 en U10 haalden de lat nooit; U9 haalde de lat in 7 en slaagde in 4 van de 47 met oordeel (9 procent). Een doorkomer U9 is dus zwak bewijs; de andere vier slagen op toeval zelden. Voor de ronde samen ongeveer 9 procent kans op een toevalstreffer.

## Eerlijkheid vooraf
- Na ongeveer 450 pogingen in dit project is een doorkomer vooral toeval; pas de kluis of papier bevestigt, en een doorkomer gaat ook tegen een nulmeting.
- Ronde twee komt na de uitkomst van U1-U5 op dezelfde periode: U6 combineert U1 en U3 (U3 had het hoogste rendement en een te grote val), U8 is het spiegelbeeld van U4. Dat verhoogt de kans op een toevalstreffer.
- Er is geen logische reden vooraf nodig (afgesproken op 16 december 2026).
