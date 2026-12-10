# halal-ebt

De testopstelling voor het handelssysteem: een tijdmachine die een strategie stap voor
stap door het verleden laat lopen zonder dat ze de toekomst kan zien, en een logboek
waarin elk idee vastligt voordat het getest wordt.

**Stand van zaken.** De tijdmachine, het bewijs dat ze niet vooruitkijkt, het logboek en
de toets met de zes eisen staan. Drie handelsregels zijn in het logboek vastgelegd en op
echte koersen getoetst: C1, H1 en H2. Alle drie zijn gezakt op eis 2, 3 en 5. C1 op 5
december 2026, voor bitcoin en voor ether. H1 op 6 december 2026, voor goud en voor
zilver; de groepstoets voor eis 1 is daardoor niet gedraaid. H2, wisselen tussen goud en
zilver op hun verhouding, ook op 6 december 2026: over 2012 tot en met 2022 maakte de
regel 7 procent tegen 32 procent voor goud vasthouden, en hij won 1 van de 9 vensters. De
drie regels zijn daarmee weerlegd en hun kluis blijft dicht. Er zit geen koersdata in
deze repository.

Opnieuw draaien kan niet: elke poging staat met haar uitkomst in het logboek. Wie de data
zelf wil ophalen: `python -m halal_ebt.laders haal data` (Kraken en ECB); de exports van
WisdomTree moeten met de hand uit een browser komen.

## Snel beginnen

Je hebt Python 3.11 of nieuwer nodig. De kern gebruikt alleen wat bij Python zit.

```
python -m pip install -e ".[dev]"
python -m pytest                         # de tests, ongeveer een minuut
python -m halal_ebt.zelftest             # de test van de test, ongeveer een minuut
python -m halal_ebt.logboek controleer   # klopt het logboek nog?
```

Zonder installeren kan ook. Zet dan `PYTHONPATH=src` voor de laatste twee opdrachten.

## De zes spelregels, en waar ze in de code staan

| Spelregel | Waar |
| --- | --- |
| De toekomst zit in een apart proces. De wereld bewaart alle data, de strategie krijgt per stap alleen wat toen bekend was. | `wereld.py`, `tijdmachine.py`, `werker.py` |
| Twee knoppen, meer niet: kijken en een order voorstellen. Geen internet, geen andere programma's, geen databestanden. | `Wereld.volgende`, `Wereld.verwerk`, de struikeldraad in `werker.py` |
| Eerst vastleggen, dan pas verder. Elk besluit staat op schijf voordat de klok tikt. | `tijdmachine.speel` |
| Beslissen op de laatste afgesloten koers, uitvoeren tegen de volgende, met kosten. | `Wereld._voer_uit_wat_klaarstaat`, `kosten.py` |
| Data zoals die toen was. Een herzien cijfer verschijnt pas op de dag van de herziening. | `Waarneming.bekend_op` in `kern.py` |
| Leren mag, maar alleen vooruit in de tijd. | `notities` in `wereld.py` |

Daarbovenop staan de bewakers (`bewakers.py`). Ze weigeren elk besluit met short, met
hefboom of in een instrument dat niet is toegestaan, en ze laten in een ETC geen nieuwe
transactie toe voordat de vorige is afgewikkeld.

## Bewijzen dat er niets vooruitkijkt

**De husseltest** (`husseltest.py`). We kiezen een moment, vervangen alles wat daarna
bekend werd door onzin en spelen de periode opnieuw. Tot aan dat moment moet de strategie
letter voor letter hetzelfde hebben gezien en hetzelfde hebben besloten. De onzin gaat in
de ruwe data, dus ook een fout in de voorbereiding van de data valt op.

**De test van de test** (`zelftest.py`). Een test die altijd slaagt, bewijst niets. Daarom
laat de opstelling eerst vijf dingen zien op kunstmatige data:

1. De twee regels van spoor B doorstaan de husseltest.
2. Acht expres ingebouwde lekken worden alle acht gevonden (`proeflekken.py`).
3. Een strategie die naar de data of naar het netwerk grijpt, wordt tegengehouden.
4. Willekeurige signalen vinden niets.
5. Een ingebouwd patroon wordt teruggevonden, en zonder patroon blijft het stil.

Eén proef is niet genoeg. Een lek dat maar op enkele dagen optreedt, glipt langs een
enkele proef: in de zelftest mist een willekeurige enkele proef gemiddeld een vijfde van
de ingebouwde lekken. Met `grenzen="alle"` toetst de husseltest elk moment.

## Het logboek

`logboek/logboek.jsonl` is een bestand waar alleen iets bij kan. Elke regel bevat de
vingerafdruk van de regel ervoor, en van elke voorregistratie staat de vingerafdruk van de
tekst erin. Wie achteraf iets verandert, breekt de ketting.

De afspraken, afgedwongen in `logboek.py`:

- Eerst opschrijven, dan testen. Een test aanmelden kan alleen voor een hypothese die in
  het logboek staat.
- Elke poging telt mee, ook de mislukte.
- Na de eerste test ligt de tekst vast. Een bijgeschaafd idee is een nieuwe hypothese.
- De kluis, het laatste stuk data, gaat per hypothese één keer open (`kluis.py`).
- Keuzes die een voorregistratie uitstelt tot vlak voor de test, zoals de databron en de
  kosten, komen in het logboek met `leg_vast`. Na de eerste test kan dat niet meer.

Vastgelegd op 3 december 2026:

- [H1](logboek/voorregistraties/H1-trend-goud-zilver.md): trendvolgen per maand op goud en
  zilver, naar Moskowitz, Ooi en Pedersen (2012).
