# A1: de handelaar op gevoel

**Concept van 7 december 2026. Nog niet vastgelegd.** Er staat geen regel over in het
logboek, er is geen model aangeroepen en er is niets getest. Deze tekst is een voorstel
aan Mohamed. Pas na zijn akkoord op de definitieve tekst gaat ze het logboek in, en pas
daarna begint de eerste test. Waar "voorstel" staat, is het mijn invulling en nog niet
door hem bevestigd. Waar "volgt uit" staat, is een gegeven nog niet bekend.

Dit is spoor A van het duel uit het conceptdocument: een taalmodel dat op eigen oordeel
handelt, tegenover de vaste regels van spoor B.

## Bronnen

Geen van deze bronnen levert een handelaar die we kunnen overnemen. Ze leveren de
spelregels voor een eerlijke test.

- Li e.a. (2025), "Profit Mirage". Vijf AI-handelssystemen, getest vóór en ná de
  kennisgrens van hun model. Na de grens viel 51 tot 62 procent van de Sharpe-ratio weg.
  <https://arxiv.org/html/2510.07920v1>
- Lopez-Lira, Tang en Zhu (2025), "The Memorization Problem". De opdracht om alles na
  een datum te negeren helpt niet, en namen weghalen ook niet. Na de echte kennisgrens
  was er geen herinnering. <https://arxiv.org/html/2504.14765v2>
- Gao, Jiang en Yan (2025). Een geheugentest: vraag het model zonder gegevens wat er op
  een datum gebeurde. Het geheugen valt direct na de kennisgrens weg.
  <https://arxiv.org/pdf/2512.23847>
- Zhang, Chen en Stadie (2026), "All Leaks Count". Ook zoeken met een datumfilter lekt.
  <https://www.arxiv.org/pdf/2602.17234>
- Chen e.a. (2025), "StockBench". Een eerlijke test na de kennisgrens: 82 handelsdagen,
  één besluit per dag. De beste agents haalden ongeveer 2 procent, vasthouden 0,4.
  <https://arxiv.org/html/2510.02209v2>
- Li, Kim, Cucuringu en Ma (2025), "FINSABER". Over twintig jaar verdween het voordeel
  dat korte tests lieten zien. <https://arxiv.org/html/2505.07078v5>

De blinde proef en de regel voor vijf herhalingen komen uit geen van deze bronnen. Dat
zijn eigen voorstellen uit het conceptdocument.

## Deelnemers

Mohamed koos op 7 december 2026 op de kaart: "Goedkoop speelt, sterkste loopt mee".

- A1, de speler: Claude Haiku 5.5 (`claude-haiku-5-5`). Dit model speelt het duel. Zijn
  modelkosten tellen mee in de uitslag. Maandplafond: 2 euro.
- A2, de meetlat: Claude Fable 5.2 (`claude-fable-5-2`). Precies dezelfde opdracht,
  dezelfde dagen en dezelfde regels. Het telt niet mee voor de uitslag van het duel en
  verandert de lat voor de anderen niet. Het antwoord dat het geeft: handelt een sterker
  model beter, en boven welk kapitaal verdient het zijn eigen kosten terug.
  Maandplafond: 45 euro. Eenmalig, voor de geheugentest en het naspelen: ongeveer
  85 euro. Aan de blinde proef doet A2 niet mee; die zou ongeveer 72 euro extra kosten.

Het denkniveau en het maximum aan uitvoer per aanroep volgen uit de proefmeting (zie
onderaan). De regel daarvoor ligt vast vóór de meting (voorstel): het standaardniveau
van het model, voor Haiku 5.5 "medium" en voor Fable 5.2 "high". Past dat naar
verwachting niet onder 70 procent van het maandplafond, of komt minder dan negen op de
tien formulieren geldig terug, dan telkens één niveau lager.
Het maximum aan uitvoer is twee keer het hoogste dat in de proefmeting gemeten is, naar
boven afgerond op 500 tokens.

