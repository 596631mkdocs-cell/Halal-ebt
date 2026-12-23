# U25: trendend en dalend uur

Vastgelegd op 2026-12-23 (UTC), vóór de eerste run, in de thread "Test regels met meer beslismomenten" (Mohamed, 20 december 2026: "1 nieuwe met dus meer mogelijkheden om te beslissen"; "het gaat niet om de ochtend"). Aanpassen kan alleen met een nieuwe regel in het logboek, en alleen vóór de eerste test.

Arena: historische zeef op 2012-01-01 tot en met 2022-12-31 met onderzoek/zeef_uur.py (regel "U25", metaal goud); de kluis (2023 tot nu) blijft dicht.

## Data en kosten
Uurkaarsen van Dukascopy (biedkoers, dollar, /mnt/project-files/halal-ebt/data-intradag/dukascopy/XAUUSD_uur.csv (opgehaald 20-21 december 2026, tak dukascopy-data van Halal-ebt-live)), alleen uren met handel. Uitvoering alleen in de beursuren van de ETC (09:00-17:30 Amsterdam): een besluit na uur t gaat in tegen de opening van het eerstvolgende uur dat tussen 09:00 en 17:00 Amsterdam begint. Kosten: 0.0006 per retour (half per kant; schatting uit het verslag binnen de dag, 20 december 2026). Vasthouden: één keer kopen en houden.

## De regel
Eén metaal (goud), long only, fysiek gedekt: helemaal in of helemaal uit, nooit short of geleend. Begint "in". Autocorrelatie (vertraging 1 uur) van de uurrendementen over 240 uur, elke 24 uur bijgewerkt. Uit als die boven 0,05 ligt en het slot meer dan 1 procent onder dat van 24 uur eerder; weer in als het slot boven dat van 24 uur eerder ligt. Alle lengtes en drempels liggen nu vast.

## Test en lat
Eén snelle zeef, de hoofdvariant. Lat (Mohamed, 17 december 21:22 UTC), hier tegen vasthouden van hetzelfde metaal: rendement minstens dat van vasthouden en diepste val hooguit 3/4 daarvan; eis 5 tegen 199 cyclisch verschoven versies van dezelfde gewenste-positiereeks (hooguit 9 even goed). Eén poging.

## Rekensom vooraf
Op dezelfde 100 toevalsmarkten (53 zonder oordeel; volume kunstmatig, meer bij grote bewegingen): U27 haalde de lat in 6 en slaagde in 4 van de 47 met oordeel (9 procent); U23, U24, U25 en U26 nooit. Voor de ronde samen ongeveer 9 procent kans op een toevalstreffer.

## Eerlijkheid vooraf
- Na ongeveer 471 pogingen in dit project is een doorkomer vooral toeval; pas de kluis of papier bevestigt, en een doorkomer gaat ook tegen een nulmeting.
- Mohamed (23 december 2026 11:26 UTC): 'blijf de uur koersen rekenen'. Nieuwe families: volume (tikvolume van Dukascopy), weekgat, autocorrelatie, scheefheid en diepte van het dal. De kluis van goud blijft dicht; een doorkomer gaat tegen een nulmeting en daarna ongewijzigd naar zilver.
- Er is geen logische reden vooraf nodig (afgesproken op 16 december 2026).