- [C1](logboek/voorregistraties/C1-weekmomentum-bitcoin-ether.md): momentum per week op
  bitcoin en ether, naar Liu en Tsyvinski (2018).

De verwachting staat er ook in, en die is voor allebei laag.

Vastgelegd op 6 december 2026:

- [H2](logboek/voorregistraties/H2-wissel-goud-zilver.md): wisselen tussen goud en zilver
  op hun verhouding, naar een regel van CXO Advisory. De wetenschappelijke literatuur
  vindt dat de band tussen de twee metalen komt en gaat; ook hier is de verwachting laag.

## Koersdata ophalen

```
PYTHONPATH=src python -m halal_ebt.laders haal data
```

Dat zet de ruwe data in `data/`, buiten git. Bitcoin en ether komen als dagkaarsen in euro
uit het archief van Kraken (alleen de twee bestanden, met deelaanvragen, dus niet alle
10 GB), aangevuld met de openbare API voor de dagen na het archief. De wisselkoers (en,
voor later, rentereeksen) komen van de ECB. `laders.py` maakt er `Koers` en `Waarneming` van, met het
moment waarop elke waarde echt bekend was; de regels daarvoor staan bovenaan dat bestand.

Goud en zilver komen van WisdomTree. Die site weigert automatische aanvragen; de export
moet met de hand uit een browser komen.

## De zes eisen

Een regel is pas iets waard als hij alle zes de eisen uit zijn voorregistratie haalt.
`eisen.py` maakt daar één toets van, in twee stappen:

| Eis | Wat | Stap |
| --- | --- | --- |
| 1 | Minstens 100 trades. Een trage regel moet in plaats daarvan ook werken op een brede groep andere markten. | Ontwikkeltoets. Voor H1 de groepstoets, daarna. |
| 2 | In de meeste vensters beter dan vasthouden. | Ontwikkeltoets |
| 3 | Ook bij dubbele kosten een voorsprong. | Ontwikkeltoets |
| 4 | Plateau: de buurvarianten hebben ook een voorsprong. | Ontwikkeltoets, na de hoofdvariant |
| 5 | Het verschil met vasthouden is groter dan toeval, na correctie voor het aantal pogingen. | Ontwikkeltoets |
| 6 | Op de kluisdata blijft minstens de helft van de voorsprong per jaar over. | Kluistoets, één keer |

De getallen per hypothese (welke varianten, welke jaren, hoeveel vensters, welke drempel)
staan in een `Toetsplan`. `H1`, `H2` en `C1` zijn overgenomen uit de voorregistraties, en
een test houdt ze daarmee gelijk.

```python
from halal_ebt.eisen import C1, Speelveld, kluistoets, ontwikkeltoets
from halal_ebt.logboek import Logboek

if __name__ == "__main__":
    logboek = Logboek("logboek/logboek.jsonl")
    veld = Speelveld(koersen, kosten=C1.kosten)  # koersen van "bitcoin" en "ether", kluisjaren inbegrepen
    for munt in C1.instrumenten:
        print(ontwikkeltoets(C1, munt, veld, logboek, logmap="runs").als_tekst())
    for uitslag in kluistoets(C1, veld, logboek, logmap="runs").values():  # weigert als niemand slaagde
        print(uitslag.als_tekst())
```

Wat de toets afdwingt:

- **Eerst aanmelden, dan draaien.** Elke variant staat als poging in het logboek voordat
  ze draait. Haar uitkomst komt erachteraan, ook als ze tegenvalt.
- **Wie één eis mist, stopt.** Het plateau draait alleen voor wie de hoofdvariant haalt,
  en de kluis blijft dicht voor wie zakt.
- **Een uitkomst is definitief.** Wie dezelfde toets nog eens vraagt, krijgt het antwoord
  uit het logboek. Opnieuw draaien kan alleen na een afgebroken run, met de reden erbij, en
  maakt de drempel van eis 5 strenger.
- **De kluisdata blijft buiten beeld.** De ontwikkeltoets knipt zelf alles weg wat vanaf
  het begin van de kluis bekend werd, ook als je de hele reeks meegeeft.
- **De kluis gaat één keer open.** Pas als elk instrument een oordeel heeft, en alleen op
  dezelfde data en onder dezelfde omstandigheden als de ontwikkeltoets.
- **Niets blijft tot na de test liggen.** Wat een voorregistratie belooft vast te leggen
  vóór de eerste test, moet er dan ook staan. Voor H1 zijn dat de databron,
  de kosten en de invulling van eis 1; voor H2 de databron en de kosten; voor C1 de
  databron. Anders begint de toets niet.

De voorregistraties laten een paar dingen open, zoals wat "per jaar" precies betekent en
wat er verdubbelt bij dubbele kosten. Hoe die zijn ingevuld, staat in `UITWERKING` in
`eisen.py` en als notitie in het logboek, van vóór de eerste test. Een test bewaakt dat de
code en die notitie gelijk blijven.

## Twee latten: rendement of rust

Een plan kiest vóór de eerste test wat als beter telt (`lat` in het `Toetsplan`).

- **`rendement`**: meer overhouden dan vasthouden. Dit is de lat van H1, H2 en C1. Hun
  uitkomsten blijven wat ze zijn.
- **`rust`**: ongeveer het rendement van vasthouden, met duidelijk kleinere dalen. Mohamed
  koos deze lat op 10 december 2026 voor nieuwe regels: het geld moet op elk moment
  opneembaar zijn, en wie op een willekeurig moment moet verkopen, heeft het meeste last
  van een diep dal.

Een run is op de lat `rust` rustig als twee dingen allebei waar zijn:

- **Behoud.** De regel houdt na kosten minstens 75 procent van het rendement van
  vasthouden over. Maakte vasthouden verlies, dan mag de regel niet meer verliezen.
- **Terugval.** De diepste val van de regel vanaf een eerdere top is hooguit twee derde
  van die van vasthouden.

| Eis | Op `rendement` | Op `rust` |
| --- | --- | --- |
| 1 | Minstens 100 trades, of de groepstoets | Hetzelfde |
| 2 | In de meeste vensters een voorsprong | In de meeste vensters rustig |
| 3 | Bij dubbele kosten een voorsprong | Bij dubbele kosten rustig |
| 4 | De buurvarianten hebben een voorsprong | De buurvarianten zijn rustig |
| 5 | Verschil met vasthouden groter dan toeval | Verschil met hetzelfde belegde deel zonder keuze van moment groter dan toeval |
| 6 | In de kluis blijft de helft van de voorsprong over | In de kluis rustig |

**Waarom eis 5 verandert.** Een kleiner dal krijgt elke regel cadeau die een deel van de
tijd contant staat, ook een regel die niets weet. Eis 5 vergelijkt de regel daarom met
iemand die gemiddeld even veel belegd is maar het moment niet kiest. Dat is de score van
de groepstoets hieronder, hier op het eigen instrument.

De volledige tekst staat in `RUSTLAT` in `eisen.py`. Een plan op deze lat legt haar vóór
de eerste test vast, anders begint de toets niet:

```python
logboek.leg_vast(plan.hypothese, "lat", latkeuze(plan))
```

Wat er nog niet is: de getallen 75 procent en twee derde zijn gekozen zonder ijking op
kunstmatige markten, en de lat past nog niet op een paar.

## Een regel op twee instrumenten: het paar

H2 wisselt tussen goud en zilver. Zo'n regel speelt op een paar, en dat staat in het plan
als één naam: `"goud/zilver"`. Voor de toets verandert er dan dit:

- **Eén wereld met allebei.** De regel ziet de koersen van beide instrumenten en mag in
  beide handelen. Er is één oordeel, over het paar.
- **De maat is het eerste vasthouden.** Bij `"goud/zilver"` is dat goud. De verhouding
  waar de regel naar kijkt, is de koers van het eerste gedeeld door die van het tweede.
- **Kopen wacht op de afwikkeling van de verkoop.** `ShariaBewaker(...,
  opbrengst_afwachten=True)` houdt een koop tegen zolang de laatste verkoop op de rekening
  niet is afgewikkeld. Van goud naar zilver gaat dus zo: goud verkopen, twee handelsdagen
  contant, zilver kopen. Een paar toetsen met een bewaker die wel op afwikkeling wacht
  maar niet op de opbrengst, weigert de toets.
- **Losse tijdvakken.** Een plan kan met `losse_vensters` eisen dat van de gewonnen
  vensters er een aantal elkaar niet overlappen. Voor H2 zijn dat er drie van de negen:
  de literatuur vindt dat de band tussen goud en zilver komt en gaat, en zes gewonnen
  vensters op een rij zijn dan nog maar één goede periode.
- **Eis 1 staat open.** De groepstoets hieronder laat een regel op elk instrument apart
  spelen en past niet op een paar. Een groepstoets voor paren zou er alleen komen als H2
  de rest van de ontwikkeltoets haalde, en zou dan vastliggen voordat ze draait. H2 zakte
  op eis 2, 3 en 5, dus ze is niet gebouwd en de kluis blijft dicht.

```bash
PYTHONPATH=src python -m halal_ebt.toets H2 data
```

## Eis 1 voor een trage regel: de groepstoets

H1 beslist één keer per maand en haalt op goud en zilver geen 100 trades. Zijn
voorregistratie vraagt daarom iets anders: de regel moet ook werken op een brede groep
andere grondstoffen. `groepstoets` beoordeelt dat. Wat "werken" daar betekent, staat woord
voor woord in `GROEPSMAAT` in `eisen.py`. Die tekst gaat samen met de groep en de bron het
logboek in vóór de eerste test (`groepskeuze`) en ligt daarna vast.

De toets heeft twee onderdelen:

- **a. Genoeg trades.** De runs van de regel op de groep leveren samen minstens 100
  uitgevoerde orders op.
- **b. De richting.** De regel was op de echte koersen duidelijk vaker op de goede dagen
  belegd dan het toeval oplevert.

**Waarom niet gewoon: beter dan vasthouden?** In een dalende markt wint elke regel die een
deel van de tijd contant staat, ook een regel die niets weet. Een trendvolger staat in een
dalende markt vaak contant, dus zijn voorsprong op vasthouden bewijst daar niets. In de
kunstmatige markten van de ijking hieronder valt niets te voorspellen, en toch haalt lang
of kort gaan op het trendsignaal er een Sharpe tot 0,34 per instrument, alleen doordat de
markt een richting heeft. Dat is het punt van Huang, Li, Wang en Zhou (2020); Aronson
(2007) noemt het positievoorkeur.

**De score** telt daarom alleen wanneer de regel belegd was, niet hoe vaak. Per instrument
en per dag: het rendement van de regel, min het rendement van het instrument maal het deel
van de tijd dat de regel gemiddeld belegd was. Wie altijd voor de helft belegd is, scoort
nul, hoe de markt ook loopt. Het gemiddelde van dat verschil wordt gedeeld door de
beweeglijkheid van het instrument, zodat een wild instrument niet zwaarder telt, en
daarna gemiddeld over de groep.