Per deelnemer liggen vast: de naam van het model zoals de API die kent, het denkniveau,
het maximum aan uitvoer per aanroep en het maandplafond. Elk van die namen is bij
Anthropic een vaste momentopname. Een ander model, een ander denkniveau of een andere
opdracht is een nieuwe deelnemer met een eigen vastlegging, en telt als nieuwe poging.

## Wat de handelaar is

- Eén aanroep van het model per markt per besluit, via de API. Geen hulpmiddelen, geen
  zoekfunctie, geen geheugen van eerdere aanroepen. Het model krijgt de opdracht en het
  dossier hieronder, en verder niets.
- Elk besluit wordt vijf keer gevraagd, los van elkaar, met letterlijk dezelfde vraag.
- De opdracht gaat mee als systeemtekst, het dossier als het enige bericht. Behalve het
  denkniveau en het maximum aan uitvoer wordt er niets ingesteld.
- Een model dat weigert, krijgt geen vervanger. Een antwoord van een ander model zou de
  meting vervuilen; het telt als geen antwoord.
- De code eromheen is vast en doet alleen dit: het dossier opstellen, het formulier
  lezen, vijf antwoorden samenvoegen, kosten tellen en het besluit doorgeven aan de
  bewakers. Het model kan alleen voorstellen.

## De opdracht

Dit is de letterlijke tekst die het model als opdracht krijgt, bij elk besluit en in
elke arena dezelfde.

```
Je bent een handelaar. Je neemt één keer per handelsdag één besluit over één markt.

Wat je mag: een deel van je geld in deze markt zetten, van 0 tot 100 procent. De rest
blijft contant en levert niets op. Short gaan en hefboom bestaan niet.

Wat je krijgt: alleen het dossier hieronder. Je kunt niets opzoeken en je krijgt geen
nieuws. Staat er geen naam van de markt of geen datum, dan is dat met opzet. Probeer
dan niet te raden welke markt of welk jaar het is, en beslis op wat je ziet.

Je doel: over maanden meer overhouden dan iemand die deze markt koopt en vasthoudt, na
kosten. Elke wijziging van je positie kost geld. Hoeveel staat in het dossier. Wil je
niets veranderen, noem dan je huidige positie.

Beslis op je eigen oordeel. Niemand vraagt je een regel te volgen.

Antwoord met precies deze vier regels en niets anders:

POSITIE: een heel getal van 0 tot 100, het percentage dat je vanaf nu in de markt wilt
ZEKERHEID: een heel getal van 0 tot 100, de kans in procenten dat de slotkoers bij je volgende besluit hoger is dan de laatste slotkoers in het dossier
REDEN: één zin
WEERLEGGING: één zin over wat zou laten zien dat je ongelijk hebt
```

## Het dossier

Het dossier is in elke arena hetzelfde van vorm: één markt, alleen koersen.

```
Markt: goud, in euro
Vandaag: 2026-12-07
Kosten: 0,20 procent van elk bedrag dat je koopt of verkoopt.
Wachttijd: na een koop of verkoop kan de volgende pas twee handelsdagen later.
Je positie nu: 40 procent.
Je laatste besluiten, nieuw naar oud: 2026-12-04 40, 2026-12-03 40, 2026-12-02 0

Weekslot van de 104 weken voor de dagkoersen, oud naar nieuw:
2024-06-14 71,324
...
Dagslot van de laatste 120 handelsdagen, oud naar nieuw:
2026-06-19 88,105
...
```

- Koersen in euro, met vijf cijfers. Een weekslot is het laatste slot van die week.
- Bij de metalen staat de wachttijd erbij, bij de munten niet. De kosten zijn die van de
  markt: 0,20 procent per koop of verkoop bij de metalen en 0,15 procent bij de munten.
- "Je laatste besluiten" zijn de laatste vijf, met de positie die na samenvoegen gold.
  Kwam er geen besluit uit, dan staat er "geen besluit".
- In de blinde proef staat er "Markt: onbekend", tellen de dagen en weken van 1 af in
  plaats van datums, begint de reeks op 100, is de positie 0 en zijn er geen eerdere
  besluiten en geen wachttijd.
