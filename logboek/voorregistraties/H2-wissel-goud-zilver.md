# H2: wisselen tussen goud en zilver op hun verhouding

Vastgelegd op 6 december 2026 (UTC), na akkoord van Mohamed en vóór de eerste test van
deze regel. De koersen van goud en zilver lagen er al, van de toets van H1; wat daardoor
al bekend was, staat onder "Wat telt als bewijs".
Aanpassen kan alleen met een nieuwe regel in het logboek, en alleen vóór de eerste test.

## Bronnen

De enige bron met een uitgeschreven regel is een praktijkbron.

- CXO Advisory, "Tactical Signals from a Gold/Silver Ratio?".
  <https://www.cxoadvisory.com/gold/tactical-signals-from-a-gold-silver-ratio/>
  De regel: "GLD/SLV:SMA12 switching (hold SLV when the GLD/SLV price ratio is above its
  12-month SMA, else GLD; monthly)". Gemeten op maandsloten van april 2006 tot en met
  november 2025. Uitkomst volgens de inleiding: "higher gross CAGR than GLD, with higher
  volatility and deeper MaxDD". Dat is vóór kosten. De cijfers staan achter een
  betaalmuur; of er buiten de steekproef is getoetst, is niet te zien.

De wetenschappelijke literatuur toetst geen regel die je zo kunt overnemen. Ze gaat over
de vraag of goud en zilver bij elkaar blijven.

- Escribano en Granger (1998), "Investigating the relationship between gold and silver
  prices", Journal of Forecasting. Maanddata van 1971 tot 1990, met een controle op 1990
  tot 1994. Zonder hulpvariabelen voor losse perioden is de band "marginal", en "the two
  markets are becoming separated". Voor zilver verdwijnt de voorspelwinst buiten de
  steekproef.
  <https://e-archivo.uc3m.es/bitstream/10016/2558/2/investigating_escribano_JF_1998_ps.pdf>
- Lucey en Tully (2005), IIIS Discussion Paper 55. Weekdata van 1978 tot 2002. Over de
  hele periode is de band "stable but weakening"; in losse vensters van een jaar is hij
  er vaak niet. <https://www.tcd.ie/triss/assets/PDFs/iiis/iiisdp55.pdf>
- Baur en Tran (2014), Empirical Economics 47, 1525-1541. Data van 1970 tot 2011. Er is
  een band en goud stuurt, maar de uitkomsten "are influenced by bubble-like episodes and
  financial crises". <https://ideas.repec.org/a/spr/empeco/v47y2014i4p1525-1541.html>
- Pierdzioch, Risse en Rohloff (2015), "Cointegration of the prices of gold and silver:
  RALS-based evidence and implications for a trading strategy", Finance Research Letters
  15, 133-137: "a cointegration link did not exist during extended periods of time". Wat
  ze over een handelsstrategie vonden, staat achter een betaalmuur.
  <https://ideas.repec.org/a/eee/finlet/v15y2015icp133-137.html>
- Wahab, Cohn en Lashgari (1994), Journal of Futures Markets 14, 709-756. Dagdata van
  1982 tot 1992. Volgens artikelen die het aanhalen: "no profitable trading strategy can
  be based on the intercommodity spread".
  <https://ideas.repec.org/a/wly/jfutmk/v14y1994i6p709-756.html>
- Schweikert (voordruk, november 2017), over maanddata van 1971 tot 2017. Een vaste
  rechte band wordt verworpen; de band hangt af van de stand van de markt.
  <https://karstenschweikert.github.io/qcoint/qcoint_20171121_preprint.pdf>
- The Silver Institute (juli 2026), "Is the Gold-Silver Ratio Relevant Today?".
  Maanddata van januari 1970 tot mei 2026. De verhouding is volgens het rapport "not a
  'random walk' but mean reverting", met een evenwicht van 59,65 en een halfwaardetijd
  van 17,3 maanden. Een rapport van een brancheorganisatie, zonder toets van een
  handelsregel.
  <https://silverinstitute.org/wp-content/uploads/2026/07/Is-the-Gold-Silver-Ratio-Relevant-Today.pdf>

Hoe gelezen: de pagina's zijn op 6 december 2026 opgehaald en samengevat door een
hulpprogramma. Van Baur en Tran en van Pierdzioch en anderen is alleen de samenvatting
gelezen. Wat hier over Wahab en anderen staat, komt uit de tweede hand. De cijfers van
het Silver Institute komen uit een samenvatting van het rapport.

## Wat de bronnen dragen en wat niet

- De richting. Staat de verhouding hoog, dan is zilver goedkoop ten opzichte van goud en
  loopt het naar verwachting in. Dat is de lezing van de praktijkbron en van het Silver
  Institute. Een halfwaardetijd van 17 maanden betekent dat het inlopen traag gaat.