**Kop of munt** laat zien wat het toeval oplevert. Voor elke dag van de ontwikkelperiode
beslist een worp of de koersbeweging van die dag gespiegeld wordt rond de gemiddelde
beweging van het instrument: een dag die 1 procent boven het gemiddelde lag, komt er 1
procent onder. De worp geldt voor alle instrumenten tegelijk. Zo houdt elke toevalsversie
de grootte van de bewegingen, de onrustige en de rustige tijden, de samenhang tussen de
instrumenten en in doorsnee de richting van de echte koersen. Alleen of een dag mee- of
tegenviel, is toeval geworden. De regel speelt op 199 van zulke versies. Onderdeel b is
gehaald als hooguit 9 daarvan minstens zo hoog scoren als de echte koersen. Dat is
eenzijdig 5 procent.

```python
from halal_ebt.bewakers import ShariaBewaker
from halal_ebt.eisen import H1, Speelveld, groepskeuze, groepstoets, ontwikkeltoets
from halal_ebt.logboek import Logboek

if __name__ == "__main__":
    logboek = Logboek("logboek/logboek.jsonl")
    # groep: de namen van de andere grondstoffen. bron: waar hun koersen vandaan komen.
    # Vastleggen kan alleen vóór de eerste test van H1.
    logboek.leg_vast("H1", "eis 1", groepskeuze(H1, groep, bron))

    omstandigheden = dict(kosten=H1.kosten, uitvoerprijs="slot")
    bewaker = ShariaBewaker({"goud", "zilver"}, afwikkel_koersen=2)
    veld = Speelveld(koersen, sharia=bewaker, **omstandigheden)
    for metaal in H1.instrumenten:
        print(ontwikkeltoets(H1, metaal, veld, logboek, logmap="runs").als_tekst())

    # Dezelfde omstandigheden; alleen laat de bewaker nu de groep toe in plaats van goud en zilver.
    bewaker = ShariaBewaker(set(groep), afwikkel_koersen=2)
    groepsveld = Speelveld(groepskoersen, sharia=bewaker, **omstandigheden)
    print(groepstoets(H1, groepsveld, logboek, logmap="runs").als_tekst())
```

Wat de groepstoets afdwingt:

- **Eerst de eigen instrumenten.** De groepstoets begint pas als de ontwikkeltoets voor
  elk eigen instrument af is, en alleen als minstens één daarvan verder alles haalde. Wie
  daar al zakte, heeft de groep niet meer nodig.
- **Dezelfde omstandigheden.** Kosten, uitvoerprijs, startkapitaal, afwikkeling en
  instellingen zijn die van de ontwikkeltoets. Alleen de lijst met toegestane instrumenten
  verschilt: de groep is bewijs, er wordt niet in gehandeld. Ook hier doet alleen data van
  vóór de kluis mee.
- **Eén uitkomst.** De toets wordt aangemeld vóór ze draait, en haar uitkomst komt als
  oordeel over eis 1 in het logboek. Opnieuw draaien kan alleen na een run zonder
  uitkomst, met de reden erbij, en dan halveert de 5 procent: bij twee aanmeldingen mogen
  hooguit 4 van de 199 toevalsversies minstens zo goed zijn.
- **Toevalsversies die te vertrouwen zijn.** De 199 beurten spelen in het proces van de
  toets zelf, want ruim 3.000 runs in een apart proces duren te lang. Vóór en na die
  beurten speelt de regel daar ook de echte koersen na. Dat moet precies het verloop van
  de echte run geven, anders krijgt de poging geen uitkomst. Een regel die tussen runs
  iets onthoudt, valt zo door de mand.

Op een groep als die van H1 (17 instrumenten, 11 jaar) duurt de groepstoets ongeveer tien
minuten op één kern. Breek haar niet af: een herhaling kost de helft van de 5 procent.

### Klopt de 5 procent?

Een toets die belooft dat een regel zonder kennis hooguit 1 op de 20 keer slaagt, moet dat
waarmaken. `onderzoek/ijking_groepstoets.py` rekent het na op kunstmatige markten waarvan
we het antwoord kennen, in de vorm van H1: 17 instrumenten, 11 jaar, 199 toevalsversies,
1.000 markten per geval. Het script is een snelle nabootsing van de regel en niet de code
van de toets zelf, en het heeft numpy nodig.

```
python -m pip install numpy
python onderzoek/ijking_groepstoets.py    # ongeveer een kwartier op vier kernen
```

Hoe vaak slaagt de toets als er niets te voorspellen valt? Dat hoort rond de 5 procent te
liggen. "Niets te voorspellen" kan twee dingen betekenen. In de gebruikelijke lezing is
het verwachte rendement elke dag gelijk. In de andere is het verwachte logrendement elke
dag gelijk; het verwachte rendement is dan iets hoger in onrustige tijden.

| Markt waarin niets te voorspellen valt | Gebruikelijke lezing | Andere lezing |
| --- | --- | --- |
| Zuivere ruis | 3,7% | 5,6% |
| Dalend, samenhang tussen de instrumenten | 5,4% | 4,4% |
| Dalend, wisselende beweeglijkheid | 4,9% | 6,6% |
| Stijgend, wisselende beweeglijkheid | 5,4% | 4,9% |
| Dalend, zeer hardnekkige beweeglijkheid | 4,4% | 5,7% |
| Stijgend, zeer hardnekkige beweeglijkheid | 5,2% | 5,3% |
| Dalend, scheef omlaag, onrust na dalingen | 3,4% | 1,3% |
| Stijgend, scheef omlaag, onrust na dalingen | 5,3% | 2,2% |
| Dalend, scheef omhoog, onrust na stijgingen | 3,9% | 10,1% |
| Stijgend, scheef omhoog, onrust na stijgingen | 5,3% | 7,5% |

