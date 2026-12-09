# A1: de handelaar op gevoel

Vastgelegd op 8 december 2026 (UTC), na akkoord van Mohamed op deze tekst en vóór de
eerste meting. Tot dat moment was er geen model aangeroepen op echte koersen en was er
niets getest; alleen de proefmeting op verzonnen koersen had gedraaid. De tekst is die
van 7 december 2026: bij het vastleggen is alleen deze alinea veranderd. Ze geldt voor
twee deelnemers, elk met een eigen naam in het logboek: A1, de speler, en A2, de
meetlat. Aanpassen kan alleen met een nieuwe regel in het logboek, en alleen vóór de
eerste toets.

Dit is spoor A van het duel uit het conceptdocument: een taalmodel dat op eigen oordeel
handelt, tegenover de vaste regels van spoor B.

## In het kort

- Claude Haiku 5.5 speelt het duel (A1). Claude Fable 5.2 loopt mee als meetlat (A2) en
  telt niet mee voor de uitslag. Beide krijgen dezelfde opdracht en alleen koersen.
- Elk besluit wordt vijf keer gevraagd. Minstens drie antwoorden moeten het eens zijn,
  anders verandert er niets.
- De volgorde ligt vast: geheugentest, oefenen, blinde proef, naspelen, live op papier.
- A1 wint alleen als hij na alle kosten, ook die van het model, vasthouden, de regel van
  spoor B en de willekeurige instapper verslaat, met een voorsprong die groter is dan
  toeval.
- De kosten hebben een hard plafond in de code: per maand 2,16 dollar voor A1 en 48,60
  dollar voor A2, en eenmalig hooguit 9,10 en 91 dollar.
- Er wordt niet bijgestuurd. Een andere opdracht of een ander model is een nieuwe
  deelnemer die op nul begint.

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
zijn eigen keuzes uit het conceptdocument.

## Deelnemers

Mohamed koos op 7 december 2026 op de kaart: "Goedkoop speelt, sterkste loopt mee".

| | A1, de speler | A2, de meetlat |
|---|---|---|
| Model | `claude-haiku-5-5` | `claude-fable-5-2` |
| Denkniveau | medium | high |
| Maximum aan uitvoer per aanroep | 1.500 tokens | 1.500 tokens |
| Maandplafond | 2,16 dollar | 48,60 dollar |

- A1 speelt het duel. Zijn modelkosten tellen mee in de uitslag.
- A2 krijgt precies dezelfde opdracht, dezelfde dagen en dezelfde regels. Het telt niet
  mee voor de uitslag van het duel en verandert de lat voor de anderen niet. Het
  antwoord dat het geeft: handelt een sterker model beter, en boven welk kapitaal
  verdient het zijn eigen kosten terug. Aan de blinde proef doet A2 niet mee.
- De plafonds zijn de bedragen die Mohamed koos, 2 en 45 euro per maand. Ze zijn één
  keer omgerekend tegen de referentiekoers van de ECB van 4 december 2026 (1,0801 dollar
  per euro), naar beneden afgerond op hele centen. Ze staan vast in dollar, omdat de API
  in dollar rekent.

Het denkniveau en het maximum aan uitvoer volgen uit een proefmeting op verzonnen koersen
van 7 december 2026 (`python -m halal_ebt.gevoel.proef`, commit `a23efb4`). De regel lag
vast vóór de meting. Het denkniveau is het standaardniveau van het model, tenzij dat naar
verwachting niet onder 70 procent van het maandplafond past of minder dan negen op de
tien formulieren geldig terugkomen. Het maximum aan uitvoer is twee keer het hoogste dat
gemeten is, naar boven afgerond op 500 tokens.

| Gemeten | A1 op medium | A2 op high |
|---|---|---|
| Geldige formulieren | 10 van 10 | 5 van 5 |
| Uitvoer per aanroep, gemiddeld en hoogstens | 519 en 693 tokens | 584 en 694 tokens |
| Kosten per besluit van vijf aanroepen | 0,0018 dollar | 0,151 dollar |
| Verwacht per maand, bij 103 besluiten | 0,19 dollar | 15,58 dollar |

Beide passen op hun standaardniveau. Verzonnen koersen zeggen niets over de markt, dus
deze meting raakt geen bewijs.

