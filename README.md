# halal-ebt

De testopstelling voor het handelssysteem: een tijdmachine die een strategie stap voor
stap door het verleden laat lopen zonder dat ze de toekomst kan zien, en een logboek
waarin elk idee vastligt voordat het getest wordt.

**Stand van zaken.** Er is nog niets op echte koersen getest en er zit geen koersdata in
deze repository. Wat er wel is: de tijdmachine, het bewijs dat ze niet vooruitkijkt, twee
handelsregels die in het logboek zijn vastgelegd (H1 en C1), en de toets met de zes eisen
waar die regels doorheen moeten.

## Snel beginnen

Je hebt Python 3.11 of nieuwer nodig. De kern gebruikt alleen wat bij Python zit.

```
python -m pip install -e ".[dev]"
python -m pytest                         # de tests, ongeveer een halve minuut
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

## Koersdata ophalen

```
PYTHONPATH=src python -m halal_ebt.laders haal data
```

Dat zet de ruwe data in `data/`, buiten git. Bitcoin en ether komen als dagkaarsen in euro
uit het archief van Kraken (alleen de twee bestanden, met deelaanvragen, dus niet alle
10 GB), aangevuld met de openbare API voor de dagen na het archief. De wisselkoers en de
korte rente komen van de ECB. `laders.py` maakt er `Koers` en `Waarneming` van, met het
moment waarop elke waarde echt bekend was; de regels daarvoor staan bovenaan dat bestand.

Goud en zilver komen van WisdomTree. Die site weigert automatische aanvragen; de export
moet met de hand uit een browser komen.

## De zes eisen

Een regel is pas iets waard als hij alle zes de eisen uit zijn voorregistratie haalt.
`eisen.py` maakt daar één toets van, in twee stappen:

| Eis | Wat | Stap |
| --- | --- | --- |
| 1 | Minstens 100 trades. Een trage regel moet in plaats daarvan ook werken op een brede groep andere markten. | Ontwikkeltoets. Voor H1 een apart oordeel in het logboek. |
| 2 | In de meeste vensters beter dan vasthouden. | Ontwikkeltoets |
| 3 | Ook bij dubbele kosten een voorsprong. | Ontwikkeltoets |
| 4 | Plateau: de buurvarianten hebben ook een voorsprong. | Ontwikkeltoets, na de hoofdvariant |
| 5 | Het verschil met vasthouden is groter dan toeval, na correctie voor het aantal pogingen. | Ontwikkeltoets |
| 6 | Op de kluisdata blijft minstens de helft van de voorsprong per jaar over. | Kluistoets, één keer |

De getallen per hypothese (welke varianten, welke jaren, hoeveel vensters, welke drempel)
staan in een `Toetsplan`. `H1` en `C1` zijn overgenomen uit de voorregistraties, en een
test houdt ze daarmee gelijk.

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
  vóór de eerste test, moet er dan ook staan. Voor H1 zijn dat de databron, de rentereeks,
  de kosten en de invulling van eis 1; voor C1 de databron. Anders begint de toets niet.

De voorregistraties laten een paar dingen open, zoals wat "per jaar" precies betekent en
wat er verdubbelt bij dubbele kosten. Hoe die zijn ingevuld, staat in `UITWERKING` in
`eisen.py` en als notitie in het logboek, van vóór de eerste test. Een test bewaakt dat de
code en die notitie gelijk blijven.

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
- **Eis 1 voor een trage regel.** H1 haalt geen 100 trades. Of de regel ook werkt op een
  brede groep andere grondstoffen, beoordeelt deze code niet. Dat oordeel komt apart in het
  logboek (`leg_oordeel_vast`), en tot dan blijft de kluis van H1 dicht.
- **De kosten** zijn schattingen tot er gemeten waarden zijn.

## Wat er nog niet is

- Koersdata en de code die ze ophaalt. De bron voor goud en zilver ligt nog niet vast.
- De invulling van eis 1 voor H1: welke andere grondstoffen, uit welke bron, en wat daar
  als werken telt.
- De handelaar op gevoel (spoor A) en de puntentelling van het duel.
- Grenzen op dagverlies en terugval, en wachten tot de opbrengst van een verkoop is
  afgewikkeld voordat ze in een ander instrument gaat.

## Indeling

```
src/halal_ebt/
  kern.py          koers, waarneming, besluit en vaste JSON
  wereld.py        bewaart alle data, toont per stap wat toen bekend was, voert uit met kosten
  tijdmachine.py   speelt een periode af en legt elk besluit vast
  werker.py        het proces van de strategie, met de struikeldraad
  bewakers.py      de sharia-bewaker en de risicobewaker
  kosten.py        het kostenmodel, ook voor de toets met dubbele kosten
  eisen.py         de zes eisen als één toets: de ontwikkelperiode en de kluis
  husseltest.py    bewijst dat er niets vooruitkijkt
  proeflekken.py   expres ingebouwde lekken en ontsnappingspogingen
  kunstdata.py     kunstmatige koersen, met en zonder patroon
  maatstaven.py    rendement, terugval en het verschil met vasthouden en met toeval
  logboek.py       het logboek
  kluis.py         de kluisjaren en de ene eindtoets
  zelftest.py      de test van de test
  regels/          H1, C1 en de twee tegenstanders
logboek/           het logboek en de voorregistraties
tests/             de tests
```