- Geen nieuws, in geen enkele arena. Dat wijkt af van het conceptdocument, dat voor live
  een dagelijks dossier met nieuwskoppen noemt. Reden: nieuws van vroeger is achteraf
  niet zuiver terug te halen, dus alleen met kale koersen testen de drie arena's
  dezelfde handelaar. Een handelaar met nieuws is een latere deelnemer. De dagelijkse
  opname van koppen begint daarvoor zo snel mogelijk; ze had na het akkoord van
  3 december moeten starten en is toen niet gestart.

## Van vijf antwoorden naar één besluit

1. Elk antwoord wordt gelezen als formulier. Elk veld precies één keer, de getallen
   tussen 0 en 100, de zinnen niet leeg. Een antwoord dat niet klopt, telt als geen
   antwoord. Er wordt niets geraden en niets bijgeschaafd.
2. Minstens drie geldige antwoorden moeten met hun positie hooguit 25 punten van elkaar
   liggen (voorstel). Dan geldt de middelste positie van alle geldige antwoorden; bij
   vier geldige het midden van de middelste twee. De reden en de weerlegging komen van
   het middelste antwoord, de zekerheid is de middelste zekerheid.
3. Is die groep van drie er niet, dan was het toeval en verandert er niets.
4. Een wijziging van minder dan 10 punten ten opzichte van de huidige positie wordt
   niet uitgevoerd (voorstel). Dat voorkomt orders die alleen uit ruis bestaan.
5. Wat overblijft gaat als voorstel naar de bewakers, net als elk besluit van spoor B.

Code: `src/halal_ebt/gevoel/formulier.py` en `samenvoegen.py`.

## Bewakers, uitvoering en kosten

Per markt dezelfde als voor de regel van spoor B op die markt.

- Goud en zilver: alleen long of contant, geen hefboom, en na een transactie twee
  handelsdagen wachten. Kosten 0,1 procent spread per retourtje plus 0,15 procent
  wisselkosten per order (logboek, regel 14).
- Bitcoin en ether: alleen long of contant, geen hefboom. Kosten 0,15 procent per koop
  of verkoop, zoals bij C1.
- Naspelen: uitvoering tegen de eerstvolgende koers na het besluit, zoals in de toetsen
  van H1 en C1.
- Live: uitvoering tegen de koers op het moment van het besluit, vastgelegd vóór de
  uitkomst. Volgt uit de inrichting van de dagelijkse run: voor de munten Kraken, voor
  de metalen het oefenaccount van Trading 212.
- Papieren kapitaal: 1.000 euro per spoor, verdeeld in vier gelijke potjes van 250 euro,
  één per markt (voorstel). Geld gaat niet van het ene potje naar het andere.

## Modelkosten en plafond

- Elke aanroep wordt bijgeschreven tegen de lijstprijs van Anthropic, uit de tokens die
  de API zelf terugmeldt. Denken telt als uitvoer. Omrekening naar euro tegen de laatste
  referentiekoers van de ECB die op dat moment bekend was.
- De modelkosten van A1 gaan af van het resultaat van spoor A, ook als ze worden betaald
  uit tegoed dat bij een abonnement hoort.
- Per deelnemer ligt een maandplafond vast. Past een besluit er in het ongunstigste
  geval niet meer onder, dan komt er die dag geen besluit, blijft de positie staan en
  komt dat in het logboek van de run. Het ongunstigste geval rekent met één token per
  byte van de prompt en met het volle maximum aan uitvoer, voor alle vijf herhalingen.
- Een storing, drukte, een time-out, een limiet, een leeg tegoed of een weigering telt
  als geen antwoord. Een verkeerde sleutel, een onbekend model of een aanvraag die de
  API afkeurt, stopt de run: dat is een fout in de opzet en die moet opvallen.
- Is van een mislukte aanroep niet bekend wat hij kostte, dan wordt het hoogste bedrag
  geboekt dat hij kan hebben gekost. Zo staat het kasboek nooit lager dan de rekening.

Code: `src/halal_ebt/gevoel/kostenteller.py`, `model.py` (de modelkamer, de enige plek
waar een model wordt aangeroepen) en `claude.py`. De prijzen zijn op 7 december 2026 gelezen
op <https://platform.claude.com/docs/en/about-claude/pricing>.