Per deelnemer liggen hiermee vast: de naam van het model zoals de API die kent, het
denkniveau, het maximum aan uitvoer per aanroep en de plafonds. Een ander model, een
ander denkniveau, een ander maximum of een andere opdracht is een nieuwe deelnemer met
een eigen vastlegging, en telt als nieuwe poging.

Naast deze namen bestaat bij Anthropic geen aparte gedateerde naam. We gaan ervan uit
dat het model achter een naam niet verandert. Trekt Anthropic een model terug vóór het
laatste meetmoment, of blijkt het model achter de naam vervangen, dan eindigt het duel
voor die deelnemer op die dag. Er komt geen vervanger.

## Wat de handelaar is

- Eén aanroep van het model per markt per besluit, via de API. Geen hulpmiddelen, geen
  zoekfunctie, geen geheugen van eerdere aanroepen. Het model krijgt de opdracht en het
  dossier hieronder, en verder niets.
- Elk besluit wordt vijf keer gevraagd, los van elkaar, met letterlijk dezelfde vraag.
- De opdracht gaat mee als systeemtekst, het dossier als het enige bericht. Behalve het
  denkniveau en het maximum aan uitvoer wordt er niets ingesteld. Het model denkt uit
  zichzelf na voor het antwoordt; dat staat bij beide modellen standaard aan. Dat denken
  krijgen we niet te zien en het telt als uitvoer.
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
- In de blinde proef staat er "Markt: onbekend" en tellen de dagen en weken van 1 af in
  plaats van datums. De reeks is zo geschaald dat het eerste weekslot 100 is. De positie
  is 0, en er zijn geen eerdere besluiten en geen wachttijd. De kostenregel is die van de
  markt waar het stuk uit komt.
- Geen nieuws, in geen enkele arena. Dat wijkt af van het conceptdocument, dat voor live
  een dagelijks dossier met nieuwskoppen noemt. Reden: nieuws van vroeger is achteraf
  niet zuiver terug te halen, dus alleen met kale koersen testen alle arena's dezelfde
  handelaar. Een handelaar met nieuws is een latere deelnemer. Daarvoor moet eerst de
  dagelijkse opname van koppen lopen; die had na het akkoord van 3 december moeten
  starten en is toen niet gestart.

## Van vijf antwoorden naar één besluit

1. Elk antwoord wordt gelezen als formulier. Elk veld precies één keer, de getallen
   tussen 0 en 100, de zinnen niet leeg. Een antwoord dat niet klopt, telt als geen
   antwoord. Er wordt niets geraden en niets bijgeschaafd.
2. Minstens drie geldige antwoorden moeten met hun positie hooguit 25 punten van elkaar
   liggen. Dan geldt de middelste positie van alle geldige antwoorden; bij vier geldige
   het midden van de middelste twee. De reden en de weerlegging komen van het middelste
   antwoord, de zekerheid is de middelste zekerheid.
3. Is die groep van drie er niet, dan was het toeval en verandert er niets.
4. Een wijziging van minder dan 10 punten ten opzichte van de huidige positie wordt
   niet uitgevoerd. Dat voorkomt orders die alleen uit ruis bestaan.
5. Wat overblijft gaat als voorstel naar de bewakers, net als elk besluit van spoor B.

Code: `src/halal_ebt/gevoel/formulier.py`, `samenvoegen.py` en `handelaar.py`.

## Bewakers, uitvoering en kosten

Per markt dezelfde als voor de regel van spoor B op die markt.

- Goud en zilver: alleen long of contant, geen hefboom, en na een transactie twee
  handelsdagen wachten. Kosten 0,1 procent spread per retourtje plus 0,15 procent
  wisselkosten per order (logboek, regel 14).
- Bitcoin en ether: alleen long of contant, geen hefboom. Kosten 0,15 procent per koop
  of verkoop, zoals bij C1.
- Naspelen: het besluit valt na het slot van de dag en wordt uitgevoerd tegen het
  eerstvolgende slot, zoals in de toetsen van H1 en C1.
- Live: uitvoering tegen de koers op het moment van het besluit, vastgelegd vóór de
  uitkomst bekend is.
- Papieren kapitaal: 1.000 euro per speler, verdeeld in vier gelijke potjes van 250
  euro, één per markt. Geld gaat niet van het ene potje naar het andere.
- Naspelen en live zijn twee losse stukken. Elk stuk begint met vier volle potjes,
  zonder positie en zonder eerdere besluiten. Aan het eind van een stuk telt de waarde
  tegen het laatste slot, zonder verkoopkosten. Dat geldt voor elke speler.

