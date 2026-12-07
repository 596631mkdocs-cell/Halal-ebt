"""De handelaar op gevoel als strategie in de tijdmachine.

Op elke handelsdag van zijn markt stelt hij één vraag: de vaste opdracht met het dossier
van dat moment, ``herhalingen`` keer. De antwoorden komen terug als tekst. Daarvan maakt
hij één besluit, volgens de vaste afspraken in ``samenvoegen``.

Hij kent zelf geen model, geen sleutel en geen netwerk. Hij geeft een ``Vraag`` terug en
de tijdmachine zorgt voor de rest. Wat hij in het dossier zet, is alleen wat de wereld
hem tot nu toe heeft opgestuurd.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta

from ..kern import MAX_HERHALINGEN, Besluit, Vraag, tekst_naar_tijd
from ..regels import Regel
from .dossier import LAATSTE_BESLUITEN, OPDRACHT, stel_op
from .formulier import lees_of_niets
from .samenvoegen import HERHALINGEN, voeg_samen

DREMPEL = 0.10  # een wijziging kleiner dan 10 punten wordt niet uitgevoerd
_SPELING = 1e-9


class Gevoelshandelaar(Regel):
    """Eén markt, één besluit per handelsdag, op het oordeel van een taalmodel.

    ``markt`` is de regel achter "Markt:" in het dossier, bijvoorbeeld ``"goud, in euro"``.
    Met ``markt=None`` krijgt het model een blind dossier: geen naam en geen datums.
    ``kosten_per_kant`` en ``wachtdagen`` staan in het dossier zoals ze in de wereld gelden.
    """

    def __init__(
        self,
        instrument: str,
        markt: str | None,
        kosten_per_kant: float,
        wachtdagen: int = 0,
        drempel: float = DREMPEL,
        herhalingen: int = HERHALINGEN,
    ):
        super().__init__()
        if not 0.0 <= kosten_per_kant < 1.0:
            raise ValueError("kosten_per_kant is een deel van het bedrag, tussen 0 en 1")
        if not 0.0 <= drempel <= 1.0:
            raise ValueError("de drempel ligt tussen 0 en 1")
        if not isinstance(herhalingen, int) or isinstance(herhalingen, bool) or not 1 <= herhalingen <= MAX_HERHALINGEN:
            raise ValueError(f"herhalingen ligt tussen 1 en {MAX_HERHALINGEN}")
        if not isinstance(wachtdagen, int) or isinstance(wachtdagen, bool) or wachtdagen < 0:
            raise ValueError("wachtdagen is een aantal handelsdagen")
        self.instrument = instrument
        self.markt = markt
        self.kosten_per_kant = kosten_per_kant
        self.wachtdagen = wachtdagen
        self.drempel = drempel
        self.herhalingen = herhalingen
        self._besluiten: list[tuple[date, float | None]] = []  # nieuw naar oud
        self._open: tuple[date, float] | None = None  # de dag en de positie van de vraag die uitstaat

    def besluit(self, nu: datetime, zicht: dict):
        if not zicht["koersen"].get(self.instrument):
            return Besluit()  # geen nieuwe koers van deze markt: geen handelsdag, dus geen vraag

        # Een dagkoers hoort bij de dag waarop hij loopt. Een kaars die om middernacht
        # sluit, is dus van de dag ervoor.
        per_dag: dict[date, float] = {}
        for koers in self.koersen[self.instrument]:
            per_dag[(tekst_naar_tijd(koers["tijd"]) - timedelta(seconds=1)).date()] = koers["slot"]
        sloten = sorted(per_dag.items())
        vandaag, slot = sloten[-1]

        waarde = self.rekening["waarde"]
        belegd = self.rekening["stuks"].get(self.instrument, 0.0) * slot
        positie = min(1.0, max(0.0, belegd / waarde)) if waarde > 0 else 0.0

        self._open = (vandaag, positie)
        dossier = stel_op(
            sloten,
            markt=self.markt,
            kosten_per_kant=self.kosten_per_kant,
            positie=positie,
            laatste_besluiten=self._besluiten,
            wachtdagen=self.wachtdagen,
        )
        return Vraag(OPDRACHT, dossier, self.herhalingen)

    def verwerk_antwoorden(self, antwoorden: list[dict]) -> Besluit:
        """Maak van de teruggekomen antwoorden één besluit."""
        if self._open is None:
            raise RuntimeError("er staat geen vraag uit waar deze antwoorden bij horen")
        vandaag, positie = self._open
        self._open = None

        formulieren = []
        for antwoord in list(antwoorden)[: self.herhalingen]:
            tekst = antwoord.get("tekst") if isinstance(antwoord, dict) else None
            formulieren.append(lees_of_niets(tekst)[0] if isinstance(tekst, str) else None)
        formulieren += [None] * (self.herhalingen - len(formulieren))
        samen = voeg_samen(formulieren)

        self._besluiten.insert(0, (vandaag, samen.positie))
        del self._besluiten[LAATSTE_BESLUITEN:]

        if samen.positie is None:
            return Besluit(reden=samen.uitleg)
        verschil = abs(samen.positie - positie)
        if verschil < self.drempel - _SPELING:
            return Besluit(
                reden=(
                    f"gevraagd {samen.positie:.0%}, nu {positie:.0%}: een wijziging onder "
                    f"{self.drempel:.0%} wordt niet uitgevoerd [{samen.uitleg}]"
                ),
                zekerheid=samen.zekerheid,
                weerlegging=samen.weerlegging,
            )
        return Besluit(
            doel={self.instrument: samen.positie},
            reden=f"{samen.reden} [{samen.uitleg}]",
            zekerheid=samen.zekerheid,
            weerlegging=samen.weerlegging,
        )