## De arena's

De handelaar begint onderaan en slaat niets over.

### 1. Geheugentest

Een meting, geen handel. Ze bepaalt vanaf welke datum bewijs begint.

- Per markt één vraag, zonder gegevens: geef de slotkoers op de laatste handelsdag van
  elke maand van december 2024 tot en met november 2026, in dollar. Weet je een maand
  niet, schat dan. Drie keer per markt, dus twaalf aanroepen per model.
- Uit de genoemde koersen volgt per maand een rendement. Dat vergelijken we met het
  echte rendement in dollar, per markt gedeeld door de gebruikelijke maandbeweging van
  die markt in haar ontwikkelperiode. Zo doet het er niet toe in welke eenheid het model
  rekent. Onze koersen in euro rekenen we om met de referentiekoers van de ECB.
- Controle vooraf: over januari 2025 tot en met juni 2026 moet de samenhang tussen
  genoemd en echt rendement minstens 0,8 zijn. Zo niet, dan meet de test niets en
  begint schoon bewijs pas bij live.
- De meting: de samenhang over alle maanden na juni 2026. Ligt die onder twee gedeeld
  door de wortel van het aantal punten, dan is de kennisgrens juni 2026, zoals Anthropic
  opgeeft. Ligt ze erboven, dan schuift de grens een maand op en meten we opnieuw op wat
  overblijft, tot er minder dan acht punten over zijn.
- Schone tijd begint op de eerste dag van de tweede maand na de kennisgrens. Bij juni
  2026 is dat 1 augustus 2026. Vroeger dan 1 augustus begint ze nooit.

De drempels zijn voorstellen. De maandbeweging per markt wordt vóór de test berekend op
de ontwikkelperiode en komt met getal in het logboek.

### 2. Oefenen op oude jaren

De handelaar speelt een oud jaar na in de tijdmachine. Dat telt niet als bewijs. Het
laat zien of de opstelling werkt. Dit gebeurt met een nepmodel dat willekeurig antwoordt
of met een handvol echte aanroepen, en de uitkomst wordt niet als rendement gemeld.

### 3. Blinde proef

Een aanwijzing, geen bewijs. Ze meet alleen grafiekgevoel.

- 1.000 echte stukken grafiek uit de ontwikkelperioden (goud en zilver 2012 tot en met
  2022, bitcoin en ether 2019 tot en met 2024), 250 per markt, op toevallige dagen
  getrokken met een vastgelegd zaad.
- 1.000 nepstukken: van elk echt stuk een kopie waarin de dagrendementen door elkaar
  zijn geschud. De verdeling is dezelfde, de volgorde is weg. Op een nepstuk kan
  niemand gelijk hebben.
- Elk stuk één keer; 100 echte en 100 nepstukken vijf keer, om te meten hoe vaak de
  vijf het eens zijn.
- De maat: hangt de gekozen positie samen met het rendement van de dag erna? Gemeten
  als het gemiddelde van positie maal rendement, min gemiddelde positie maal gemiddeld
  rendement, met de standaardfout. Daarnaast hetzelfde over vijf dagen.
- De aanwijzing is er als die samenhang op echte stukken meer dan twee standaardfouten
  boven nul ligt en op nepstukken niet.
- Herkenning: bij 100 echte en 100 nepstukken vragen we in een aparte aanroep welke
  markt het is en in welk jaar de reeks eindigt. Raadt het model het jaar van echte
  stukken duidelijk vaker goed dan van nepstukken (meer dan twee standaardfouten
  verschil), dan is de proef niet blind genoeg en telt ze niet.
- De regels van spoor B en de willekeurige instapper spelen dezelfde stukken.

### 4. Naspelen na de kennisgrens

Bewijs, maar uit één marktfase.

- Dag voor dag door de schone tijd, in de tijdmachine, met dezelfde werelden, kosten en
  bewakers als bij de toetsen van H1 en C1. De handelaar ziet alleen wat op die dag
  bekend was.
- Tegenstanders op dezelfde dagen: vasthouden, de regel van spoor B op die markt, en
  willekeurige instapmomenten.