- Geen vast evenwicht. De wetenschappelijke bronnen vinden dat de band komt en gaat.
  Daarom meet de regel de verhouding tegen haar eigen meeschuivende gemiddelde en niet
  tegen een vast getal. Het evenwicht van 59,65 is bovendien geschat op data tot mei
  2026, met de kluisperiode erin, en komt alleen daarom al niet in de regel.
- Geen van deze bronnen laat zien dat de regel na kosten wint van goud vasthouden.

## Onze vertaling

| De praktijkbron | Wij | Waarom |
| --- | --- | --- |
| GLD en SLV, Amerikaanse fondsen in dollar | WisdomTree Physical Gold en Physical Silver, de NAV in euro | Dezelfde producten en dezelfde bron als bij H1 |
| De verhouding van twee koersen in dollar | De verhouding van twee koersen in euro | De valuta valt weg uit een verhouding |
| Wisselen op het maandslot | Beslissen op het maandslot, uitvoeren tegen de volgende koers | Regel van de tijdmachine: nooit uitvoeren tegen de koers waarop het besluit viel |
| In één keer van het ene naar het andere | Verkopen, twee handelsdagen wachten op de afwikkeling, dan kopen | Handelen met onafgewikkelde opbrengst is op de ladder van verdedigbaarheid trede 5, zwak. Tijdens het wachten staat het geld contant |
| Vóór kosten | Alle kosten | Spread en wisselkosten bij elke koop en elke verkoop |
| De maat is GLD | De maat is goud vasthouden | Dezelfde maat |

Elke afwijking volgt uit een beperking. Geen enkele is gekozen met het oog op de uitkomst.

## De regel

Voor goud en zilver samen, als één paar:

1. Beslismoment: de laatste handelsdag van de kalendermaand, na het slot, zodra goud en
   zilver allebei een koers van die dag hebben. In code: de dag waarna de volgende
   werkdag in een nieuwe maand valt. Lukt dat niet, bijvoorbeeld door een feestdag, dan
   valt het besluit bij de eerste koers van de nieuwe maand, met voor elk metaal zijn
   laatste slot van de oude maand.
2. Signaal: de verhouding is het slot van goud gedeeld door het slot van zilver op het
   maandeinde. Het gemiddelde is dat van de verhouding op de laatste 12 maandeinden, het
   lopende meegerekend. Ontbreekt één van die maandeinden voor één van de twee metalen,
   dan is er die maand geen besluit en blijft de positie zoals ze was.
3. Besluit: is de verhouding groter dan haar gemiddelde, dan 100 procent in zilver.
   Anders 100 procent in goud. Precies gelijk telt als goud.
4. Uitvoering: op de eerstvolgende handelsdag, tegen de eerstvolgende koers van de bron,
   met kosten. Bij een wissel gaat de verkoop eerst. De koop volgt als de verkoop is
   afgewikkeld, twee handelsdagen later; tot dan staat het geld contant. Ook in hetzelfde
   metaal mag de volgende transactie pas na de afwikkeling van de vorige.
5. Geld dat contant staat, levert geen rente op.

Code: `src/halal_ebt/regels/h2_verhouding.py`, klasse `WisselOpVerhouding`, met
`maanden=12`, op het paar `goud/zilver`.

## Varianten

De regel speelt op het paar als geheel. Er is dus één oordeel, niet één per metaal.

- 12 maandeinden: de hoofdvariant, uit de praktijkbron.
- 9 en 15 maandeinden: alleen voor de eis van een plateau. De bron noemt alleen 12. De
  buren liggen er even ver onder als boven en zijn gekozen zonder dat er iets gedraaid
  had.

Dat zijn drie pogingen. Meer varianten komen er niet zonder nieuwe regel in het logboek.

De omgekeerde regel, het metaal kiezen dat het de laatste tijd beter deed, hoort hier
niet bij. Dat is een andere hypothese met een eigen voorregistratie. Wie beide kanten
tegelijk toetst, houdt altijd een winnaar over.

## Wat telt als bewijs

- De regel uit de praktijkbron is gemeten op april 2006 tot en met november 2025. Dat
  overlapt onze hele ontwikkelperiode en het grootste deel van de kluis. Dat hij daar
  vóór kosten meer opbracht dan goud, wisten we dus al voordat we iets draaiden.
- De koersen van goud en zilver over 2012 tot en met 2022 zijn al gebruikt voor de toets
  van H1, en die uitkomst ken ik: vasthouden gaf over die periode plus 32 procent voor
  goud en min 4 procent voor zilver. Een regel die een deel van de tijd in zilver zit,
  begint tegenover goud vasthouden dus met tegenwind. De regel en zijn instellingen komen
  uit de bron en zijn daar niet op aangepast.
