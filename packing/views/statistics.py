"""Tickets 30–32: the statistics page of a Pack List, and the one-click changes it offers."""

from django.http import Http404, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from doger.params import int_param

from gear.models import GearItem

from .. import undo
from ..models import PackList
from ..statistics import SMALL_GRAMS, pack_list_statistics, swap_candidates


def _pack_list(request, pk):
    return get_object_or_404(PackList, pk=pk, owner=request.user)


def pack_list_statistics_page(request, pk):
    pack_list = _pack_list(request, pk)
    return render(request, "packing/statistics.html", {
        "nav": "lists", "pack_list": pack_list, "stats": pack_list_statistics(pack_list), "units": request.user.units,
        "currency": request.user.currency, "small_limit": SMALL_GRAMS,
    })


@require_POST
def swap(request, pk, entry_pk):
    """Ticket 31: put a lighter Gear Item that replaces the Entry's Gear Item in its place, in this Pack List only."""
    pack_list = _pack_list(request, pk)
    entry = get_object_or_404(pack_list.entries.select_related("gear_item"), pk=entry_pk)
    lighter = (swap_candidates(pack_list, [entry.gear_item_id])
               .filter(pk=int_param(request.POST.get("gear_item")), weight_grams__lt=entry.gear_item.weight_grams)
               .first())
    if lighter is None:
        raise Http404("Not a lighter Gear Item that replaces this one.")
    token = undo.remember(request, undo.snapshot_swap(pack_list, entry))
    old = entry.gear_item
    entry.gear_item = lighter
    entry.save(update_fields=["gear_item"])
    undo.snackbar(request, _("Swapped %(old)s for %(new)s.") % {"old": old.name, "new": lighter.name}, token)
    return redirect("packing:statistics", pk=pack_list.pk)


@require_POST
def remove(request, pk, entry_pk):
    """Ticket 32: take a rarely carried Entry out of the list."""
    pack_list = _pack_list(request, pk)
    entry = get_object_or_404(pack_list.entries.select_related("gear_item"), pk=entry_pk)
    token = undo.remember(request, undo.snapshot_entry(pack_list, entry))
    entry.delete()
    undo.snackbar(request, _("Removed %(name)s.") % {"name": entry.gear_item.name}, token)
    return redirect("packing:statistics", pk=pack_list.pk)


@require_POST
def add(request, pk):
    """Ticket 32: put an often added Gear Item in the list."""
    pack_list = _pack_list(request, pk)
    item = get_object_or_404(request.user.gear_items, pk=int_param(request.POST.get("gear_item")))
    if item.status == GearItem.Status.RETIRED:
        return HttpResponseBadRequest(_("Retired Gear Items cannot be added."))
    entry = pack_list.entries.create(gear_item=item)
    token = undo.remember(request, undo.snapshot_added(pack_list, entry))
    undo.snackbar(request, _("Added %(name)s.") % {"name": item.name}, token)
    return redirect("packing:statistics", pk=pack_list.pk)
