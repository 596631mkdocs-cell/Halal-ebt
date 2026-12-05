# H1: trendvolgen per maand op goud en zilver

Vastgelegd op 3 december 2026 (UTC), voordat er koersdata is opgehaald. Er is nog niets
getest.
Aanpassen kan alleen met een nieuwe regel in het logboek, en alleen vóór de eerste test.

**Gewijzigd op 5 december 2026, vóór enige test en vóór er koersdata van goud of zilver
was bekeken:** de lat van het signaal ligt op nul in plaats van op de korte eurorente.
Het artikel trekt de risicovrije rente af als wat een belegger met cash had kunnen
verdienen. In onze opzet levert contant geld niets op (regel 5), dus dat alternatief is
nul. Op verzoek van Mohamed. Verder is niets veranderd.

## Bron

Moskowitz, Ooi en Pedersen, "Time series momentum", Journal of Financial Economics 104
(2012), 228-250. Online sinds 11 december 2011. Gelezen: de volledige tekst, via
<https://fairmodel.econ.yale.edu/ec439/jpde.pdf>.

## Wat het artikel deed

- Signaal: het teken van het overrendement over de afgelopen 12 maanden. Positief is
  long, negatief is short. De positie blijft één maand staan. De laatste maand telt mee.
- Positiegrootte: 40 procent gedeeld door de verwachte volatiliteit van de markt, dus
  met hefboom waar de markt rustig is.
- Markten: 58 futures, waaronder goud (data vanaf december 1969) en zilver (vanaf
  januari 1965). De strategie is gemeten van januari 1985 tot en met december 2009.
- Uitkomst: alle 58 markten positief, 52 significant op 5 procent. De gespreide
  portefeuille haalt een Sharpe-ratio boven 1 en een alfa van 1,58 procent per maand
  (t = 7,99). Terugkijken over 1, 3, 6, 9 en 12 maanden werkt allemaal (t van de alfa:
  4,34, 5,35, 5,03, 6,06 en 6,61). Bij 24, 36 en 48 maanden zakt het weg (3,95, 2,70, 1,84).
- Niet in het artikel: een versie met alleen long, transactiekosten, en cijfers voor
  goud of zilver afzonderlijk.

## Wat later onderzoek daarop afdong

- Kim, Tse en Wald (2016), Journal of Financial Markets 30, 103-124: de resultaten komen
  volgens hen grotendeels van het schalen op volatiliteit. Zonder schalen geven
  tijdreeksmomentum en vasthouden "similar cumulative returns".
  <https://ideas.repec.org/a/eee/finmar/v30y2016icp103-124.html>
- Huang, Li, Wang en Zhou (2020), Journal of Financial Economics 135, 774-794: per markt
  bekeken is er "little evidence", binnen en buiten de steekproef. De strategie presteert
  vrijwel gelijk aan een strategie die geen voorspelbaarheid nodig heeft.
  <https://ideas.repec.org/a/eee/jfinec/v135y2020i3p774-794.html>

Van deze twee artikelen is alleen de samenvatting gelezen. Ze raken onze vertaling
direct, want wij schalen niet op volatiliteit.

## Onze vertaling

| Het artikel | Wij | Waarom |
| --- | --- | --- |
| Long en short | Long of contant | Short is niet toegestaan |
| 40 procent gedeeld door de volatiliteit | 100 of 0 procent | Geen hefboom. Bij de volatiliteit uit het artikel (goud 21,37 en zilver 31,11 procent) komt 40 procent neer op ongeveer 1,9 en 1,3 keer het kapitaal |
| Futures in dollar | De prijs in euro | Je verdient en verliest in euro |
| Overrendement van een future | Het rendement in euro over 12 maanden, met de lat op nul | Het artikel trekt de risicovrije rente af als wat cash had opgeleverd. Bij ons levert contant geld niets op (regel 5), dus dat alternatief is nul |
| Geen kosten | Alle kosten | Spread, wisselkosten en lopende kosten |
| Handelen op het slot van het signaal | Handelen op de eerstvolgende handelsdag | Regel van de tijdmachine: beslissen op de laatste afgesloten koers, uitvoeren tegen de volgende |

Elke afwijking volgt uit een beperking. Geen enkele is gekozen met het oog op de uitkomst.

## De regel

Voor goud en voor zilver afzonderlijk:

1. Beslismoment: de laatste handelsdag van de kalendermaand, na het slot. In code: de
   dag waarna de volgende werkdag in een nieuwe maand valt. Is er op die dag geen koers,
   dan valt het besluit bij de eerste koers van de nieuwe maand, met het signaal van het
   maandeinde.
2. Signaal: het slot van het maandeinde gedeeld door het slot van het maandeinde 12
   maanden eerder, min 1. Er gaat geen rente af.
   Ontbreekt het slot van 12 maanden eerder, dan is er die maand geen
   besluit en blijft de positie zoals ze was.
