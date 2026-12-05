"""De toets op echte koersen draaien, vanaf de opdrachtregel.

    PYTHONPATH=src python -m halal_ebt.toets C1 [map met data, standaard data]

Elke variant komt vooraf in het logboek, de uitkomst erachteraan. Alleen de
ontwikkeltoets; de kluistoets draait apart en één keer.
"""

from __future__ import annotations

import sys
from pathlib import Path

from .eisen import C1, Speelveld, ontwikkeltoets
from .laders import kraken_dagkoersen
from .logboek import Logboek

PLANNEN = {"C1": C1}


def speelveld(hypothese: str, map_: Path) -> Speelveld:
    if hypothese == "C1":
        return Speelveld(kraken_dagkoersen(map_), kosten=C1.kosten, verboden_paden=[str(map_.resolve())])
    raise ValueError(f"geen speelveld voor {hypothese}")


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
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
