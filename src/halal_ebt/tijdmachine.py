"""De tijdmachine: speelt een periode stap voor stap af.

Bij elke stap gebeurt hetzelfde, in deze volgorde:

1. De wereld schuift de klok één stap op en geeft het zicht van dat moment.
2. Het zicht wordt opgeslagen als vingerafdruk in het dossier.
3. De strategie, in een apart proces, stelt een besluit voor.
4. Het besluit wordt vastgelegd in het logbestand.
5. Pas daarna gaat het besluit naar de bewakers en tikt de klok verder.

Een strategie die een taalmodel nodig heeft, geeft bij stap 3 eerst een vraag terug. De
tijdmachine laat die beantwoorden door de modelkamer van deze run en geeft alleen de
antwoorden door. Vraag en antwoorden gaan het logbestand in vóór het besluit. De
strategie komt zo nooit bij het netwerk en het model nooit bij de wereld.

De vingerafdruk van het dossier is een ketting: elke stap bouwt voort op alle stappen
ervoor. Twee runs met dezelfde vingerafdruk op stap n hebben tot en met stap n letter
voor letter hetzelfde gezien. Daarop rust de husseltest.
"""

from __future__ import annotations

import json
import multiprocessing
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Sequence

from .kern import Besluit, Vraag, tekst_naar_tijd, vaste_json, vingerafdruk
from .wereld import Stand, Uitvoering, Wereld
from .werker import laad_strategie, werker


class StrategieFout(RuntimeError):
    """De strategie gaf een fout, een ongeldig besluit of geen antwoord."""


@dataclass
class Uitkomst:
    """Alles wat een run heeft opgeleverd."""

    stappen: list[dict]
    uitvoeringen: list[Uitvoering]
    verloop: list[Stand]
    startkapitaal: float
    meldingen: list[dict] = field(default_factory=list)
    notities: list[dict] = field(default_factory=list)

    @property
    def eindwaarde(self) -> float:
        return self.verloop[-1].waarde if self.verloop else self.startkapitaal

    @property
    def kosten(self) -> float:
        return sum(uitvoering.kosten for uitvoering in self.uitvoeringen)


def _laat_beantwoorden(model, ruw) -> tuple[dict, bytes]:
    """Leg de vraag van een strategie voor aan de modelkamer van deze run.

    Geeft het verslag voor het logbestand terug, en het bericht voor de strategie. Dat
    bericht bevat alleen de teksten van de antwoorden, in volgorde.
    """
    if model is None:
        raise StrategieFout("de strategie vraagt om een taalmodel, maar deze run heeft geen modelkamer")
    try:
        vraag = Vraag.uit_dict(ruw)
    except ValueError as fout:
        raise StrategieFout(f"ongeldige vraag: {fout}") from fout
    verslag = model.beantwoord(vraag)
    teksten = [{"tekst": antwoord.get("tekst")} for antwoord in verslag["antwoorden"]]
    return verslag, vaste_json({"antwoorden": teksten})


class _InDitProces:
    """Alleen voor tegenstanders die geen data bekijken en voor snelle proeven.

    De berichten gaan door dezelfde JSON als bij een apart proces, zodat beide vormen
    letterlijk hetzelfde zien en hetzelfde teruggeven.
    """

    def __init__(self, strategie, model=None):
        self._strategie = strategie
        self._model = model

    def beslis(self, zicht: bytes) -> tuple[Besluit, dict | None]:
        try:
            antwoord = self._strategie.beslis(json.loads(zicht))
            ruw = json.loads(vaste_json(antwoord.als_dict())) if isinstance(antwoord, Vraag) else None
        except Exception as fout:  # noqa: BLE001
            raise StrategieFout(f"de strategie gaf een fout: {fout!r}") from fout
        verslag = None
        if ruw is not None:
            verslag, bericht = _laat_beantwoorden(self._model, ruw)
            try:
                antwoord = self._strategie.verwerk_antwoorden(json.loads(bericht)["antwoorden"])
            except Exception as fout:  # noqa: BLE001
                raise StrategieFout(f"de strategie gaf een fout: {fout!r}") from fout
        try:
            return Besluit.uit_dict(json.loads(vaste_json(antwoord.als_dict()))), verslag
        except Exception as fout:  # noqa: BLE001
            raise StrategieFout(f"de strategie gaf een fout: {fout!r}") from fout

    def sluit(self) -> None:
        pass