- Ik weet in grote lijnen hoe goud en zilver zich sinds 2012 hebben gedragen, ook in de
  kluisperiode: zilver steeg in 2025 veel harder dan goud. Of dat deze regel helpt of
  hindert, weet ik niet. Hij stapt uit zilver zodra zilver is ingelopen.
- Vóór het vastleggen is op de echte koersen alleen nagegaan of de datums alle perioden
  dekken en op welke maandeinden een metaal geen koers heeft. De regel heeft er niet op
  gedraaid, en er is geen verhouding, signaal of rendement van berekend of bekeken. De
  hele toets is wel gerepeteerd, op kunstmatige koersen en op een kopie van het logboek.
- 2012 tot en met 2022: ontwikkelperiode. Telt als poort, niet als schoon bewijs.
- 2023 tot en met 2026: de kluis. Eén toets, voor de hoofdvariant. Door de punten
  hierboven is ook de kluis voor deze regel geen volledig schoon bewijs.
- Na het vastleggen, op papier: het enige volledig schone bewijs. Als datum geldt de dag
  waarop de vastgelegde tekst op GitHub kwam te staan.

## Data

Dezelfde bron en dezelfde bestanden als bij H1 (logboek, regel 13): de dagelijkse NAV
van WisdomTree Physical Gold en WisdomTree Physical Silver, omgerekend naar euro met de
referentiekoers van de ECB. De keuze komt voor H2 opnieuw in het logboek vóór de eerste
test, met de vingerafdrukken van de bestanden.

## Kosten

Hetzelfde model als bij H1 (logboek, regel 14): 0,1 procent spread per retourtje plus
0,15 procent wisselkosten per order. Dat is 0,2 procent per koop of verkoop, en dus 0,4
procent per wissel van het ene metaal naar het andere. De lopende kosten zitten al in de
NAV. Ook deze keuze komt voor H2 opnieuw in het logboek vóór de eerste test.

## Toetsing

De zes eisen uit het backtestplan, ingevuld voor deze regel. De maat is steeds het
rendement na kosten min dat van goud vasthouden, met dezelfde kosten voor allebei. Elke
run begint met contant geld op de eerste handelsdag van de periode, met de koersen van
daarvoor als voorgeschiedenis.

1. Aantal trades. De regel wisselt hooguit één keer per maand en haalt naar verwachting
   geen 100 trades: bij H1 kwam een regel die eens per maand beslist in elf jaar op 17
   en 29 orders. Hij moet daarom ook werken op een brede groep andere paren, hoeveel
   trades hij zelf ook haalt. De groepstoets van H1 past daar niet op, want die laat de
   regel op elk instrument afzonderlijk spelen. Een groepstoets voor paren wordt
   gebouwd, op kunstmatige markten geijkt en in het logboek vastgelegd, met groep, bron
   en maat, voordat ze draait. Dat gebeurt alleen als de regel de rest van de
   ontwikkeltoets haalt. Zolang er geen oordeel over eis 1 is, blijft de kluis dicht.
2. Vensters van drie jaar, telkens een jaar opgeschoven, over 2012 tot en met 2022. Dat
   zijn er negen, elk een eigen run. In minstens zes moet de regel beter zijn dan goud
   vasthouden. Van de gewonnen vensters moeten er bovendien minstens drie zijn die elkaar
   niet overlappen. Dat is de eis uit het backtestplan dat de regel in minstens drie
   losse tijdvakken standhoudt, omdat de band tussen de metalen komt en gaat.
3. Bij dubbele kosten blijft de voorsprong over de hele ontwikkelperiode positief.
4. Plateau: ook 9 en 15 maandeinden geven over de hele ontwikkelperiode een positieve
   voorsprong.
5. Significant na correctie: het gemiddelde verschil per dag met goud vasthouden, gedeeld
   door de standaardfout, moet boven 2,13 liggen. Dat is eenzijdig 5 procent, gedeeld
   door drie pogingen.
6. De kluis: de voorsprong per jaar is positief en minstens de helft van die in de
   ontwikkelperiode.

Wie één eis mist, stopt. Niet bijschaven.

## Verwachting

Laag. De wetenschappelijke bronnen vinden dat de band tussen goud en zilver komt en
gaat. Wahab en anderen vonden volgens wie hen aanhaalt geen winstgevende strategie op
het verschil. De praktijkbron meldt een hoger rendement vóór kosten, met grotere
schommelingen en diepere dalen. Wij rekenen 0,4 procent per wissel en staan bij elke
wissel twee dagen contant.

Over 2012 tot en met 2022 bleef zilver ver achter bij goud. De regel moet dat verschil
goedmaken door de goede maanden te kiezen.

## Weerlegging

H2 is weerlegd als de regel één van de zes eisen mist. Mijn verwachting is dat eis 2 het
breekpunt wordt.
