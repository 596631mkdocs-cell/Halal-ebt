"""C1: momentum per week, long of contant.

De regel, zoals vastgelegd in ``logboek/voorregistraties/C1-weekmomentum-bitcoin-ether.md``:

    Elke week op de weekgrens (zondag 24:00 UTC): is het rendement over de afgelopen
    week positief? Dan de komende week volledig belegd, anders volledig contant.

De bevinding komt uit Liu en Tsyvinski (2018). Het artikel geeft geen handelsregel;
deze regel is van ons en draagt de datum van het logboek.
"""

from __future__ import annotations

from bisect import bisect_right
from datetime import datetime, timedelta

from ..kern import UTC, Besluit, tekst_naar_tijd
from . import Regel


def _weekgrens(moment: datetime) -> datetime:
    """De laatste maandag 00:00 UTC op of vóór dit moment."""
    moment = moment.astimezone(UTC)
    middernacht = datetime(moment.year, moment.month, moment.day, tzinfo=UTC)
    return middernacht - timedelta(days=moment.weekday())


class WeekMomentum(Regel):
    """Bedoeld voor markten die zeven dagen per week handelen.

    Valt er precies op de weekgrens geen koers, dan valt het besluit bij de eerste koers
    daarna, met het slot van op of vóór de grens. Ligt dat slot meer dan ``max_gat_uren``
    vóór de grens, dan is er die week geen besluit.
    """

    def __init__(self, instrument: str, weken: int = 1, max_gat_uren: float = 24.0):
        super().__init__()
        if weken < 1:
            raise ValueError("weken moet minstens 1 zijn")
        self.instrument = instrument
        self.weken = weken
        self._max_gat = timedelta(hours=max_gat_uren)
        self._tijden: list[datetime] = []
        self._sloten: list[float] = []
        self._beslist: datetime | None = None

    def besluit(self, nu, zicht) -> Besluit:
        nieuwe = zicht["koersen"].get(self.instrument)
        if not nieuwe:
            return Besluit()
        for koers in nieuwe:
            self._tijden.append(tekst_naar_tijd(koers["tijd"]))
            self._sloten.append(koers["slot"])

        grens = _weekgrens(self._tijden[-1])
        if self._beslist is not None and grens <= self._beslist:
            return Besluit()
        self._beslist = grens

        eind = self._slot_op(grens)
        begin = self._slot_op(grens - timedelta(weeks=self.weken))
        if eind is None or begin is None:
            return Besluit(reden="te weinig of onvolledige geschiedenis voor deze week")
        rendement = eind / begin - 1.0
        belegd = rendement > 0
        return Besluit(
            doel={self.instrument: 1.0 if belegd else 0.0},
            reden=(
                f"{self.weken} week tot {grens:%Y-%m-%d}: rendement {rendement:+.2%}, "
                f"dus {'belegd' if belegd else 'contant'}"
            ),
        )

    def _slot_op(self, moment: datetime) -> float | None:
        """Het laatste slot op of vóór dit moment, mits dat niet te oud is."""
        plek = bisect_right(self._tijden, moment) - 1
        if plek < 0 or moment - self._tijden[plek] > self._max_gat:
            return None
        return self._sloten[plek]
