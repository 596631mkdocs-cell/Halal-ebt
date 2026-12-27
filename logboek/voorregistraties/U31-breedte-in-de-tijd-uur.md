# U31: breedte in de tijd uur

Vastgelegd op 2026-12-27 (UTC), vóór de eerste run, in de thread "Test regels met meer beslismomenten" (Mohamed, 20 december 2026: "1 nieuwe met dus meer mogelijkheden om te beslissen"; "het gaat niet om de ochtend"). Aanpassen kan alleen met een nieuwe regel in het logboek, en alleen vóór de eerste test.

Arena: historische zeef op 2012-01-01 tot en met 2022-12-31 met onderzoek/zeef_uur.py (regel "U31", metaal goud); de kluis (2023 tot nu) blijft dicht.

## Data en kosten
Uurkaarsen van Dukascopy (biedkoers, dollar, /mnt/project-files/halal-ebt/data-intradag/dukascopy/XAUUSD_uur.csv (opgehaald 20-21 december 2026, tak dukascopy-data van Halal-ebt-live)), alleen uren met handel. Uitvoering alleen in de beursuren van de ETC (09:00-17:30 Amsterdam): een besluit na uur t gaat in tegen de opening van het eerstvolgende uur dat tussen 09:00 en 17:00 Amsterdam begint. Kosten: 0.0006 per retour (half per kant; schatting uit het verslag binnen de dag, 20 december 2026). Vasthouden: één keer kopen en houden. Afwikkeling: na een transactie mag de volgende pas 2 beursdagen later (halal, Al Qalam-rapport WisdomTree; zeef met --afwikkeling 2).

## De regel
Eén metaal (goud), long only, fysiek gedekt: altijd minstens voor de helft belegd (0,5, 0,75 of 1,0 van het kapitaal; de rest contant), nooit short of geleend. Begint "in". Elke 24 uur: tel van de laatste 10 blokken van 24 uur hoeveel met een hoger slot eindigden dan ze begonnen. Minstens 6: 1,0 belegd; 4 of 5: 0,75; hooguit 3: 0,5. Alle lengtes en drempels liggen nu vast.

## Test en lat
Eén snelle zeef, de hoofdvariant. Lat (Mohamed, 17 december 21:22 UTC), hier tegen vasthouden van hetzelfde metaal: rendement minstens dat van vasthouden en diepste val hooguit 3/4 daarvan; eis 5 tegen 199 cyclisch verschoven versies van dezelfde gewenste-positiereeks (hooguit 9 even goed). Eén poging.

## Rekensom vooraf
Op dezelfde 100 toevalsmarkten (53 zonder oordeel), met afwikkeling van 2 beursdagen: U28 haalde de lat in 5 en slaagde in 4 van de 47 met oordeel (9 procent), U32 in 4 en 3 (6 procent), U29, U30 en U31 nooit. Voor de ronde samen ongeveer 13 procent kans op een toevalstreffer. Omdat deze regels altijd minstens half belegd zijn, is de val-eis (3/4 van vasthouden) moeilijk te halen.

## Eerlijkheid vooraf
- Na ongeveer 492 pogingen in dit project is een doorkomer vooral toeval; pas de kluis of papier bevestigt, en een doorkomer gaat ook tegen een nulmeting.
- Mohamed (27 december 2026 21:41 UTC): doorgaan met regels op uurgrafieken; hij zag dat goede regels met vasthouden meebewegen maar hoger eindigen. Daarom regels die belegd blijven en alleen de hoeveelheid kiezen. U28, U29 en U30 zijn halve versies van U9, U3 en U14 (na hun uitkomsten bedacht); U32 gebruikt de fase van U16. De kluis van goud blijft dicht (twee keer gebruikt, verloop gezien); de eerlijke toets is zilver. Sinds 24 december zeef ik met afwikkeling (2 beursdagen).
- Er is geen logische reden vooraf nodig (afgesproken op 16 december 2026).