Op elk getal zit ongeveer 0,7 procentpunt ruis. In de gebruikelijke lezing komt de toets
uit op 3,4 tot 5,4 procent: nergens duidelijk te vaak, in een paar markten wat te streng.
In de andere lezing klopt ze zolang de onrust niet van de richting afhangt (4,4 tot 6,6
procent). Volgt onrust vooral op stijgingen, dan slaagt een regel die niets weet daar in
7,5 tot 10,1 procent van de gevallen. Volgt ze vooral op dalingen, dan in 1,3 tot 2,2
procent.

Hoe vaak slaagt de toets als er wel een trend in zit? De sterkte is de Sharpe die lang of
kort gaan op het signaal van 12 maanden per instrument haalt, vóór kosten en gemeten in
een markt zonder richting.

| Ingebouwde trend | De toets slaagt |
| --- | --- |
| Sharpe 0,30 per instrument | 79,6% |
| Sharpe 0,15 per instrument | 31,5% |

De eerste versie van de toets hield geen stand en is daarom afgevallen. Ze zette de dagen
in een toevallige volgorde (schudden) en nam het hele rendement van de regel als score.
Hieronder staan de drie opzetten naast elkaar: hoe vaak een regel die niets weet slaagt in
de tien markten van de eerste tabel, van de laagste tot de hoogste, en hoe vaak de toets
slaagt met een ingebouwde trend.

| Opzet | Niets, gebruikelijke lezing | Niets, andere lezing | Sharpe 0,30 | Sharpe 0,15 |
| --- | --- | --- | --- | --- |
| Schudden, hele rendement | 4,2 tot 13,0% | 2,3 tot 16,0% | 76,4% | 30,1% |
| Schudden, score van nu | 5,3 tot 6,9% | 2,6 tot 12,7% | 79,3% | 33,2% |
| Kop of munt, score van nu | 3,4 tot 5,4% | 1,3 tot 10,1% | 79,6% | 31,5% |

De score van nu doet het meeste werk: bij zeer hardnekkige beweeglijkheid slaagt een regel
die niets weet in de gebruikelijke lezing dan in 5,8 en 6,9 procent van de gevallen, in
plaats van 10,1 en 13,0. Met schudden blijft dat in alle tien de markten boven de 5
procent, gemiddeld 5,9. Kop of munt brengt het gemiddelde op 4,7. Aan scherpte kost dat
niets aantoonbaars: op de getallen bij een trend zit ongeveer 1,5 procentpunt ruis.
Narekenen kan met `python onderzoek/ijking_groepstoets.py 1000 schudden totaal` en
`python onderzoek/ijking_groepstoets.py 1000 schudden tijdkeuze`.

## Een strategie schrijven en afspelen

Een strategie is een klasse met één methode. Ze krijgt per stap het zicht van dat moment
en geeft een besluit terug. Wat ze wil onthouden, bewaart ze zelf.

```python
from halal_ebt.kern import Besluit
from halal_ebt.regels import Regel


class KoopNaDaling(Regel):
    def __init__(self, instrument):
        super().__init__()
        self.instrument = instrument

    def besluit(self, nu, zicht):
        koersen = self.koersen.get(self.instrument, [])
        if len(koersen) < 2:
            return Besluit()
        gedaald = koersen[-1]["slot"] < koersen[-2]["slot"]
        return Besluit(doel={self.instrument: 1.0 if gedaald else 0.0}, reden="gisteren gedaald")
```

Afspelen, met de regel uit het logboek als voorbeeld:

```python
from halal_ebt.kosten import ETC_NA_AFWIKKELING_VOORLOPIG
from halal_ebt.kunstdata import trendpad
from halal_ebt.maatstaven import samenvatting, vergelijk
from halal_ebt.tijdmachine import speel
from halal_ebt.wereld import Wereld

H1 = "halal_ebt.regels.h1_trend:TrendPerMaand"
VASTHOUDEN = "halal_ebt.regels.tegenstanders:Vasthouden"

if __name__ == "__main__":  # nodig, omdat de strategie in een apart proces start
    koersen = trendpad(5000, zaad=7)  # kunstmatige koersen met ingebouwde trends
    instellingen = {"instrument": "KUNST"}

    def wereld():
        return Wereld(koersen, kosten=ETC_NA_AFWIKKELING_VOORLOPIG)

    regel = speel(wereld(), H1, instellingen, logpad="runs/voorbeeld.jsonl")
    vasthouden = speel(wereld(), VASTHOUDEN, instellingen)

    print(samenvatting(regel))
    print(samenvatting(vasthouden))
    print(vergelijk(regel, vasthouden))
```

Maak de map `runs` eerst aan. Het logbestand van een run bevat per stap het besluit, het
oordeel van de bewakers en de vingerafdruk van alles wat de strategie tot dan toe zag.

## De handelaar op gevoel (spoor A)

Spoor A is een taalmodel dat op eigen oordeel handelt. De tekst staat in
`logboek/voorregistraties/A1-handelaar-op-gevoel.md` en ligt sinds 8 december 2026 vast
in het logboek, voor twee deelnemers: A1 (de speler) en A2 (de meetlat). Tot die dag was
een echt model alleen aangeroepen in de proefmeting, op verzonnen koersen. De volgorde
daarna ligt vast: geheugentest, oefenen, blinde proef, naspelen en live op papier.

De geheugentest draaide op 8 december 2026, één keer, na de vastlegging. Beide modellen
kennen de maanden van 2025 (samenhang 0,92 voor A1 en 0,98 voor A2) en laten na juni 2026
geen geheugen zien (-0,05 en -0,09, waar 0,50 de grens voor toeval is). De kennisgrens
staat daarmee voor allebei op juni 2026 en de schone tijd begint op 1 augustus 2026
(logboek, regel 29 en 30).

