"""Ticket 21: the statistics on a User's Profile."""

from dataclasses import dataclass
from decimal import Decimal

from django.utils import timezone

from gear.models import GearItem
from packing.models import Trek
from packing.usage import usage_by_gear_item

HIGHLIGHTS = 5


@dataclass
class Year:
    year: int
    treks: int = 0
    nights: int = 0
    km: Decimal = Decimal(0)


def _value(items):
    return sum(((i.price or 0) * i.quantity_owned for i in items), Decimal(0))


def profile_statistics(user):

    items = list(user.gear_items.select_related("category"))
    owned = [i for i in items if i.status == GearItem.Status.OWNED]
    wishlist = [i for i in items if i.status == GearItem.Status.WISHLIST]
    usage = usage_by_gear_item(user)

    treks = list(user.treks.filter(status=Trek.Status.DONE))
    planned = user.treks.filter(status=Trek.Status.PLANNED)
    upcoming = planned.filter(start_date__gte=timezone.localdate()).order_by("start_date", "pk").first()
    years = {}
    for t in treks:
        y = years.setdefault(t.start_date.year, Year(t.start_date.year))
        y.treks += 1
        y.nights += t.nights
        if t.distance_km is not None:
            y.km += t.distance_km

    used = [(i, usage[i.pk]) for i in items if i.pk in usage]
    return {
        "inventory": {
            "owned": len(owned),
            "weight_grams": sum(i.total_weight_grams for i in owned),
            "value": _value(owned),
            "wishlist": len(wishlist),
            "wishlist_value": _value(wishlist),
        },
        "activity": {
            "treks": len(treks),
            "nights": sum(y.nights for y in years.values()),
            "km": sum((y.km for y in years.values()), Decimal(0)),
            "years": sorted(years.values(), key=lambda y: -y.year),
            "planned": planned.count(),
            "upcoming": upcoming,
        },
        "most_used": sorted(used, key=lambda iu: (-iu[1].nights, -iu[1].treks, iu[0].name.lower()))[:HIGHLIGHTS],
        "heaviest": sorted(owned, key=lambda i: (-i.weight_grams, i.name.lower()))[:HIGHLIGHTS],
        # Heaviest first: the ones most worth leaving at home or selling. Before any Done Trek it would be everything.
        "never_used": sorted((i for i in owned if i.pk not in usage), key=lambda i: (-i.weight_grams, i.name.lower()))
        if treks else [],
    }