class _InApartProces:
    def __init__(
        self, pad: str, instellingen: dict, verboden_paden: Sequence[str], wachttijd: float, model=None
    ):
        self._model = model
        soort = multiprocessing.get_context("spawn")  # een vers proces, zonder het geheugen van de wereld
        self._hier, daar = soort.Pipe()
        self._proces = soort.Process(
            target=werker, args=(daar, pad, dict(instellingen), list(verboden_paden)), daemon=True
        )
        self._proces.start()
        daar.close()
        self._wachttijd = wachttijd
        try:
            self._ontvang()  # wacht tot de strategie geladen is
        except BaseException:
            self.sluit()
            raise

    def _ontvang(self) -> dict:
        try:
            if not self._hier.poll(self._wachttijd):
                self._proces.kill()  # wie niet op tijd antwoordt, krijgt geen tweede kans
                raise StrategieFout(f"geen antwoord van de strategie binnen {self._wachttijd:g} seconden")
            antwoord = json.loads(self._hier.recv_bytes())
        except (EOFError, OSError) as fout:
            raise StrategieFout("het strategieproces is onverwacht gestopt") from fout
        if "fout" in antwoord:
            raise StrategieFout("de strategie gaf een fout:\n" + antwoord["fout"])
        return antwoord

    def _stuur(self, bericht: bytes) -> None:
        try:
            self._hier.send_bytes(bericht)
        except (BrokenPipeError, OSError) as fout:
            raise StrategieFout("het strategieproces is onverwacht gestopt") from fout

    def beslis(self, zicht: bytes) -> tuple[Besluit, dict | None]:
        self._stuur(zicht)
        antwoord = self._ontvang()
        verslag = None
        if "vraag" in antwoord:
            verslag, bericht = _laat_beantwoorden(self._model, antwoord["vraag"])
            self._stuur(bericht)
            antwoord = self._ontvang()
        try:
            return Besluit.uit_dict(antwoord.get("besluit")), verslag
        except ValueError as fout:
            raise StrategieFout(f"ongeldig besluit: {fout}") from fout

    def sluit(self) -> None:
        try:
            self._hier.send_bytes(b"")
        except (BrokenPipeError, OSError):
            pass
        self._proces.join(timeout=5)
        if self._proces.is_alive():
            self._proces.kill()
            self._proces.join(timeout=5)
        self._hier.close()


def speel(
    wereld: Wereld,
    strategie,
    instellingen: dict | None = None,
    *,
    apart_proces: bool = True,
    logpad: str | Path | None = None,
    verboden_paden: Sequence[str] = (),
    stop_na: datetime | None = None,
    wachttijd: float = 120.0,
    model=None,
) -> Uitkomst:
    """Speel de periode van ``wereld`` af met één strategie.

    ``strategie`` is een pad ``"module:Klasse"``. Met ``apart_proces=False`` mag het ook
    een kant-en-klaar object zijn; zo'n run telt niet als bewijs, want het slot van het
    aparte proces ontbreekt. ``verboden_paden`` zijn de mappen met data, die de strategie
    niet mag openen. ``stop_na`` breekt de run af na dat moment.

    ``model`` is de modelkamer voor een strategie die een taalmodel nodig heeft: een
    object met ``beantwoord(vraag)``, dat een verslag teruggeeft met onder
    ``"antwoorden"`` per herhaling een object met de ``"tekst"`` van het antwoord.
    """
    naam = strategie if isinstance(strategie, str) else type(strategie).__name__
    if apart_proces:
        if not isinstance(strategie, str):
            raise ValueError("een strategie in een apart proces geef je op als 'module:Klasse'")
        speler = _InApartProces(strategie, instellingen or {}, verboden_paden, wachttijd, model)
    elif isinstance(strategie, str):
        speler = _InDitProces(laad_strategie(strategie)(**(instellingen or {})), model)
    else:
        speler = _InDitProces(strategie, model)

    logbestand = open(logpad, "a", encoding="utf-8", newline="\n") if logpad is not None else None

    def schrijf(regel: dict) -> None:
        if logbestand is not None:
            logbestand.write(vaste_json(regel).decode("utf-8") + "\n")
            logbestand.flush()

    stappen: list[dict] = []
    ketting = "0" * 64
    try:
        schrijf(
            {
                "soort": "kop",
                "strategie": naam,
                "instellingen": instellingen or {},
                "apart_proces": apart_proces,
                "kosten": wereld.kosten.naam,
                "uitvoerprijs": wereld.uitvoerprijs,
                "startkapitaal": wereld.startkapitaal,
            }
        )
        while True:
            zicht = wereld.volgende()
            if zicht is None:
                break
            if stop_na is not None and tekst_naar_tijd(zicht["nu"]) > stop_na:
                break
            ruw = vaste_json(zicht)
            ketting = vingerafdruk(ketting.encode("ascii"), ruw)
            besluit, verslag = speler.beslis(ruw)
            stap = {"stap": len(stappen), "nu": zicht["nu"], "dossier": ketting, "besluit": besluit.als_dict()}
            if verslag is not None:
                schrijf({"soort": "model", "stap": stap["stap"], "nu": zicht["nu"], "verslag": verslag})
            schrijf({"soort": "besluit", **stap})  # eerst vastleggen
            if verslag is not None:
                stap["model"] = verslag
            stap["oordeel"] = wereld.verwerk(besluit)  # dan pas verder
            schrijf({"soort": "oordeel", "stap": stap["stap"], "oordeel": stap["oordeel"]})
            stappen.append(stap)
    finally:
        speler.sluit()
        if logbestand is not None:
            logbestand.close()

    return Uitkomst(
        stappen=stappen,
        uitvoeringen=list(wereld.uitvoeringen),
        verloop=list(wereld.verloop[: len(stappen)]),
        startkapitaal=wereld.startkapitaal,
        meldingen=list(wereld.meldingen),
        notities=list(wereld.nieuwe_notities),
    )
