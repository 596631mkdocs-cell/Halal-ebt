"""De toets op echte koersen draaien, vanaf de opdrachtregel.

    PYTHONPATH=src python -m halal_ebt.toets C1 [map met data, standaard data]
    PYTHONPATH=src python -m halal_ebt.toets H1 [map met data, standaard data]
    PYTHONPATH=src python -m halal_ebt.toets H2 [map met data, standaard data]

Elke variant komt vooraf in het logboek, de uitkomst erachteraan. Alleen de
ontwikkeltoets (en voor H1 daarna de groepstoets voor eis 1, als die mag); de
kluistoets draait apart en één keer. Voor H2 blijft eis 1 open: een groepstoets voor
paren bestaat nog niet en komt er alleen als H2 de rest haalt.
"""

from __future__ import annotations

import sys
from pathlib import Path

from .bewakers import ShariaBewaker
from .eisen import C1, H1, H2, Speelveld, ToetsGeweigerd, groepstoets, ontwikkeltoets
from .kern import leden
from .laders import WISDOMTREE_GROEP, kraken_dagkoersen, wisdomtree_dagkoersen, wisdomtree_groep
from .logboek import Logboek

PLANNEN = {"C1": C1, "H1": H1, "H2": H2}
H1_AFWIKKELING = 2  # handelsdagen, zie regel 4 van H1
H2_AFWIKKELING = 2  # handelsdagen, zie regel 4 van H2: ook de koop na een verkoop wacht daarop


def speelveld(hypothese: str, map_: Path) -> Speelveld:
    verboden = [str(map_.resolve())]
    if hypothese == "C1":
        return Speelveld(kraken_dagkoersen(map_), kosten=C1.kosten, verboden_paden=verboden)
    if hypothese == "H1":
        bewaker = ShariaBewaker(set(H1.instrumenten), afwikkel_koersen=H1_AFWIKKELING)
        return Speelveld(
            wisdomtree_dagkoersen(map_), kosten=H1.kosten, uitvoerprijs="slot", sharia=bewaker, verboden_paden=verboden
        )
    if hypothese == "H2":
        metalen = sorted({naam for paar in H2.instrumenten for naam in leden(paar)})
        bewaker = ShariaBewaker(set(metalen), afwikkel_koersen=H2_AFWIKKELING, opbrengst_afwachten=True)
        return Speelveld(
            wisdomtree_dagkoersen(map_, metalen),
            kosten=H2.kosten,
            uitvoerprijs="slot",
            sharia=bewaker,
            verboden_paden=verboden,
        )
    raise ValueError(f"geen speelveld voor {hypothese}")


def groepsveld_h1(map_: Path) -> Speelveld:
    """Dezelfde omstandigheden als voor goud en zilver; alleen de bewaker laat de groep toe."""
    bewaker = ShariaBewaker(set(WISDOMTREE_GROEP), afwikkel_koersen=H1_AFWIKKELING)
    return Speelveld(
        wisdomtree_groep(map_), kosten=H1.kosten, uitvoerprijs="slot", sharia=bewaker,
        verboden_paden=[str(map_.resolve())],
    )


def main(argumenten: list[str]) -> int:
    if not argumenten or argumenten[0] not in PLANNEN:
        print(__doc__)
        return 2
    plan = PLANNEN[argumenten[0]]
    map_ = Path(argumenten[1] if len(argumenten) > 1 else "data")
    veld, logboek = speelveld(plan.hypothese, map_), Logboek("logboek/logboek.jsonl")
    for instrument in plan.instrumenten:
        print(ontwikkeltoets(plan, instrument, veld, logboek, logmap="runs").als_tekst(), flush=True)
        print()
    if plan is H1:
        try:
            print(groepstoets(H1, groepsveld_h1(map_), logboek, logmap="runs").als_tekst(), flush=True)
        except ToetsGeweigerd as reden:
            print(f"Groepstoets niet gedraaid: {reden}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
