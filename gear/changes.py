"""One change to many Gear Items at once, and what follows when a wish arrives."""

from dataclasses import dataclass

from django.db import transaction
from django.utils import timezone

from packing.contents import swap_everywhere
from packing.undo import snapshot_gear

from .models import GearItem, Label


@dataclass
class Change:
    items: list  # those that really changed
    undo: dict | None = None  # for packing.undo.remember
    swapped: int = 0  # Pack Lists


def _changed(items):
    return Change(items, snapshot_gear(items) if items else None)


@transaction.atomic
def move_to(items, category):
    change = _changed([i for i in items if i.category_id != category.pk])
    GearItem.objects.filter(pk__in=[i.pk for i in change.items]).update(category=category, updated_at=timezone.now())
    return change


@transaction.atomic
def set_status(items, status):
    change = _changed([i for i in items if i.status != status])
    for i in change.items:
        _set_status(i, status)
    return change


def _set_status(item, status):
    item.status = status
    item.save(update_fields=["status", "updated_at"])  # not update(): a signal takes Retired gear out of Planned Treks


@transaction.atomic
def add_label(owner, items, name):
    """name as normalise_label() writes it."""
    change = _changed([i for i in items if all(lb.name != name for lb in i.labels.all())])
    if change.items:
        label, _created = Label.objects.get_or_create(owner=owner, name=name)
        label.gear_items.add(*change.items)
    return change


@transaction.atomic
def remove_label(owner, items, name):
    change = _changed([i for i in items if any(lb.name == name for lb in i.labels.all())])
    if change.items:
        owner.labels.get(name=name).gear_items.remove(*change.items)
        Label.forget_unused(owner)
    return change


@transaction.atomic
def got(wish, *, retire=False, swap=False):
    """A wish arrived: it is Owned. The Gear Item it replaces may leave the Pack Lists to it, and be Retired."""
    old = wish.replaces
    entries = swap_everywhere(old, wish) if old and swap else []
    change = Change([wish], snapshot_gear([wish, old] if old and retire else [wish], entries),
                    swapped=len({e.pack_list_id for e in entries}))
    _set_status(wish, GearItem.Status.OWNED)
    if old and retire:
        _set_status(old, GearItem.Status.RETIRED)
    return change