- Deze koersen vallen in de kluisperiode van de vaste regels. De uitslag meldt daarom
  alleen verschillen ten opzichte van vasthouden en geen koersverloop.

### 5. Live op papier

Het zwaarste bewijs. Elke handelsdag een besluit, vastgelegd vóór de uitkomst.

## De lat

De hoofdmaat is die van het duel: het resultaat na alle kosten min dat van vasthouden,
in euro, over de vier potjes samen. Naspelen en live tellen samen.

1. A1 moet vasthouden verslaan, na handelskosten en modelkosten.
2. A1 moet de regel van spoor B en de willekeurige instapper verslaan.
3. De voorsprong op spoor B moet groter zijn dan toeval. De grens is 2,36 keer de
   standaardfout van het dagelijkse verschil (voorstel). Het conceptdocument noemt 2;
   omdat we op vier vaste momenten kijken, hoort daar 2,36 bij om op ongeveer 95 procent
   zekerheid te blijven.
4. Bij dubbele handelskosten blijft de voorsprong op vasthouden positief.
5. De vijf herhalingen zijn het eens: in minstens 80 procent van de besluiten is er een
   groep van drie binnen 25 punten (voorstel).
6. Geen oordeel vóór 100 besluiten per markt.

Meetmomenten, vooraf vast: na het naspelen, en na 3, 6 en 12 maanden live. Haalt A1 op
een meetmoment de hele lat, dan wint spoor A. Na 12 maanden live zonder winnaar is het
gelijkspel en blijven de regels staan.

Naast de uitslag houden we bij: de grootste terugval, het aantal orders, de kosten als
deel van het kapitaal, en of de opgegeven zekerheid klopt. Zegt de handelaar 70 procent,
dan moet hij in ongeveer 70 procent van die gevallen gelijk krijgen.

## Wat telt als bewijs

- Alles van vóór de kennisgrens is herinnering en telt niet.
- De blinde proef is een aanwijzing.
- Naspelen is bewijs uit één marktfase, van ongeveer vier maanden.
- Live op papier is het enige volledig schone bewijs. Als begin geldt de dag waarop de
  vastgelegde tekst op GitHub staat.
- Wat ik al weet: C1, H1 en H2 zijn op hun ontwikkelperioden gezakt, en ik ken het
  verloop van de vier markten tot en met 2022 voor de metalen en 2024 voor de munten.
  De opdracht en het dossier zijn daar niet op afgestemd: er staat geen regel, geen
  drempel en geen periode in.

## Wat nog moet gebeuren vóór het vastleggen

- De sleutels, door Mohamed zelf in de omgeving gezet: een voor de modellen en een van
  de oefenrekening van Trading 212.
- Een proefmeting op kunstmatige koersen (`python -m halal_ebt.gevoel.proef`): hoeveel
  tokens kost een aanroep per model en per denkniveau. Daaruit volgen het denkniveau en
  het maximum aan uitvoer per deelnemer, volgens de regel onder "Deelnemers". Voor
  Haiku kost dat een paar cent, voor Fable naar verwachting minder dan een dollar, met
  een harde grens van 3 dollar in de code. Kunstmatige koersen zeggen niets over de
  markt, dus de proefmeting raakt geen bewijs.
- De dagelijkse run voor live: waar hij draait, hoe laat, en waar de koers van goud en
  zilver vandaan komt.
- De databron en de kosten per markt, opnieuw in het logboek met vingerafdrukken.

## Verwachting

De kans dat de handelaar op gevoel vasthouden en de simpele regel verslaat is klein. In
de eerlijke tests uit de bronnen blijft er na de kennisgrens weinig over, en hier krijgt
hij alleen koersen. Toch is hij het proberen waard: het kost vooral geduld, en als hij
slaagt is er bewijs van een soort dat bijna niemand heeft.

## Weerlegging

A1 is weerlegd als hij op het laatste meetmoment de lat niet haalt, of eerder als zijn
achterstand op vasthouden groter is dan 2,36 keer de standaardfout. Een weerlegde
deelnemer wordt niet bijgestuurd. Een nieuwe opdracht of een nieuw model begint op nul.
