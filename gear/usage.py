"""Ticket 15: Usage, counted from Done Treks only."""

from dataclasses import dataclass, field
from decimal import Decimal


@dataclass
class Usage:
    treks: int = 0
    nights: int = 0
    km: Decimal = Decimal(0)
    _seen: set = field(default_factory=set, repr=False)

    def add(self, trek_id, nights, km):
        if trek_id in self._seen:  # several Entries of one Gear Item in a Trek count once
            return
        self._seen.add(trek_id)
        self.treks += 1
        self.nights += nights
        if km is not None:
            self.km += km


def _done_entries(user):
    from packing.models import TrekEntry, Trek

    return (TrekEntry.objects.filter(trek__owner=user, trek__status=Trek.Status.DONE)
            .values_list("gear_item_id", "trek_id", "trek__start_date", "trek__end_date", "trek__distance_km"))


def usage_by_gear_item(user):
    """{gear item id: Usage}"""
    usage = {}
    for item_id, trek_id, start, end, km in _done_entries(user):
        usage.setdefault(item_id, Usage()).add(trek_id, (end - start).days, km)
    return usage


def done_treks_summary(user):
    from packing.models import Trek

    treks = list(user.treks.filter(status=Trek.Status.DONE))
    return {
        "count": len(treks),
        "nights": sum(t.nights for t in treks),
        "km": sum((t.distance_km for t in treks if t.distance_km is not None), Decimal(0)),
    }


def was_on_a_done_trek(item):
    from packing.models import Trek, TrekEntry

    return TrekEntry.objects.filter(gear_item=item, trek__status=Trek.Status.DONE).exists()
