"""Where a Gear Item is: in which Pack Lists, on which Treks, and how the list or Trek one looks at takes it."""

from dataclasses import dataclass

from django.db.models import Count
from django.urls import reverse

from doger.params import int_param
from gear.models import GearItem

from .models import PackList, PackListEntry, TrekEntry
from .weights import summarize


def entries_url(container):
    """Where the Entries of a Pack List or Trek are added; each one's own address is under it."""
    name = "entry_add" if isinstance(container, PackList) else "trek_entry_add"
    return reverse(f"packing:{name}", args=[container.pk])


def pack_lists_holding(user):
    """{gear item id: number of Pack Lists it is in}"""
    return dict(PackListEntry.objects.filter(pack_list__owner=user).order_by().values_list("gear_item_id")
                .annotate(Count("pack_list", distinct=True)))


@dataclass
class Listed:
    """A Pack List, and how it takes the Gear Item: no Entries when it does not."""

    pack_list: object
    entries: list

    @property
    def entries_url(self):
        return entries_url(self.pack_list)


def lists_for(item):
    """Every Pack List of the owner of a Gear Item, with the Entries that hold it."""
    held = {}
    for e in PackListEntry.objects.filter(pack_list__owner=item.owner_id, gear_item=item):
        held.setdefault(e.pack_list_id, []).append(e)
    return [Listed(pl, held.get(pl.pk, [])) for pl in PackList.objects.filter(owner=item.owner_id)]


@dataclass
class Outing:
    trek: object
    unused: bool  # it stayed in the pack, whatever the number of its Entries


def treks_of(item):
    """The Treks a Gear Item is on, the latest first."""
    found = {}
    entries = TrekEntry.objects.filter(trek__owner=item.owner_id, gear_item=item).select_related("trek")
    for e in entries.order_by("-trek__start_date", "-trek_id"):
        outing = found.setdefault(e.trek_id, Outing(e.trek, True))
        outing.unused = outing.unused and e.unused
    return list(found.values())


@dataclass
class Place:
    """The Pack List or Trek a Gear Item is looked at from."""

    container: object
    entries: list  # those that hold it
    base: int  # grams of Base Weight of the whole list or Trek
    checklist: bool = False  # looked at from the boxes to tick, not from the editor

    @property
    def is_list(self):
        return isinstance(self.container, PackList)

    @property
    def editable(self):
        """A Trek that shows its Pack List is changed there, and one that is Done is history. The others can be
        corrected, in their editor: the checklist has no rows for a change to swap."""
        return self.is_list or not (self.checklist or self.container.is_done or self.container.follows_list)

    @property
    def entries_url(self):
        return entries_url(self.container)

    @property
    def share(self):
        """Percent of Base Weight this Gear Item makes; None when it is Worn, Consumable or not there."""
        grams = sum(e.weight_grams() for e in self.entries if e.is_base)
        return round(100 * grams / self.base) if grams and self.base else None


def place_of(user, text, item):
    """The Place written as "list-3", "trek-5" or "checklist-5" (a Trek too); None for anything else, or what is not the User's."""
    kind, _sep, pk = (text or "").partition("-")
    containers = {"list": user.pack_lists, "trek": user.treks, "checklist": user.treks}.get(kind)
    container = containers.filter(pk=int_param(pk) or 0).first() if containers is not None else None
    if container is None:
        return None
    entries = list(container.entries.select_related("gear_item__category"))
    return Place(container, [e for e in entries if e.gear_item_id == item.pk], summarize(entries).base,
                 checklist=kind == "checklist")


def lighter_than(item):
    """The Gear Items set to replace this one that weigh less, the lightest first; saves is what each one saves."""
    found = list(item.replaced_by.exclude(status=GearItem.Status.RETIRED).filter(weight_grams__lt=item.weight_grams)
                 .select_related("category").order_by("weight_grams", "name"))
    for other in found:
        other.saves = item.weight_grams - other.weight_grams
    return found
