"""De tijdmachine: speelt een periode stap voor stap af.

Bij elke stap gebeurt hetzelfde, in deze volgorde:

1. De wereld schuift de klok één stap op en geeft het zicht van dat moment.
2. Het zicht wordt opgeslagen als vingerafdruk in het dossier.
3. De strategie, in een apart proces, stelt een besluit voor.
4. Het besluit wordt vastgelegd in het logbestand.
5. Pas daarna gaat het besluit naar de bewakers en tikt de klok verder.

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

from .kern import Besluit, tekst_naar_tijd, vaste_json, vingerafdruk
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


class _InDitProces:
    """Alleen voor tegenstanders die geen data bekijken en voor snelle proeven.

    De berichten gaan door dezelfde JSON als bij een apart proces, zodat beide vormen
    letterlijk hetzelfde zien en hetzelfde teruggeven.
    """

    def __init__(self, strategie):
        self._strategie = strategie

    def beslis(self, zicht: bytes) -> Besluit:
        try:
            besluit = self._strategie.beslis(json.loads(zicht))
            return Besluit.uit_dict(json.loads(vaste_json(besluit.als_dict())))
        except Exception as fout:  # noqa: BLE001
            raise StrategieFout(f"de strategie gaf een fout: {fout!r}") from fout

    def sluit(self) -> None:
        pass


class _InApartProces:
    def __init__(self, pad: str, instellingen: dict, verboden_paden: Sequence[str], wachttijd: float):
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

    def beslis(self, zicht: bytes) -> Besluit:
        try:
            self._hier.send_bytes(zicht)
        except (BrokenPipeError, OSError) as fout:
            raise StrategieFout("het strategieproces is onverwacht gestopt") from fout
        try:
            return Besluit.uit_dict(self._ontvang().get("besluit"))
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
) -> Uitkomst:
    """Speel de periode van ``wereld`` af met één strategie.

    ``strategie`` is een pad ``"module:Klasse"``. Met ``apart_proces=False`` mag het ook
    een kant-en-klaar object zijn; zo'n run telt niet als bewijs, want het slot van het
    aparte proces ontbreekt. ``verboden_paden`` zijn de mappen met data, die de strategie
    niet mag openen. ``stop_na`` breekt de run af na dat moment.
    """
    naam = strategie if isinstance(strategie, str) else type(strategie).__name__
    if apart_proces:
        if not isinstance(strategie, str):
            raise ValueError("een strategie in een apart proces geef je op als 'module:Klasse'")
        speler = _InApartProces(strategie, instellingen or {}, verboden_paden, wachttijd)
    elif isinstance(strategie, str):
        speler = _InDitProces(laad_strategie(strategie)(**(instellingen or {})))
    else:
        speler = _InDitProces(strategie)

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
            besluit = speler.beslis(ruw)
            stap = {"stap": len(stappen), "nu": zicht["nu"], "dossier": ketting, "besluit": besluit.als_dict()}
            schrijf({"soort": "besluit", **stap})  # eerst vastleggen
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