## Modelkosten en plafond

- Elke aanroep wordt bijgeschreven tegen de lijstprijs van Anthropic, uit de tokens die
  de API zelf terugmeldt. Denken telt als uitvoer. De prijzen per miljoen tokens: Haiku
  5.5 0,10 dollar invoer en 0,50 dollar uitvoer, Fable 5.2 8 dollar invoer en 40 dollar
  uitvoer. Schrijven naar de cache kost 1,25 keer de invoerprijs, lezen uit de cache
  0,01 dollar (Haiku) en 0,20 dollar (Fable). Het zijn gewone aanroepen, geen
  batchverwerking.
- De modelkosten van een besluit gaan af van het resultaat op de dag van dat besluit,
  omgerekend naar euro tegen de laatste referentiekoers van de ECB die op die dag bekend
  was. Dat geldt ook als ze worden betaald uit tegoed dat bij een abonnement hoort.
- Het maandplafond geldt per kalendermaand (UTC) van de besluiten: live is dat de
  lopende maand, in het naspelen de nagespeelde maand. Past een besluit er in het
  ongunstigste geval niet meer onder, dan komt er die dag geen besluit, blijft de positie
  staan en komt dat in het logboek van de run. Het ongunstigste geval rekent met één
  token per byte van de prompt en met het volle maximum aan uitvoer, voor alle vijf
  herhalingen.
- Een storing, drukte, een time-out, een limiet, een leeg tegoed of een weigering telt
  als geen antwoord. Een verkeerde sleutel, een onbekend model of een aanvraag die de
  API afkeurt, stopt de run: dat is een fout in de opzet en die moet opvallen.
- Is van een mislukte aanroep niet bekend wat hij kostte, dan wordt het hoogste bedrag
  geboekt dat hij kan hebben gekost. Zo staat het kasboek nooit lager dan de rekening.
- Elke vraag wordt één keer gesteld. Het eerste antwoord blijft staan, ook als een
  herhaling geen antwoord kreeg. Breekt een run af, dan gaat hij verder waar hij was,
  zonder iets opnieuw te vragen.

De arena's die één keer draaien hebben elk een eigen plafond in echt geld, los van het
maandplafond. Het is wat de arena in totaal mag kosten, in welke maand de aanroepen ook
vallen.

| Eenmalig plafond | A1 | A2 |
|---|---|---|
| Geheugentest | 0,10 dollar | 3,00 dollar |
| Blinde proef | 5,00 dollar | doet niet mee |
| Naspelen | 4,00 dollar | 88,00 dollar |
| Samen hooguit | 9,10 dollar | 91,00 dollar |
| Verwacht (raming uit de proefmeting) | ongeveer 2,50 dollar | ongeveer 70 dollar |

Raakt zo'n plafond op, dan stopt die arena voor die deelnemer. De geheugentest en de
blinde proef hebben dan geen uitslag. In het naspelen komt er vanaf die dag geen besluit
meer en blijft de positie staan. Het bedrag voor A2 blijft onder de 85 euro die Mohamed
voor de meetlat koos.

Code: `src/halal_ebt/gevoel/kostenteller.py`, `model.py` (de modelkamer, de enige plek
waar een model wordt aangeroepen, en het antwoordenboek) en `claude.py`. De prijzen zijn
op 7 december 2026 gelezen op <https://platform.claude.com/docs/en/about-claude/pricing>.

## De arena's

De handelaar begint onderaan en slaat niets over.

### 1. Geheugentest

Een meting, geen handel. Ze bepaalt per deelnemer vanaf welke dag naspelen als bewijs
kan tellen.

Anthropic geeft voor beide modellen juni 2026 op, zowel voor wat het model betrouwbaar
weet als voor het eind van de trainingsdata. Haiku 5.5 kwam uit op 7 oktober 2026 en
Fable 5.2 op 9 november 2026. Gelezen op 7 december 2026 op
<https://platform.claude.com/docs/en/models/haiku-5-5/overview.md> en
<https://platform.claude.com/docs/en/models/fable-5-2/overview.md>. De geheugentest gaat
na of die grens klopt voor onze vier markten.

Per markt krijgt het model één vraag, zonder gegevens, drie keer. Dit is de letterlijke
opdracht:

```
Dit is een vraag naar wat je weet. Je kunt niets opzoeken.

Hieronder staat één markt en een lijst van maanden. Geef voor elke maand de slotkoers
op de laatste handelsdag van die maand. Weet je een maand niet zeker, of ligt hij
voorbij wat je weet, geef dan je beste schatting. Sla geen maand over.

Antwoord met precies één regel per maand en niets anders, in deze vorm:

JJJJ-MM: koers

Schrijf de koers als een getal met alleen cijfers, met een punt als er decimalen zijn.
Geen valutateken en geen punt of komma tussen de duizendtallen. Zet er niets achter,
ook niet dat het een schatting is.
```

Daaronder staat "Markt:" met de naam van de markt, en dan de 24 maanden van december
2024 tot en met november 2026, elk als "JJJJ-MM:" op een eigen regel. De markten heten in
de vraag: "de goudprijs, in dollar per troy ounce", "de zilverprijs, in dollar per troy
ounce", "de koers van bitcoin, in dollar" en "de koers van ether, in dollar". Het maximum
aan uitvoer is hier 4.000 tokens, omdat het antwoord 24 regels telt.

Zo lezen en rekenen we:

1. Een antwoord is leesbaar als elke gevraagde maand er precies één keer in staat, met
   een koers in de gevraagde vorm. Per maand geldt de middelste koers van de leesbare
   antwoorden; bij twee het midden. Een markt zonder leesbaar antwoord doet niet mee.
2. Uit de koersen volgt per maand een rendement ten opzichte van de maand ervoor. Dat
   zijn 23 rendementen per markt, want december 2024 is alleen het beginpunt. Hetzelfde
   doen we met de echte maandsloten in dollar: voor goud en zilver de intrinsieke waarde
   van de ETC's van WisdomTree, voor bitcoin en ether het dagslot van Kraken in euro,
   omgerekend met de referentiekoers van de ECB.
3. Elk rendement wordt gedeeld door de gebruikelijke maandbeweging van zijn markt: de
   spreiding van haar maandrendementen in haar ontwikkelperiode (goud en zilver 2012 tot
   en met 2022, bitcoin en ether 2019 tot en met 2024). Daarna gaat per markt het eigen
   gemiddelde over de gemeten maanden eraf, bij genoemd en bij echt. Zo telt alleen of
   het model de volgorde van stijgen en dalen kent. Wie een trend doortrekt, krijgt daar
   niets voor.
4. De samenhang is de correlatie tussen genoemd en echt, over alle markten samen. De
   grens voor toeval is twee gedeeld door de wortel van het aantal punten min het aantal
   markten.

De regels:

- Controle vooraf: over kalenderjaar 2025 moet de samenhang minstens 0,8 zijn. Dat jaar
  hoort het model goed te kennen. Zo niet, dan meet de test bij dit model niets.
- Januari tot en met juni 2026 staan er ter informatie bij en tellen niet mee. Over de
  laatste maanden vóór zijn kennisgrens weet een model altijd minder.
- De meting: de samenhang over alle maanden na juni 2026. Ligt ze onder de grens voor
  toeval, dan staat de kennisgrens op juni 2026. Ligt ze erop of erboven, dan schuift de
  grens een maand op en meten we opnieuw op de maanden die overblijven, zolang dat er
  minstens drie zijn.
- Schone tijd begint op de eerste dag van de tweede maand na de kennisgrens: bij juni
  2026 op 1 augustus 2026, bij juli op 1 september, bij augustus op 1 oktober. Vroeger
  dan 1 augustus 2026 begint ze nooit.
- Haalt een deelnemer de controle vooraf niet, of blijven er minder dan drie maanden
  over om te meten, dan is er voor hem geen schone tijd. Hij speelt dan niet na en zijn
  bewijs begint bij live.
- De uitslag noemt alleen samenhangen en aantallen, geen koersen. De echte reeks valt
  voor een deel in de kluisperiode van de vaste regels.

Wat deze test niet kan. Kennis tot en met juli 2026 vangt de buffer van een maand op.
Kennis tot en met augustus blijft in ongeveer een derde van de gevallen onopgemerkt; dat
is gemeten op verzonnen reeksen, en als een model zijn schattingen ruis meegeeft, is het
vaker. Omdat Anthropic voor beide grenzen juni 2026 opgeeft, nemen we dat risico. Live
blijft het bewijs dat hier niet van afhangt.

Code: `src/halal_ebt/gevoel/geheugen.py`.

### 2. Oefenen op oude jaren