3. Besluit: is de uitkomst groter dan nul, dan 100 procent in het metaal. Anders 0
   procent, dus alles contant.
4. Uitvoering: op de eerstvolgende handelsdag, tegen de openingskoers als de bron die
   heeft en anders tegen de eerstvolgende koers van de bron, met kosten. Na een
   transactie mag de volgende pas na de afwikkeling (twee handelsdagen).
5. Geld dat contant staat, levert geen rente op.

Code: `src/halal_ebt/regels/h1_trend.py`, klasse `TrendPerMaand`, met `maanden=12`.

## Varianten

Elke variant telt als poging, voor goud en voor zilver apart.

- 12 maanden: de hoofdvariant, en de regel waarmee spoor B het duel in gaat.
- 9 en 6 maanden: alleen voor de eis van een plateau. Beide komen uit dezelfde tabel van
  het artikel.

Dat zijn zes pogingen. Meer varianten komen er niet zonder nieuwe regel in het logboek.

## Wat telt als bewijs

- Het signaal dateert van 11 december 2011. De vertaling is van vandaag. Ik weet in grote
  lijnen hoe goud en zilver zich sinds 2012 hebben gedragen, ook zonder iets op te zoeken.
- 2012 tot en met 2022: ontwikkelperiode. Telt als poort, niet als schoon bewijs.
- 2023 tot en met 2026: de kluis. Eén toets, voor de hoofdvariant.
- Na het vastleggen, op papier: het enige volledig schone bewijs. Als datum geldt de dag
  waarop deze tekst op GitHub kwam te staan, als die later is dan 3 december 2026.

## Data

De bron voor de dagkoersen van goud en zilver ligt nog niet vast. De historische
tabellen van de LBMA staan sinds eind november 2025 achter een ledenportaal met
licentievoorwaarden. De keuze komt in het logboek vóór de eerste test, volgens deze
criteria:

- De prijs in euro van het product dat we handelen, of anders de spotprijs in euro op
  een vast tijdstip per dag.
- Eén bron per metaal, gekozen zonder naar resultaten te kijken.
- Het tijdstip waarop elke koers bekend was, moet vaststaan.

## Kosten

Het kostenmodel voor een ETC die pas na afwikkeling opnieuw wordt verhandeld. Voorlopig
is dat 0,1 procent spread per retourtje, de schatting uit het conceptdocument. De
lopende kosten en de wisselkosten hangen af van het product en van de valuta waarin het
noteert. Die komen, samen met de databron, in het logboek vóór de eerste test.

## Toetsing

De zes eisen uit het backtestplan, ingevuld voor deze regel. De maat is steeds het
rendement na kosten min dat van vasthouden, met dezelfde kosten voor allebei. Elke run
begint met contant geld op de eerste handelsdag van de periode, met de koersen van
daarvoor als voorgeschiedenis. Het oordeel valt per metaal.

1. Aantal trades. De regel handelt een paar keer per jaar en haalt geen 100 trades. Hij
   moet daarom ook werken op een brede groep andere grondstoffen. De lijst, de bron en
   wat daar als werken telt, komen in het logboek vóór de eerste test.
2. Vensters van drie jaar, telkens een jaar opgeschoven, over 2012 tot en met 2022. Dat
   zijn er negen, elk een eigen run. In minstens zes moet de regel beter zijn dan
   vasthouden. Een venster waarin de regel de hele tijd belegd is, eindigt gelijk en
   telt niet als gewonnen.
3. Bij dubbele kosten blijft de voorsprong over de hele ontwikkelperiode positief.
4. Plateau: ook 9 en 6 maanden geven over de hele ontwikkelperiode een positieve
   voorsprong.
5. Significant na correctie: het gemiddelde verschil per dag met vasthouden, gedeeld door
   de standaardfout, moet boven 2,39 liggen. Dat is eenzijdig 5 procent, gedeeld door
   zes pogingen.
6. De kluis: de voorsprong per jaar is positief en minstens de helft van die in de
   ontwikkelperiode.

Wie één eis mist, stopt. Niet bijschaven.

## Verwachting

Laag. Het sterke resultaat uit het artikel leunt op long en short, op 58 markten en op
schalen met hefboom. Wij hebben geen van de drie, en twee latere artikelen vinden dat er
zonder schalen weinig overblijft.

Zolang het metaal hoger staat dan 12 maanden eerder, doet de regel hetzelfde als
vasthouden. Hij kan alleen winnen door een lange daling te ontlopen, en hij verliest
elke keer dat hij te laat weer instapt.

## Weerlegging

H1 is weerlegd als de regel één van de zes eisen mist. Mijn verwachting is dat eis 2 of
eis 5 het breekpunt wordt.
