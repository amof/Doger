"""Ticket 15: Usage, counted from Done Treks only."""

from dataclasses import dataclass, field
from decimal import Decimal

from .models import Trek, TrekEntry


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


def _usage(**of):
    usage = {}
    for item_id, trek_id, start, end, km in (
            TrekEntry.objects.filter(trek__status=Trek.Status.DONE, **of)
            .values_list("gear_item_id", "trek_id", "trek__start_date", "trek__end_date", "trek__distance_km")):
        usage.setdefault(item_id, Usage()).add(trek_id, (end - start).days, km)
    return usage


def usage_by_gear_item(user):
    """{gear item id: Usage}"""
    return _usage(trek__owner=user)


def usage_of(item):
    """That of one Gear Item, or None when it went on no Done Trek."""
    return _usage(gear_item=item).get(item.pk)


def was_on_a_done_trek(item):

    return TrekEntry.objects.filter(gear_item=item, trek__status=Trek.Status.DONE).exists()
