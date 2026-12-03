# C1: momentum per week op bitcoin en ether

Vastgelegd op 3 december 2026 (UTC), voordat er koersdata is opgehaald. Er is nog niets
getest.
Aanpassen kan alleen met een nieuwe regel in het logboek, en alleen vóór de eerste test.

## Bron

Liu en Tsyvinski, "Risks and Returns of Cryptocurrency", NBER Working Paper 24877,
augustus 2018. Gelezen: het werkdocument tot en met het begin van tabel 33, via
<https://www.nber.org/system/files/working_papers/w24877/w24877.pdf>.

## Wat het artikel vond

- Het weekrendement van bitcoin voorspelt de vier weken erna. Eén standaarddeviatie
  hoger weekrendement geeft 3,16, 3,66, 3,49 en 1,50 procent extra in week 1 tot en met 4
  (t = 3,73, 4,52, 4,26 en 1,72).
- In vijfden verdeeld: na de beste vijfde van de weken volgde gemiddeld 11,22 procent,
  na de slechtste vijfde 2,60 procent. Het verschil is 8,62 procentpunt in week 1 en
  11,28, 10,57 en 5,18 in week 2 tot en met 4.
- Zonder de eerste twee jaar, dus vanaf 2013, is het verschil 4,35, 7,87, 6,09 en 3,03.
  Met grenzen zonder vooruitkijken, uit alleen de eerste twee jaar, is het 4,53, 8,23,
  6,16 en 2,42. Het effect in week 1 halveert dus ruwweg, en dat komt door het weglaten
  van de vroege jaren, niet door het vooruitkijken. Het zat voor een groot deel in 2011
  en 2012.
- Meting: prijzen van CoinDesk in dollar, bitcoin van 1 januari 2011 tot en met 31 mei
  2018, weken van zondag tot zondag.
- Ether: data van 7 augustus 2015 tot en met 31 mei 2018. Momentum is volgens de auteurs
  "less significant than for Bitcoin and Ripple". Op dagbasis is het effect positief na
  1 dag en negatief na 5 dagen. Weekmomentum voor ether heb ik in het gelezen deel niet
  gevonden.
- Niet in het artikel: een handelsregel, een schema voor bijsturen en transactiekosten.

## Wat het artikel niet bewijst

In de jaren van het artikel steeg bitcoin zo hard dat ook op de slechtste weken
gemiddeld een positieve week volgde (2,60 procent). Wie toen na een slechte week
uitstapte, hield minder over dan wie bleef zitten. Pas in week 2 en 3 na een slechte
week was het gemiddelde licht negatief (min 1,23 en min 0,50 procent).

Het artikel laat dus zien dat momentum bestaat. Het laat niet zien dat in- en
uitstappen meer oplevert dan vasthouden.

## De regel

Deze regel is van ons. Hij draagt de datum van vandaag, niet die van het artikel.

Voor bitcoin en voor ether afzonderlijk, in euro:

1. Beslismoment: de weekgrens, zondag 24:00 UTC. Dat is het slot van de dagkaars van
   zondag. Is er op dat moment geen koers, dan valt het besluit bij de eerste koers
   daarna, met het laatste slot van op of vóór de grens, mits dat hooguit 24 uur oud is.
2. Signaal: het slot op de weekgrens gedeeld door het slot op de weekgrens een week
   eerder, min 1. Voor het slot van een week eerder geldt hetzelfde vangnet van 24 uur.
   Ontbreekt een van beide sloten, dan is er die week geen besluit en blijft de positie
   zoals ze was.
3. Besluit: is de uitkomst groter dan nul, dan 100 procent in de munt. Anders 0
   procent, dus alles in euro.
4. Uitvoering: tegen de opening van de eerstvolgende dagkaars, dus de eerste koers na
   het besluit, met kosten.

Code: `src/halal_ebt/regels/c1_weekmomentum.py`, klasse `WeekMomentum`, met `weken=1`.

## Waarom de grens op nul ligt

