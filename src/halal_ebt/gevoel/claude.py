"""De aansluiting op de Claude API: het echte model achter de modelkamer.

Dit is de enige module die het netwerk op gaat en de enige die een sleutel leest. Ze
draait in het hoofdproces, nooit in het proces van een strategie. De officiële SDK is
een optionele afhankelijkheid (``pip install anthropic``); wie geen echt model
aanroept, heeft hem niet nodig.

Per vraag gaan er ``herhalingen`` losse aanroepen uit, elk met precies dezelfde prompt:
de opdracht als systeemtekst en het dossier als het enige bericht. Er gaan geen
voorbeelden, geen gereedschap en geen eerdere antwoorden mee. De eerste aanroep zet de
prompt in de cache; de andere beginnen pas daarna en lezen hem daaruit.

Geen antwoord, maar de run gaat door en de positie blijft staan: een storing, drukte,
een time-out, een limiet, een leeg tegoed, een weigering of een antwoord zonder tekst.
De run stopt: bij een verkeerde sleutel, een onbekend model of een aanvraag die de API
afkeurt. Dat zijn fouten in de opzet en die moeten opvallen.

Een model dat weigert krijgt geen vervanger. Wie meedoet is één bepaald model; een
antwoord van een ander model zou de meting vervuilen.
"""

from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor

from ..kern import Vraag
from .kostenteller import TARIEVEN, Verbruik
from .model import Antwoord, bovengrens_tokens

SLEUTELNAAM = "DUEL_CLAUDE_KEY"  # met opzet niet de standaardnaam: alleen deze module mag hem gebruiken
INSPANNINGEN = ("low", "medium", "high", "xhigh", "max")
STANDAARD = {  # het denkniveau dat een model kiest als je niets opgeeft
    "claude-haiku-5-5": "medium",
    "claude-sonnet-5-5": "high",
    "claude-opus-5-5": "medium",
    "claude-fable-5-2": "high",
}
_OPZETFOUT = (400, 401, 403, 404, 413, 422)  # de aanvraag of de sleutel deugt niet
_NIETS_GEREKEND = (402, 429)  # geweigerd vóór het model begon: tegoed op of limiet bereikt


class ClaudeModel:
    """Eén model van Anthropic op één denkniveau.

    ``inspanning`` is het denkniveau (``effort``); ``None`` laat de keuze aan het model.
    ``tegelijk`` is het aantal herhalingen dat na de eerste naast elkaar loopt. Met
    ``client`` geef je een eigen client van de SDK mee; anders wordt er een gemaakt met
    de sleutel uit de omgevingsvariabele ``DUEL_CLAUDE_KEY``.
    """

    def __init__(self, naam: str, *, inspanning: str | None = None, tegelijk: int = 4, client=None):
        if naam not in TARIEVEN:
            raise ValueError(f"geen tarief bekend voor model {naam!r}")
        if inspanning is not None and inspanning not in INSPANNINGEN:
            raise ValueError(f"het denkniveau is een van {', '.join(INSPANNINGEN)}, kreeg {inspanning!r}")
        if not isinstance(tegelijk, int) or isinstance(tegelijk, bool) or tegelijk < 1:
            raise ValueError("tegelijk is minstens 1")
        self.naam = naam
        self.inspanning = inspanning
        self.tegelijk = tegelijk
        if client is None:
            import anthropic

            sleutel = os.environ.get(SLEUTELNAAM)
            if not sleutel:
                raise RuntimeError(
                    f"de omgevingsvariabele {SLEUTELNAAM} ontbreekt: zonder sleutel kan er geen model gevraagd worden"
                )
            client = anthropic.Anthropic(api_key=sleutel, max_retries=4)
        self._client = client

    def prompt_tokens(self, vraag: Vraag) -> int:
        return bovengrens_tokens(vraag)

    def stel(self, vraag: Vraag, max_uitvoer: int) -> list[Antwoord]:
        eerste = self._een(vraag, max_uitvoer)  # deze schrijft de cache
        rest = vraag.herhalingen - 1
        if rest == 0:
            return [eerste]
        with ThreadPoolExecutor(max_workers=min(self.tegelijk, rest)) as groep:
            overige = list(groep.map(lambda _: self._een(vraag, max_uitvoer), range(rest)))
        return [eerste, *overige]

    def _een(self, vraag: Vraag, max_uitvoer: int) -> Antwoord:
        import anthropic

        dossier = {"type": "text", "text": vraag.dossier}
        if vraag.herhalingen > 1:
            # De herhalingen lezen de prompt uit de cache. Een vraag die maar één keer
            # gesteld wordt, heeft daar niets aan en zou alleen de toeslag betalen.
            dossier["cache_control"] = {"type": "ephemeral"}
        aanvraag = {
            "model": self.naam,
            "max_tokens": max_uitvoer,
            "system": [{"type": "text", "text": vraag.opdracht}],
            "messages": [{"role": "user", "content": [dossier]}],
        }
        if self.inspanning is not None:
            aanvraag["output_config"] = {"effort": self.inspanning}

        # Is onbekend wat een mislukte aanroep kostte, dan gaat het hoogste bedrag het
        # kasboek in. Zo staat het kasboek nooit lager dan de rekening.
        onbekend = Verbruik(cache_geschreven=bovengrens_tokens(vraag), uitvoer=max_uitvoer)
        try:
            with self._client.messages.stream(**aanvraag) as stroom:
                bericht = stroom.get_final_message()
        except anthropic.APIStatusError as fout:
            if fout.status_code in _OPZETFOUT:
                raise
            soort = f"geen antwoord: {type(fout).__name__} ({fout.status_code})"
            if fout.status_code in _NIETS_GEREKEND:
                return Antwoord(None, Verbruik(), soort)
            return Antwoord(None, onbekend, soort + "; verbruik onbekend, bovengrens geboekt")
        except anthropic.APIConnectionError as fout:
            return Antwoord(None, onbekend, f"geen antwoord: {type(fout).__name__}; verbruik onbekend, bovengrens geboekt")

        verbruik = Verbruik(
            invoer=bericht.usage.input_tokens,
            cache_geschreven=bericht.usage.cache_creation_input_tokens or 0,
            cache_gelezen=bericht.usage.cache_read_input_tokens or 0,
            uitvoer=bericht.usage.output_tokens,
        )
        tekst = "".join(blok.text for blok in bericht.content if blok.type == "text").strip() or None
        opmerkingen = []
        if bericht.stop_reason == "refusal":
            tekst = None
            opmerkingen.append("geweigerd")
        elif bericht.stop_reason != "end_turn":
            opmerkingen.append(f"gestopt op {bericht.stop_reason}")
        if tekst is None and bericht.stop_reason != "refusal":
            opmerkingen.append("geen tekst")
        if bericht.model != self.naam:
            opmerkingen.append(f"model in het antwoord: {bericht.model}")
        return Antwoord(tekst, verbruik, "; ".join(opmerkingen), kenmerk=bericht.id)