Het oefenen draaide dezelfde dag, op het jaar 2022, met een nepmodel dat willekeurig
antwoordt. Voor beide deelnemers klopten alle controles: 1.230 handelsdagen over de vier
markten, elk met één vraag en vijf antwoorden (logboek, regel 31 tot en met 34). Dat zegt
alleen dat de opstelling werkt, en niets over wat de handelaar kan.

- **Het model komt nooit bij de data.** De handelaar is een gewone strategie in het proces
  zonder netwerk. Hij geeft geen besluit terug maar een vraag: de vaste opdracht met het
  dossier van dat moment. De tijdmachine legt die vraag voor aan de modelkamer in het
  hoofdproces en geeft alleen de teksten van de antwoorden terug.
- **Vijf keer dezelfde vraag.** Minstens drie geldige antwoorden moeten binnen 25 punten
  van elkaar liggen; dan geldt de middelste positie. Anders verandert er niets.
- **Een plafond in de code.** Elke aanroep gaat tegen de lijstprijs het kasboek in. Past
  een besluit in het ongunstigste geval niet meer onder het maandplafond, dan wordt er
  niets gevraagd en blijft de positie staan.
- **Vraag en antwoorden staan in het logbestand**, vóór het besluit.
- **Elke vraag één keer.** Het antwoordenboek (`gevoel/model.py`) bewaart elk antwoord.
  Breekt een run af, dan gaat hij verder waar hij was, zonder iets opnieuw te vragen of
  te betalen.
- **De geheugentest** (`gevoel/geheugen.py`) vraagt het model zonder gegevens naar de
  maandsloten van de vier markten en legt die naast de echte. Waar de samenhang
  wegvalt, ligt de kennisgrens; daaruit volgt de dag waarop naspelen als bewijs begint.
  De uitslag noemt geen koersen.
- **Oefenen** (`gevoel/oefenen.py`) laat de handelaar een oud jaar naspelen met een
  nepmodel dat het formulier willekeurig invult. Er wordt geen echt model aangeroepen en
  het telt niet als bewijs. Het hoofdproces rekent alles na: elk dossier is letter voor
  letter wat uit de koersen tot en met die dag volgt, elk besluit volgt uit de vijf
  antwoorden, elke order gaat tegen een latere koers en houdt zich aan de wachttijd, het
  kasboek klopt, en een tweede keer naspelen vraagt niets opnieuw. Het verslag bevat
  alleen aantallen en controles, geen rendement.
- **De vier markten** (`gevoel/markten.py`) krijgen elk een eigen wereld met een potje
  van 250 euro, met de koersen, kosten, bewaker en uitvoerprijs uit de toets van de regel
  van spoor B op die markt: H1 voor goud en zilver, C1 voor bitcoin en ether.
- **De blinde proef** (`gevoel/blind.py`) legt het model stukken grafiek voor zonder
  naam en zonder datum, en van elk stuk een kopie met geschudde dagrendementen. Ze
  meet of de gekozen positie samenhangt met de dag erna, op echte stukken wel en op
  kopieën niet, en of het model de jaren herkent. Welke dagen getrokken worden, volgt
  uit een zaad dat in de voorregistratie staat.
- **Het naspelen** (`gevoel/naspelen.py`) laat de handelaar de maanden na zijn
  kennisgrens naspelen, dag voor dag, op zijn vier markten tegelijk. De vier werelden
  lopen door elkaar in de volgorde van de klok, omdat ze het geld voor het model delen:
  het maandplafond geldt per nagespeelde maand over de vier markten samen, en raakt het
  eenmalige plafond van de arena op, dan komt er vanaf die dag op geen enkele markt nog
  een besluit. Op dezelfde dagen spelen vasthouden, de regel van spoor B en de
  willekeurige instapper. Het hoofdproces rekent alles na, ook dat dezelfde voorstellen
  opnieuw dezelfde orders geven. Een run die netjes stopt of afbreekt, begint opnieuw
  bij de eerste dag en haalt alles wat al gevraagd is uit het antwoordenboek.
- **Een run die hard afbreekt.** Vóór elke vraag van het naspelen ligt er een merkteken
  op schijf. Valt de machine uit terwijl een vraag bij het model ligt, dan is onbekend
  wat het antwoordde en wat het kostte. De volgende run stelt die vraag niet opnieuw: ze
  telt als vijf keer geen antwoord, en het hoogste bedrag dat ze kan hebben gekost gaat
  het kasboek in. Zo staat het kasboek nooit lager dan de rekening.
- **De lat** (`gevoel/lat.py`) is de puntentelling van het duel uit de voorregistratie:
  zes punten, in euro over de vier potjes samen en na alle kosten, ook die van het model.
  De koersen van het naspelen vallen in de kluisperiode van de vaste regels. De uitslag
  noemt daarom alleen verschillen met vasthouden en geen koersverloop.
- **De generale repetitie** (`gevoel/generale.py`) speelt het oude jaar van het oefenen
  na met precies de code van het naspelen en met het nepmodel. Per deelnemer vier runs:
  één die met opzet netjes stopt, één die hard afbreekt midden in een vraag, één die
  verdergaat en één die alleen narekent uit het antwoordenboek. Het naspelen zelf draait
  per deelnemer maar één keer; wat er mis kan gaan in de opstelling, moet hier blijken.