Het artikel werkt met vijfden. Een regel die alleen na de beste vijfde belegd is, zit
één week op de vijf in de markt en heeft een grens nodig die uit het verleden moet
komen. De regel met nul als grens heeft geen enkele knop en volgt dezelfde bouw als H1.
De regel met vijfden mag later meedoen, als aparte hypothese met een eigen regel in het
logboek.

## Varianten

Elke variant telt als poging, voor bitcoin en voor ether apart.

- 1 week terugkijken: de hoofdvariant, en de regel waarmee spoor B het duel in gaat.
- 2, 3 en 4 weken terugkijken: alleen voor de eis van een plateau. Het artikel vindt
  doorwerking tot en met vier weken.

Dat zijn acht pogingen.

## Wat telt als bewijs

- De bevinding dateert van augustus 2018, met data tot en met mei 2018. De regel is van
  vandaag, en ik ken het verloop van bitcoin en ether sindsdien in grote lijnen.
- 2019 tot en met 2024: ontwikkelperiode. Telt als poort, niet als schoon bewijs.
- 2025 en 2026: de kluis. Eén toets, voor de hoofdvariant.
- Na het vastleggen, op papier: het enige volledig schone bewijs. Als datum geldt de dag
  waarop deze tekst op GitHub kwam te staan, als die later is dan 3 december 2026.

## Data

Dagkaarsen in euro van Kraken, met de dag van 00:00 tot 00:00 UTC. De geschiedenis komt
uit het archief dat Kraken zelf aanbiedt, de recente dagen uit de openbare API. De
bestandsnamen en de begindatum per munt trek ik na bij het ophalen en leg ik dan vast in
het logboek. Het artikel gebruikte prijzen in dollar van een andere bron.

## Kosten

Standaard 0,3 procent per retourtje, de schatting voor limietorders uit het
conceptdocument. Een wissel precies op de weekgrens vraagt in de praktijk eerder een
marktorder, en die is duurder. De toets met dubbele kosten dekt dat af.

## Toetsing

De zes eisen uit het backtestplan, ingevuld voor deze regel. De maat is steeds het
rendement na kosten min dat van vasthouden, met dezelfde kosten voor allebei. Elke run
begint met euro's op de eerste dag van de periode, met de koersen van daarvoor als
voorgeschiedenis. Het oordeel valt per munt.

1. Minstens 100 trades in de ontwikkelperiode. Bij een wissel in ongeveer de helft van
   de weken is dat haalbaar.
2. Vensters van twee jaar, telkens een jaar opgeschoven, over 2019 tot en met 2024. Dat
   zijn er vijf, elk een eigen run. In minstens vier moet de regel beter zijn dan
   vasthouden.
3. Bij dubbele kosten blijft de voorsprong over de hele ontwikkelperiode positief.
4. Plateau: ook 2, 3 en 4 weken geven over de hele ontwikkelperiode een positieve
   voorsprong.
5. Significant na correctie: het gemiddelde verschil per dag met vasthouden, gedeeld door
   de standaardfout, moet boven 2,50 liggen. Dat is eenzijdig 5 procent, gedeeld door
   acht pogingen.
6. De kluis: de voorsprong per jaar is positief en minstens de helft van die in de
   ontwikkelperiode.

Wie één eis mist, stopt. Niet bijschaven.

## Verwachting

Laag voor bitcoin, lager voor ether. Een effect dat gepubliceerd is, slijt meestal. In
het artikel zelf is het effect vanaf 2013 al half zo groot als over de hele periode. En
de regel wisselt vaak: bij een wissel in de helft van de weken zijn dat ongeveer 13
retourtjes per jaar, dus bijna 4 procent per jaar aan kosten.

Waar de regel wel iets kan toevoegen: lange dalingen, zoals in 2022. Daar zit hij een
groot deel van de tijd in euro.

Voor ether is deze regel een gok op gelijkenis met bitcoin. Het artikel geeft er geen
weekcijfers voor.

## Weerlegging

C1 is weerlegd als de regel één van de zes eisen mist. Mijn verwachting is dat eis 3,
dubbele kosten, het breekpunt wordt.