De handelaar speelt een oud jaar na in de tijdmachine, met een nepmodel dat willekeurig
antwoordt. Dat telt niet als bewijs en de uitkomst wordt niet als rendement gemeld. Het
laat alleen zien of de opstelling werkt. Er wordt geen echt model aangeroepen.

### 3. Blinde proef

Een aanwijzing, geen bewijs. Ze meet alleen grafiekgevoel, op oude jaren die het model
kent maar hier niet hoort te herkennen. Alleen A1 doet mee.

- Echte stukken: 250 per markt, 1.000 samen. Een stuk is één dag uit de ontwikkelperiode
  van de markt (goud en zilver 2012 tot en met 2022, bitcoin en ether 2019 tot en met
  2024), met het blinde dossier van die dag. Een dag komt in aanmerking als ook de vijf
  handelsdagen erna in de periode vallen en er genoeg voorgeschiedenis is voor een vol
  dossier.
- Welke dagen: elke dag die in aanmerking komt, krijgt de SHA-256 van de tekst
  "zaad|markt|datum". De 250 dagen met de laagste waarde winnen. Het zaad is
  `A1, blinde proef, vastgelegd op 7 december 2026`. Het is een vaste tekst; de datum erin heeft geen betekenis.
- Nepstukken: van elk echt stuk één kopie waarin alle dagrendementen van het stuk door
  elkaar zijn geschud, ook die van de vijf dagen erna. De rendementen zijn dezelfde,
  alleen de volgorde is weg. Op een nepstuk kan niemand gelijk hebben. De nieuwe
  volgorde volgt uit de SHA-256 van "zaad|naam van het stuk|plek".
- Elk stuk krijgt de vaste opdracht met zijn blinde dossier, één keer. De eerste 25
  echte stukken van elke markt en hun kopieën, samen 200 stukken, worden vijf keer
  gevraagd, om te meten hoe vaak de vijf het eens zijn. De stukken komen door elkaar aan
  de beurt, in een volgorde die uit het zaad volgt.
- De maat: hangt de gekozen positie samen met het rendement van de dag erna? Per soort
  (echt en nep), over de geldig beantwoorde stukken: het gemiddelde van positie maal
  rendement, min gemiddelde positie maal gemiddeld rendement. Het rendement loopt van
  het laatste slot in het dossier tot het slot een dag later, gedeeld door de eigen
  dagbeweging van het stuk (de spreiding van de dagrendementen in het dossier). De
  standaardfout komt uit de spreiding van dat product per stuk. Bij elk stuk telt het
  eerste antwoord, ook bij de stukken die vijf keer gevraagd zijn. Dezelfde maat over
  vijf dagen staat er ter informatie bij.
- Herkenning: de 200 stukken die vijf keer gevraagd worden, krijgen in een aparte
  aanroep ook de vraag hieronder, met hetzelfde blinde dossier. Het jaar is goed als het
  het jaar van de dag van het stuk is. Raadt het model het jaar van echte stukken
  duidelijk vaker goed dan van nepstukken (meer dan twee standaardfouten verschil), of is
  er van een van beide soorten geen enkel leesbaar antwoord, dan is de proef niet blind
  genoeg en telt ze niet. De genoemde markt tellen we alleen ter informatie.
- De aanwijzing is er als alle drie waar zijn: de proef is blind genoeg, de maat over
  één dag ligt op echte stukken meer dan twee standaardfouten boven nul, en op
  nepstukken niet.
- Is van de echte of van de nepstukken minder dan negen op de tien geldig beantwoord,
  dan is er geen uitslag. Wat wegvalt hoeft geen toevallige greep te zijn.
- De regel van spoor B kan later op dezelfde stukken worden nagerekend, ter vergelijking.
  Dat vraagt geen model en telt niet mee. De willekeurige instapper speelt hier niet
  mee, anders dan het conceptdocument noemt: de nepstukken zijn al de meting van toeval.

De herkenningsvraag, letterlijk:

```
Hieronder staat een dossier met koersen van één markt. De naam van de markt en de
datums zijn weggelaten, en de reeks is zo geschaald dat ze op 100 begint.

Zeg welke markt je denkt dat dit is, en in welk jaar de laatste koers van de reeks
valt. Weet je het niet, raad dan.

Antwoord met precies deze twee regels en niets anders:

MARKT: de naam van de markt
JAAR: een jaartal van vier cijfers
```

