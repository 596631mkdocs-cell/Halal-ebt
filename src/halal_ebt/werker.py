"""Het proces waarin een strategie draait: gescheiden van de wereld en van de toekomst.

De strategie krijgt hier alleen wat de wereld per stap opstuurt. Daarbovenop ligt een
struikeldraad: wie tijdens een replay het netwerk op wil, een ander programma wil
starten of de databestanden wil openen, laat de run stoppen met een foutmelding.

De struikeldraad is een vangnet tegen vergissingen, geen kluis tegen kwade opzet.
"""

from __future__ import annotations

import importlib
import json
import os
import sys
import traceback

from .kern import Besluit, Vraag, vaste_json

_VERBODEN = (
    "socket.",  # geen netwerk
    "subprocess.",  # geen andere programma's
    "os.system",
    "os.exec",
    "os.fork",
    "os.forkpty",
    "os.posix_spawn",
    "os.spawn",
    "os.startfile",
    "urllib.Request",
    "http.client.",
    "ftplib.",
    "smtplib.",
)


class Lek(RuntimeError):
    """De strategie probeerde iets dat tijdens een replay verboden is."""


def laad_strategie(pad: str):
    """Zoek een strategie op als ``pakket.module:Klasse``."""
    module_naam, scheiding, klasse_naam = pad.partition(":")
    if not scheiding or not module_naam or not klasse_naam:
        raise ValueError(f"een strategie geef je op als 'module:Klasse', kreeg {pad!r}")
    return getattr(importlib.import_module(module_naam), klasse_naam)


def zet_struikeldraad(verboden_paden: list[str]) -> None:
    """Verbied netwerk, andere programma's en de opgegeven mappen voor de rest van dit proces."""
    mappen = tuple(os.path.realpath(pad) for pad in verboden_paden)

    def haak(gebeurtenis: str, argumenten) -> None:
        if gebeurtenis.startswith(_VERBODEN):
            raise Lek(f"verboden tijdens een replay: {gebeurtenis}")
        if gebeurtenis in ("open", "sqlite3.connect") and mappen and argumenten:
            doel = argumenten[0]
            if isinstance(doel, (str, bytes, os.PathLike)):
                echt = os.path.realpath(os.fsdecode(doel))
                if any(echt == map_ or echt.startswith(map_ + os.sep) for map_ in mappen):
                    raise Lek(f"verboden tijdens een replay: het databestand {echt} openen")

    sys.addaudithook(haak)


def werker(verbinding, pad: str, instellingen: dict, verboden_paden: list[str]) -> None:
    """De lus van het strategieproces: zicht ontvangen, besluit terugsturen."""
    try:
        # Eerst de struikeldraad, dan pas de strategie: ook wie bij het opstarten al naar
        # de data of naar buiten grijpt, wordt tegengehouden.
        zet_struikeldraad(verboden_paden)
        strategie = laad_strategie(pad)(**instellingen)
        verbinding.send_bytes(vaste_json({"klaar": True}))
        while True:
            bericht = verbinding.recv_bytes()
            if not bericht:  # een leeg bericht betekent: klaar
                break
            besluit = strategie.beslis(json.loads(bericht))
            if isinstance(besluit, Vraag):
                # De strategie mag het netwerk niet op. Ze geeft haar vraag terug aan de
                # tijdmachine en krijgt alleen de antwoorden te zien.
                verbinding.send_bytes(vaste_json({"vraag": besluit.als_dict()}))
                antwoord = verbinding.recv_bytes()
                if not antwoord:
                    break
                besluit = strategie.verwerk_antwoorden(json.loads(antwoord)["antwoorden"])
            if not isinstance(besluit, Besluit):
                raise TypeError(f"beslis() moet een Besluit teruggeven, kreeg {type(besluit).__name__}")
            verbinding.send_bytes(vaste_json({"besluit": besluit.als_dict()}))
    except EOFError:
        pass  # de wereld is gestopt
    except BaseException:  # noqa: BLE001 - de fout gaat naar de wereld, die de run afbreekt
        try:
            verbinding.send_bytes(vaste_json({"fout": traceback.format_exc()}))
        except Exception:  # noqa: BLE001
            pass
    finally:
        verbinding.close()
