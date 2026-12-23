"""Tickets 30–32: the statistics page of a Pack List, to find ways to make the list better."""

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

from gear.models import GearItem

from .models import Trek, TrekEntry
from .weights import summarize, target_gap

HEAVIEST = 10
SMALL_GRAMS = 50
MIN_UNUSED = 2


@dataclass
class Row:
    """An Entry with its weight (quantity × weight) and its share of Base Weight."""

    entry: object
    grams: int
    share: int


@dataclass
class SmallStuff:
    rows: list
    grams: int
    share: int


@dataclass
class Swap:
    """Ticket 31: a lighter Gear Item that replaces the Gear Item of an Entry."""

    entry: object
    item: object
    saved: int  # grams, for the Entry's whole quantity

    @property
    def free(self):
        return self.item.status == GearItem.Status.OWNED

    @property
    def cost(self):
        return None if self.free else self.item.price

    @property
    def cost_per_100g(self):
        if self.cost is None:
            return None
        return (self.cost * 100 / self.saved).quantize(Decimal("0.01"), ROUND_HALF_UP)


@dataclass
class Problems:
    zero_weight: list = field(default_factory=list)  # Entries
    retired: list = field(default_factory=list)  # Entries
    more_than_owned: list = field(default_factory=list)  # [(Gear Item, quantity taken)]
    both_in_list: list = field(default_factory=list)  # [(Gear Item, the Gear Item that replaces it)]
    swap_without_price: list = field(default_factory=list)  # Wishlist Gear Items

    @property
    def count(self):
        return (len(self.zero_weight) + len(self.retired) + len(self.more_than_owned) + len(self.both_in_list)
                + len(self.swap_without_price))


@dataclass
class Unused:
    """An Entry whose Gear Item stayed in the pack on most Treks: of those where the User marked what they did not use."""

    entry: object
    times: int  # Treks it was not used on
    treks: int  # Treks it went on


@dataclass
class Statistics:
    entries: list
    summary: object
    target: object
    owned_today: int | None  # Base Weight without Wishlist Gear Items, when the list holds any
    heaviest: list
    small: SmallStuff
    problems: Problems
    swaps: list
    unused: list
    came_back: bool  # a Done Trek came from this list

    @property
    def suggestions(self):
        """The count shown on the editor's Statistics button."""
        return len(self.swaps) + self.problems.count


def _entries(pack_list):
    return list(pack_list.entries.select_related("gear_item__category"))


def _share(grams, base):
    return round(100 * grams / base) if base else 0


def _problems(entries):
    problems = Problems()
    taken = {}
    for e in entries:
        item = e.gear_item
        if item.weight_grams == 0:
            problems.zero_weight.append(e)
        if item.status == GearItem.Status.RETIRED:
            problems.retired.append(e)
        if item.status == GearItem.Status.OWNED:
            taken[item] = taken.get(item, 0) + e.quantity
    problems.more_than_owned = sorted(((i, n) for i, n in taken.items() if n > i.quantity_owned),
                                      key=lambda pair: pair[0].name.lower())
    return problems


def swap_candidates(pack_list, gear_ids):
    """Non-Retired Gear Items of the owner that replace one of these Gear Items."""
    return (pack_list.owner.gear_items.filter(replaces_id__in=gear_ids).exclude(status=GearItem.Status.RETIRED)
            .select_related("category").order_by("name"))


def _swaps(pack_list, entries, problems):
    listed = {e.gear_item_id: e.gear_item for e in entries}
    by_replaced = {}
    for c in swap_candidates(pack_list, listed):
        if c.pk in listed:
            problems.both_in_list.append((listed[c.replaces_id], c))
        else:
            by_replaced.setdefault(c.replaces_id, []).append(c)
    swaps = [Swap(e, c, (e.gear_item.weight_grams - c.weight_grams) * e.quantity)
             for e in entries for c in by_replaced.get(e.gear_item_id, [])
             if c.weight_grams < e.gear_item.weight_grams]
    swaps.sort(key=lambda s: (-s.saved, s.item.name.lower()))
    problems.swap_without_price = list({s.item.pk: s.item for s in swaps if not s.free and s.item.price is None}
                                       .values())
    return swaps


def _unused(pack_list, entries):
    """What went along and was not used, the heaviest first: not used at least twice, and half of the times.

    Marking is optional, so a Trek where nothing is marked says nothing: it is not counted. Nor does it matter
    how old an Entry is, since each Gear Item is counted on the Treks it went on.
    """
    marked = TrekEntry.objects.filter(unused=True, trek__source_pack_list=pack_list, trek__status=Trek.Status.DONE)
    carried, used = {}, {}
    for trek, gear, unused in (TrekEntry.objects.filter(trek__in=marked.values("trek"))
                               .values_list("trek_id", "gear_item_id", "unused")):
        carried.setdefault(gear, set()).add(trek)
        if not unused:  # of two Entries of a Gear Item, one used is enough
            used.setdefault(gear, set()).add(trek)
    found = []
    for e in {e.gear_item_id: e for e in reversed(entries)}.values():  # the first Entry of each Gear Item
        treks = len(carried.get(e.gear_item_id, ()))
        times = treks - len(used.get(e.gear_item_id, ()))
        if times >= MIN_UNUSED and 2 * times >= treks:
            found.append(Unused(e, times, treks))
    return sorted(found, key=lambda u: (-u.entry.weight_grams(), u.entry.gear_item.name.lower()))


def pack_list_statistics(pack_list):
    entries = _entries(pack_list)
    problems = _problems(entries)
    summary = summarize(entries)
    base = [Row(e, e.weight_grams(), _share(e.weight_grams(), summary.base)) for e in entries if e.is_base]
    base.sort(key=lambda r: (-r.grams, r.entry.gear_item.name.lower()))
    small = [r for r in base if 0 < r.grams < SMALL_GRAMS]
    small_grams = sum(r.grams for r in small)
    has_wishlist = any(e.gear_item.status == GearItem.Status.WISHLIST for e in entries)
    return Statistics(
        entries=entries,
        summary=summary,
        target=target_gap(summary.base, pack_list.target_base_weight_grams),
        owned_today=summarize(e for e in entries if e.gear_item.status != GearItem.Status.WISHLIST).base
        if has_wishlist else None,
        heaviest=base[:HEAVIEST],
        small=SmallStuff(rows=small, grams=small_grams, share=_share(small_grams, summary.base)),
        problems=problems,
        swaps=_swaps(pack_list, entries, problems),
        unused=_unused(pack_list, entries),
        came_back=pack_list.treks.filter(status=Trek.Status.DONE).exists(),
    )


@dataclass
class Hint:
    """What to look at on an Entry: the Swap that saves the most, or that it often stays in the pack."""

    swap: object = None
    unused: object = None


def hints(pack_list, entries):
    """{entry id: Hint}, for the Entries of a Pack List with something to look at."""
    found = {}
    for s in _swaps(pack_list, entries, Problems()):
        found.setdefault(s.entry.pk, Hint(swap=s))
    for u in _unused(pack_list, entries):
        found.setdefault(u.entry.pk, Hint()).unused = u
    return found


def suggestion_count(pack_list):
    """The count on the editor's Statistics button, without the work the Treks take."""
    entries = _entries(pack_list)
    problems = _problems(entries)
    return len(_swaps(pack_list, entries, problems)) + problems.count

