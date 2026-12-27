# U16: drie fasen uur

Vastgelegd op 2026-12-23 (UTC), vóór de eerste run, in de thread "Test regels met meer beslismomenten" (Mohamed, 20 december 2026: "1 nieuwe met dus meer mogelijkheden om te beslissen"; "het gaat niet om de ochtend"). Aanpassen kan alleen met een nieuwe regel in het logboek, en alleen vóór de eerste test.

Arena: historische zeef op 2012-01-01 tot en met 2022-12-31 met onderzoek/zeef_uur.py (regel "U16", metaal goud); de kluis (2023 tot nu) blijft dicht.

## Data en kosten
Uurkaarsen van Dukascopy (biedkoers, dollar, /mnt/project-files/halal-ebt/data-intradag/dukascopy/XAUUSD_uur.csv (opgehaald 20-21 december 2026, tak dukascopy-data van Halal-ebt-live)), alleen uren met handel. Uitvoering alleen in de beursuren van de ETC (09:00-17:30 Amsterdam): een besluit na uur t gaat in tegen de opening van het eerstvolgende uur dat tussen 09:00 en 17:00 Amsterdam begint. Kosten: 0.0006 per retour (half per kant; schatting uit het verslag binnen de dag, 20 december 2026). Vasthouden: één keer kopen en houden.

## De regel
Eén metaal (goud), long only, fysiek gedekt: helemaal in of helemaal uit, nooit short of geleend. Begint "in". Fase elk uur uit de laatste 480 uur: kracht = natuurlijke log van slot nu gedeeld door slot 480 uur eerder, gedeeld door (wortel uit het gemiddelde gekwadrateerde uurrendement over 480 uur maal wortel 480). Kracht boven 1 = stijgend, onder -1 = dalend, anders zijwaarts. Stijgend: in blijven, alleen uit als de RSI over 14 uur onder 20 zakt en weer in boven 50. Dalend: uit als het slot onder 0,995 maal het exponentiële gemiddelde van 120 uur ligt, weer in boven 1,005 maal dat gemiddelde. Zijwaarts: in als de RSI over 14 uur onder 35 zakt, uit als hij boven 65 komt. Bij een faseovergang blijft de positie staan tot de regel van de nieuwe fase iets zegt. Alle lengtes en drempels liggen nu vast.

## Test en lat
Eén snelle zeef, de hoofdvariant. Lat (Mohamed, 17 december 21:22 UTC), hier tegen vasthouden van hetzelfde metaal: rendement minstens dat van vasthouden en diepste val hooguit 3/4 daarvan; eis 5 tegen 199 cyclisch verschoven versies van dezelfde gewenste-positiereeks (hooguit 9 even goed). Eén poging.

## Rekensom vooraf
Op dezelfde 100 toevalsmarkten (53 zonder oordeel): U16 slaagde in 2 van de 47 met oordeel (4 procent), U17 haalde de lat in 7 en slaagde in 2 (4 procent).

## Eerlijkheid vooraf
- Na ongeveer 463 pogingen in dit project is een doorkomer vooral toeval; pas de kluis of papier bevestigt, en een doorkomer gaat ook tegen een nulmeting.
- Idee van Mohamed (23 december 2026 11:13 UTC): per marktfase een andere strategie. De deelregels zijn gekozen na U1-U15 op dezelfde periode (U16 gebruikt de paniek-RSI van U14 en de zone van U1, U17 het kanaal van U9); een doorkomer op goud 2012-2022 zegt daardoor weinig. De kluis van goud blijft dicht (al twee keer gebruikt en het verloop gezien). De eerlijke toets is zilver (zelfde regel, niets aangepast) zodra die data compleet is, na 1 januari 2027. Verschil met E293-E294 (Markov-regimes) en E340-E343 (rotatie): die waren maandelijks op het mandje van vier metalen en veranderden alleen het belegde deel of kozen een regel op zijn eigen verleden; hier kiest de fase per uur een andere in/uit-regel.
- Er is geen logische reden vooraf nodig (afgesproken op 16 december 2026).
