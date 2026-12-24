"""The Contents of a Pack List or Trek: its Entries, taken together. Every change to them is made here.

Until the day after it starts, a Trek has the Contents of its Pack List (ADR 0006): its Entries are rows of its
own, kept equal to the list's. So each change to a list, here, ends with its Treks following it, once, in the same
transaction. Code that writes the Entries of a list by itself leaves those Treks behind; the tests refuse it
(see conftest.py). Two changes come from elsewhere: gear that is Retired, or no longer (signals.py), and the dates
or the list of a Trek (follow).
"""

from collections import Counter
from dataclasses import dataclass

from django.db import transaction

from gear.models import GearItem

from .models import MAX_QUANTITY, PackList, PackListEntry, Trek, TrekEntry

WAYS = ("packed", "worn", "consumable")


@dataclass
class Line:
    """An Entry to add."""

    gear_item: GearItem
    quantity: int = 1
    worn: bool = False
    consumable: bool = False


def _entry(container, **fields):
    """A new Entry of this Pack List or Trek, not saved yet."""
    if isinstance(container, Trek):
        return TrekEntry(trek=container, **fields)
    return PackListEntry(pack_list=container, **fields)


def _quantity(number):
    return min(max(1, number), MAX_QUANTITY)


# ---------- changes ----------

@transaction.atomic
def add(container, lines):
    """Add these Lines, except those of Retired gear, which stays home. Return the Entries added."""
    entries = [_entry(container, gear_item=line.gear_item, quantity=_quantity(line.quantity), worn=line.worn,
                      consumable=line.consumable)
               for line in lines if line.gear_item.status != GearItem.Status.RETIRED]
    container.entries.bulk_create(entries)
    _changed(container)
    return entries


@transaction.atomic
def change(entry, *, quantity=None, way=None, gear_item=None):
    """Change how many are taken, the way (one of WAYS), or the Gear Item; what is None stays."""
    if quantity is not None:
        entry.quantity = _quantity(quantity)
    if way is not None:
        entry.worn, entry.consumable = way == "worn", way == "consumable"
    if gear_item is not None:
        entry.gear_item = gear_item
    entry.save(update_fields=["quantity", "worn", "consumable", "gear_item"])
    _changed(entry.container)


@transaction.atomic
def remove(entry):
    entry.delete()
    _changed(entry.container)


@transaction.atomic
def swap_everywhere(old, new):
    """Put new in old's place in every Pack List. Return the Entries of old as they were.

    A list that holds both, to see what a wish would change, keeps new's own Entry and loses old's.
    """
    entries = PackListEntry.objects.filter(gear_item=old)
    before = list(entries.select_related("pack_list"))
    both = PackListEntry.objects.filter(gear_item=new).values("pack_list")
    entries.filter(pack_list__in=both).delete()
    entries.update(gear_item=new)
    _changed(*{e.pack_list for e in before})
    return before


# ---------- as they were, or are elsewhere ----------

def fill(container, entries):
    """Give a new Pack List or Trek these Entries as they are, Retired gear included: they were checked before."""
    container.entries.bulk_create(entries)


def copy(entries, pack_list):
    """Fill a new Pack List with what these Entries of another one, or of a Trek, take."""
    fill(pack_list, [_entry(pack_list, gear_item_id=e.gear_item_id, quantity=e.quantity, worn=e.worn,
                            consumable=e.consumable) for e in entries])


@transaction.atomic
def restore(container, rows):
    """Put Entries back as they were, for Undo: each row has the fields of one, with its pk and that of its Gear Item.

    One that is still there gets its Gear Item back. A Gear Item deleted meanwhile is skipped.
    """
    gear = set(container.owner.gear_items.filter(pk__in=[row["gear_item"] for row in rows]).values_list("pk", flat=True))
    rows = [row for row in rows if row["gear_item"] in gear]
    model = container.entries.model
    there = {e.pk: e for e in model.objects.filter(pk__in=[row["pk"] for row in rows])}
    missing = []
    for row in rows:
        entry = there.get(row["pk"])
        if entry is None:
            missing.append(_entry(container, gear_item_id=row["gear_item"],
                                  **{k: v for k, v in row.items() if k != "gear_item"}))
        elif entry.container == container:
            entry.gear_item_id = row["gear_item"]
            entry.save(update_fields=["gear_item"])
    container.entries.bulk_create(missing)
    _changed(container)


# ---------- Treks that follow their Pack List ----------

def _changed(*containers):
    """After a change to these Pack Lists, or to a Trek: whatever follows a list is made equal to it again."""
    for container in containers:
        if isinstance(container, Trek):
            follow(container)
    _follow_lists(source_pack_list__in=[c for c in containers if isinstance(c, PackList)])


def gear_changed(item):
    """After a change to a Gear Item: Retired gear leaves the Treks that follow a list, and comes back with it."""
    _follow_lists(source_pack_list__in=PackListEntry.objects.filter(gear_item=item).values("pack_list"))


def _follow_lists(**of):
    listed = {}  # the Entries of each list, read once for all its Treks
    for trek in Trek.objects.filter(status=Trek.Status.PLANNED, **of).prefetch_related("entries"):
        if trek.follows_list:
            pk = trek.source_pack_list_id
            if pk not in listed:
                listed[pk] = _listed(trek)
            take(trek, listed[pk])


def follow(trek):
    """After a change to the dates or the list of a Trek: give it the Contents of its Pack List, if it follows it."""
    if trek.follows_list:
        take(trek)


def _way(e):
    return e.gear_item_id, e.worn, e.consumable


def _lines(entries):
    return Counter((*_way(e), e.quantity) for e in entries)


def _listed(trek):
    """The Entries of a Trek's Pack List; Retired gear stays home."""
    return list(PackListEntry.objects.filter(pack_list_id=trek.source_pack_list_id)
                .exclude(gear_item__status=GearItem.Status.RETIRED))


def same_contents(trek):
    """Whether a Trek holds what its Pack List does, whatever is Retired."""
    return _lines(trek.entries.exclude(gear_item__status=GearItem.Status.RETIRED)) == _lines(_listed(trek))


def _pop(entries, wanted):
    """Remove and return the first of these Entries that matches."""
    found = next((e for e in entries if wanted(e)), None)
    if found:
        entries.remove(found)
    return found


def take(trek, listed=None):
    """Give a Trek the Contents of its Pack List as it is now, even if it left; what is ticked as packed stays so.

    listed: the Entries of that list, for who has read them already.
    """
    left, listed = list(trek.entries.all()), _listed(trek) if listed is None else listed
    if _lines(left) == _lines(listed):
        return  # nothing to write, so no write lock to wait for
    unmatched, new, changed = [], [], []
    for e in listed:  # the same way first, so that socks worn and socks packed keep their own tick
        same = _pop(left, lambda t, e=e: _way(t) == _way(e))
        if same is None:
            unmatched.append(e)
        elif same.quantity != e.quantity:
            same.quantity = e.quantity
            changed.append(same)
    for e in unmatched:
        same = _pop(left, lambda t, e=e: t.gear_item_id == e.gear_item_id)
        if same is None:
            same = TrekEntry(trek=trek, gear_item_id=e.gear_item_id)
            new.append(same)
        else:
            changed.append(same)
        same.quantity, same.worn, same.consumable = e.quantity, e.worn, e.consumable
    with transaction.atomic():
        TrekEntry.objects.bulk_create(new)
        TrekEntry.objects.bulk_update(changed, ["quantity", "worn", "consumable"])
        TrekEntry.objects.filter(pk__in=[e.pk for e in left]).delete()