- **Live op papier** (`gevoel/live.py`) is de dagelijkse run: elke handelsdag van een
  markt één besluit, vastgelegd vóór de uitkomst bekend is. De run is één commando dat
  een paar keer per dag draait en telkens alles doet wat op dat moment aan de beurt is;
  vaker draaien verandert niets. Hij vult per markt de reeks aan, speelt het stuk van
  elke deelnemer opnieuw vanaf zijn eerste live dag en vraagt alleen de dag die nu
  loopt. Het besluit gaat het besluitenboek in, en meteen daarna legt de run de koers
  van dat moment vast: daartegen wordt het besluit uitgevoerd. Een dag waarop de run
  niet op tijd draaide, is een dag zonder besluit; de positie blijft staan.
- **Het besluitenboek en de getuige.** Elke latere run moet bij een oude dag op precies
  hetzelfde uitkomen als wat er in het besluitenboek staat, anders stopt hij. Van elke
  regel gaat de vingerafdruk in een ketting, de getuige. Daar staat geen koers en geen
  besluit in, en elke regel draagt een willekeurig getal, zodat uit de vingerafdruk
  niets terug te rekenen is. De getuige gaat na elke run als commit naar GitHub, naar de
  tak van de sessie die de run draaide: het moment waarop GitHub die commit ontving, staat
  in het overzicht dat GitHub zelf bijhoudt, en bewijst dat het besluit er lag vóór de
  uitkomst. Elke commit bevat het hele bestand en heeft de vorige als ouder.
- **De koersbronnen** (`gevoel/bronnen.py`) lezen alleen: de dagkaarsen en de koers van
  het moment van Kraken voor de munten, en de koers van de oefenrekening van
  Trading 212 voor de metalen. Er gaat nooit een order uit en er staat geen sleutel in
  de code. In een melding staat nooit een koers.
- **Meten.** `meet` vraagt niets en legt niets vast: het speelt het stuk live opnieuw
  uit de boeken, rekent alles na en laat op een aangemelde meetdag de lat zien over
  het naspelen en live samen. De koersen van nu vallen in de kluisperiode van de vaste
  regels; wat de run en het meten afdrukken, bestaat daarom uit aantallen, meldingen
  en verschillen.

De echte aansluiting (`gevoel/claude.py`) gebruikt de officiële SDK van Anthropic en leest
de sleutel uit de omgevingsvariabele `DUEL_CLAUDE_KEY`. Een sleutel hoort nooit in deze
repository.

```
python -m pip install -e ".[model]"
python -m halal_ebt.gevoel.proef --uit MAP   # de proefmeting op verzonnen koersen; kost echt geld
python -m halal_ebt.gevoel.draai voorbereiding --data MAP           # vingerafdrukken en maandbeweging; geen model
python -m halal_ebt.gevoel.draai geheugentest --data MAP --uit MAP  # kost echt geld
python -m halal_ebt.gevoel.draai oefenen --data MAP --uit LEGE_MAP  # nepmodel; kost niets
python -m halal_ebt.gevoel.draai generale --data MAP --uit LEGE_MAP # nepmodel; kost niets
python -m halal_ebt.gevoel.draai blind --data MAP --uit MAP --minuten 100   # kost echt geld
python -m halal_ebt.gevoel.draai naspelen --data MAP --uit MAP --deelnemer A1 --minuten 100  # kost echt geld; één keer
python -m halal_ebt.gevoel.draai naspelen --data MAP --uit MAP --deelnemer A1 --narekenen    # vraagt niets
python -m halal_ebt.gevoel.bronnen                                   # zijn de koersbronnen te bereiken? drukt geen koers af
python -m halal_ebt.gevoel.draai live --data MAP --staat MAP --naspelen MAP   # de dagelijkse run; kost echt geld
python -m halal_ebt.gevoel.draai meet --data MAP --staat MAP --naspelen MAP --deelnemer A1 --tot JJJJ-MM-DD --ecb PAD
VOET="..." LIVE_GETUIGE_TAK="..." bash scripts/live.sh               # zoals de geplande taak de dagelijkse run start
```

De geheugentest, het oefenen en de blinde proef weigeren zolang de deelnemer niet in het
logboek staat, of zolang de data een andere is dan daar is vastgelegd. Het oefenen weigert
ook zolang het jaar en het zaad van het nepmodel niet in het logboek staan. De blinde proef is een lange run. Met
`--minuten` begint er na die tijd geen nieuwe vraag meer en eindigt het commando met
exitcode 3; hetzelfde commando opnieuw draaien gaat verder waar de proef was, zonder een
vraag twee keer te stellen. Zo wordt een run nooit van buiten afgebroken terwijl er een
betaalde vraag onderweg is. De deelnemers met hun model, denkniveau
en plafonds staan in `gevoel/deelnemers.py`; een test houdt ze gelijk aan de voorregistratie.
Elke arena die één keer draait heeft een eigen plafond in echt geld.

Het naspelen is een kluistoets en draait per deelnemer één keer. Het commando weigert
zolang er iets ontbreekt in het logboek: de uitslag van de geheugentest (daar begint de
schone tijd), de generale repetitie en haar uitslag, de inrichting van het naspelen (de
keuzes die de voorregistratie openlaat, per markt de eerste en de laatste dag en de
vingerafdruk van de data) en de aanmelding als kluistoets. Het schrijft zelf niets in het
logboek. Ook hier stopt `--minuten` netjes vóór een nieuwe vraag, met exitcode 3. De
exitcodes: 0 klaar, 1 gestopt vóór het eind, 2 geweigerd, 3 de tijdslimiet, 4 klaar maar
een controle klopt niet.