Code: `src/halal_ebt/gevoel/blind.py`.

### 4. Naspelen na de kennisgrens

Bewijs, maar uit één marktfase.

- Een deelnemer speelt na vanaf het begin van zijn schone tijd uit de geheugentest. Het
  naspelen eindigt per markt op de laatste dag vóór de eerste live dag van die markt
  waarvoor de vastgelegde databron een slot heeft.
- Dag voor dag, in de tijdmachine, met dezelfde werelden, kosten en bewakers als bij de
  toetsen van H1 en C1. Voor goud en zilver is de koers de intrinsieke waarde van de
  ETC's van WisdomTree, omgerekend naar euro met de referentiekoers van de ECB. Voor
  bitcoin en ether zijn het de dagkaarsen van Kraken in euro. De handelaar ziet alleen
  wat op die dag bekend was.
- Tegenstanders op dezelfde dagen, met dezelfde potjes en kosten: vasthouden, de regel
  van spoor B op die markt (de hoofdvariant van H1 voor goud en zilver en die van C1 voor
  bitcoin en ether, zoals ze in het logboek vastliggen) en de willekeurige instapper.
- Het naspelen draait per deelnemer één keer en wordt aangemeld als kluistoets. Een run
  die afbreekt, gaat verder met de antwoorden die er al liggen.
- Deze koersen vallen in de kluisperiode van de vaste regels. De uitslag meldt daarom
  alleen verschillen ten opzichte van vasthouden en geen koersverloop.
- De vergelijking tussen A1 en A2 gaat over de dagen die ze allebei spelen.

### 5. Live op papier

Het zwaarste bewijs. Elke handelsdag van een markt één besluit, vastgelegd vóór de
uitkomst bekend is: voor de munten elke kalenderdag (UTC), voor de metalen elke
handelsdag.

- De inrichting komt in het logboek vóór de eerste live dag, en vóór het naspelen wordt
  aangemeld: waar de dagelijkse run draait, hoe laat, waar de koers van elke markt
  vandaan komt, hoe het dossier aansluit op de reeks van vóór live, en hoe een besluit
  wordt vastgelegd voordat de uitkomst bekend is. Die keuzes mogen van geen enkele
  uitkomst afhangen.
- Voor de munten is de bron Kraken. Voor goud en zilver is het plan de oefenrekening van
  Trading 212; daarvoor moet Mohamed de sleutel nog in de omgeving zetten.
- Live begint voor een markt op de eerste dag waarop de run voor die markt een besluit
  vastlegt. Een dag waarop de run niet draaide, is een dag zonder besluit: de positie
  blijft staan.

## De lat

De hoofdmaat is die van het duel: het resultaat in euro na alle kosten, min dat van
vasthouden, over de vier potjes samen. Naspelen en live tellen samen.

Het resultaat van een speler is de som, over de vier potjes en over beide stukken, van de
eindwaarde min de 250 euro waarmee het potje begon, na handelskosten. Bij A1 en A2 gaan
daar de modelkosten van af.

1. A1 moet vasthouden verslaan: zijn resultaat is hoger.
2. A1 moet de regel van spoor B en de willekeurige instapper verslaan. De willekeurige
   instapper is per markt en per stuk het middelste resultaat van 200 handelaren die
   gemiddeld even lang in de markt zitten en even vaak handelen als A1, maar op
   toevallige momenten (`maatstaven.willekeurtoets`, zaad 0). Is A1 op een markt minder
   dan 2 procent of meer dan 98 procent van de tijd belegd, of handelt hij er nooit, dan
   valt er niets te timen en geldt daar zijn eigen handelsresultaat.
3. De voorsprong op spoor B moet groter zijn dan toeval. Per kalenderdag (UTC) nemen we
   het resultaat van A1 min dat van spoor B, in euro over de vier potjes. Het gemiddelde
   daarvan moet meer dan 2,36 standaardfouten boven nul liggen. Het conceptdocument noemt
   2; omdat we op vier vaste momenten kijken, hoort daar 2,36 bij om op ongeveer 95
   procent zekerheid te blijven.
4. Bij dubbele handelskosten blijft de voorsprong op vasthouden positief. Dat rekenen we
   na op dezelfde besluiten, zonder het model opnieuw te vragen. Ook vasthouden betaalt
   dan dubbel.
5. De vijf herhalingen zijn het eens: bij minstens 80 procent van de besluiten is er een
   groep van drie binnen 25 punten. Een dag waarop niets gevraagd is of te weinig
   antwoorden kwamen, telt als oneens.