Live draait per deelnemer pas als in het logboek staan: de inrichting van live (de keuzes
die de voorregistratie openlaat en de vingerafdruk van de data), de uitkomst van zijn
naspelen (tenzij hij geen schone tijd heeft), en de aanmelding van live op de eerste live
dag, met de drie meetmomenten die daaruit volgen. Een deelnemer die nog niet mag, wordt
overgeslagen en genoemd; wat bij de ene deelnemer misgaat, houdt de andere niet tegen.
`scripts/live.sh` draait de run, probeert het na 10, 20 en 30 minuten opnieuw zolang er
iets open staat, en stuurt de getuige naar de tak die de sessie meegeeft in
`LIVE_GETUIGE_TAK` (de tak waarop zij zelf mag schrijven). De exitcodes van live: 0
klaar, 1 er staat nog iets open, 2 geweigerd (ook als iemand wordt overgeslagen die al
live was), 4 de bestanden horen niet bij elkaar, 5 een fout in de opzet, 6 er draait al
een run, 8 klaar maar er is een dag verloren gegaan, en van het script 7 als de getuige
niet op GitHub staat. Een verloren dag is niet goed te maken, maar hij valt zo meteen op:
de eerste run erna meldt een dag zonder besluit, en de eerste run na de sluiting van de
beurs meldt een beursdag waarop geen koers is opgevraagd. `meet` met `--zonder-lat` is een controle van de opstelling zonder uitslag,
op elke dag; de lat rekent alleen op een aangemelde meetdag.

## Wat deze opstelling niet kan

- **Een bron met verkeerde tijdstempels.** Biedt een bron herziene cijfers aan met de
  datum van de eerste publicatie, dan ziet de husseltest dat niet. Dat moet per bron
  worden nagetrokken.
- **Data in de instellingen.** Wat een strategie via `instellingen` meekrijgt, valt buiten
  de husseltest. Instellingen horen knoppen te zijn, geen koersen. Ze staan in de kop van
  elk logbestand.
- **Opzet.** De struikeldraad is een vangnet tegen vergissingen, geen kluis. Een run met
  `apart_proces=False` heeft hem niet en telt daarom niet als bewijs.
- **Wat een taalmodel al weet.** De tijdmachine verbergt de data van morgen. Ze kan niet
  verbergen wat een model tijdens zijn training heeft gelezen. Voor de handelaar op gevoel
  telt alleen de tijd na de kennisgrens van zijn model.
- **De datum van het logboek.** Die komt van de klok van de computer. Het harde bewijs van
  een datum is het moment waarop een regel op GitHub kwam te staan. Daar blijkt ook uit of
  iemand het logboek in zijn geheel heeft herschreven.
- **De toets op toeval** gaat ervan uit dat het verschil met vasthouden van dag tot dag
  niet samenhangt. Dat is een benadering.
- **De groepstoets is streng, maar niet scherp.** Bij een bescheiden trendeffect slaagt ze
  in de ijking maar in ongeveer 3 op de 10 gevallen. Slagen zegt dus veel en zakken
  weinig: een regel kan op de groep zakken terwijl het effect er in het klein wel is. Meer
  instrumenten of meer jaren zouden haar scherper maken, en die zijn er voor H1 niet.
- **De aanname achter kop of munt.** Als er niets te voorspellen valt, is een dag boven
  het gemiddelde even waarschijnlijk als een dag die er evenveel onder blijft. In de
  gebruikelijke lezing van "niets te voorspellen" blijft de toets in de ijking dicht bij
  de 5 procent. In de andere lezing niet overal: waar onrust vooral op stijgingen volgt,
  loopt de kans op een toevalstreffer op tot ongeveer 10 procent.
- **De kosten** zijn schattingen tot er gemeten waarden zijn.

## Wat er nog niet is

- Een groepstoets voor paren. H2 zakte al in de ontwikkeltoets en had haar niet nodig;
  een volgende regel op een paar wel.
- De dagelijkse run voor live op papier, met het papieren kasboek. Het naspelen is
  gebouwd en getest op verzonnen koersen, maar heeft nog niet gedraaid.
- Grenzen op dagverlies en terugval.
- Een ijking van de lat `rust` op kunstmatige markten, en die lat voor een paar.

## Indeling

```
src/halal_ebt/
  kern.py          koers, waarneming, besluit en vaste JSON
  wereld.py        bewaart alle data, toont per stap wat toen bekend was, voert uit met kosten
  tijdmachine.py   speelt een periode af en legt elk besluit vast, in één keer of stap voor stap
  werker.py        het proces van de strategie, met de struikeldraad
  bewakers.py      de sharia-bewaker en de risicobewaker
  kosten.py        het kostenmodel, ook voor de toets met dubbele kosten
  eisen.py         de zes eisen als één toets, op de lat rendement of rust:
                   de ontwikkelperiode, de groepstoets en de kluis
  husseltest.py    bewijst dat er niets vooruitkijkt
  proeflekken.py   expres ingebouwde lekken en ontsnappingspogingen
  kunstdata.py     kunstmatige koersen, met en zonder patroon
  maatstaven.py    rendement, terugval en het verschil met vasthouden en met toeval
  logboek.py       het logboek
  laders.py        van ruwe bestanden naar koersen, met het moment waarop ze bekend werden
  toets.py         de toets op echte koersen draaien, vanaf de opdrachtregel
  kluis.py         de kluisjaren en de ene eindtoets
  zelftest.py      de test van de test
  regels/          H1, H2, C1 en de twee tegenstanders
  gevoel/          de handelaar op gevoel: opdracht en dossier, formulier, modelkamer, kostenteller,
                   proefmeting, de vier markten, geheugentest, oefenen, blinde proef, naspelen,
                   de lat van het duel en de generale repetitie
logboek/           het logboek en de voorregistraties
onderzoek/         de ijking van de groepstoets op kunstmatige markten
tests/             de tests
```