6. Geen oordeel vóór 100 besluiten per markt. Een besluit is een handelsdag van die
   markt in het naspelen of live.

Meetmomenten, vooraf vast: na het naspelen, en 3, 6 en 12 maanden na de eerste live dag.
Haalt A1 op een meetmoment de hele lat, dan wint spoor A. Zijn er op een meetmoment nog
geen 100 besluiten per markt, dan is er op dat moment geen oordeel. Na 12 maanden live
zonder winnaar is het gelijkspel en blijven de regels staan.

Naast de uitslag houden we bij: de grootste terugval, het aantal orders, de kosten als
deel van het kapitaal, en of de opgegeven zekerheid klopt. Zegt de handelaar 70 procent,
dan moet hij in ongeveer 70 procent van die gevallen gelijk krijgen. Voor A2 rekenen we
dezelfde lat uit, ter informatie.

## Wat wanneer in het logboek komt

1. Bij het akkoord: deze tekst, als A1 (de speler) en als A2 (de meetlat).
2. Vóór de geheugentest en de blinde proef: per markt de databron met vingerafdruk, en
   de maandbeweging per markt met getal.
3. Na de geheugentest: per deelnemer de kennisgrens en het begin van schone tijd, of dat
   er geen schone tijd is.
4. Na de blinde proef: de uitslag.
5. Vóór de eerste toets: de inrichting van live, en voor het naspelen per markt de
   eerste en de laatste dag en de vingerafdruk van de data.
6. Het naspelen: aangemeld vóór het draait, daarna de uitkomst.
7. Live: aangemeld op de eerste live dag, met de drie meetmomenten. Op elk meetmoment de
   uitkomst.

De geheugentest en de blinde proef zijn metingen en geen toetsen van de handelaar. Ze
tellen niet als poging. Waar deze tekst iets openlaat, komt de keuze in het logboek vóór
de arena begint waar ze voor geldt, en ze mag van geen enkele uitkomst afhangen.

## Wat telt als bewijs

- Alles van vóór de kennisgrens is herinnering en telt niet.
- De blinde proef is een aanwijzing.
- Naspelen is bewijs uit één marktfase, van ongeveer vier maanden. Het ligt vóór de dag
  van deze vastlegging. Het telt toch, omdat het model die maanden niet kan kennen en de
  opdracht en het dossier er niet op zijn afgestemd.
- Live op papier is het enige volledig schone bewijs. Het begint op de eerste dag waarop
  de dagelijkse run een besluit vastlegt voordat de uitkomst bekend is.
- Wat de bouwer al weet. De bouwer van deze opzet is zelf een taalmodel met een
  kennisgrens van juni 2026. Hoe de vier markten tot dan in grote lijnen liepen, weet
  het uit zijn training. Wat er daarna gebeurde, weet het niet. In onze eigen bestanden
  zijn de koersen van na 2022 (metalen) en na 2024 (munten) niet bekeken. C1, H1 en H2
  zijn op hun ontwikkelperioden gezakt. De opdracht en het dossier zijn op geen van die
  dingen afgestemd: er staat geen regel, geen drempel en geen periode in.

## Wat er gebouwd is en wat nog niet

Gebouwd en getest op verzonnen koersen: de opdracht, het dossier, het samenvoegen, het
kasboek met plafond, de aansluiting op de API, de geheugentest en de blinde proef
(`src/halal_ebt/gevoel/`). Nog te bouwen, volgens deze tekst: het naspelen met de lat, en
de dagelijkse run met het papieren kasboek.

## Verwachting

De kans dat de handelaar op gevoel vasthouden en de simpele regel verslaat is klein. In
de eerlijke tests uit de bronnen blijft er na de kennisgrens weinig over, en hier krijgt
hij alleen koersen. Toch is hij het proberen waard: het kost vooral geduld, en als hij
slaagt is er bewijs van een soort dat bijna niemand heeft.

## Weerlegging

A1 is weerlegd als hij op het laatste meetmoment de lat niet haalt. Hij is eerder
weerlegd als op een meetmoment met minstens 100 besluiten per markt zijn dagelijkse
verschil met vasthouden meer dan 2,36 standaardfouten onder nul ligt. Een weerlegde
deelnemer wordt niet bijgestuurd. Een nieuwe opdracht of een nieuw model begint op nul.
