"""Tickets 30–32: the statistics page of a Pack List, and the one-click changes it offers."""

from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from doger.params import int_param

from .. import undo
from ..models import PackList
from ..statistics import SMALL_GRAMS, pack_list_statistics, swap_candidates
from .lists import ENTRIES_EVENT, _render_editor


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
    text = _("Swapped %(old)s for %(new)s.") % {"old": old.name, "new": lighter.name}
    if request.headers.get("HX-Request"):  # from the sheet beside the Pack List, which stays open
        return undo.hx_snackbar(_render_editor(request, pack_list, part="_entries_added"), text, token, also={ENTRIES_EVENT: {}})
    undo.snackbar(request, text, token)
    return redirect("packing:statistics", pk=pack_list.pk)


@require_POST
def remove(request, pk, entry_pk):
    """Take an Entry that is carried but not used out of the list."""
    pack_list = _pack_list(request, pk)
    entry = get_object_or_404(pack_list.entries.select_related("gear_item"), pk=entry_pk)
    token = undo.remember(request, undo.snapshot_entry(pack_list, entry))
    entry.delete()
    undo.snackbar(request, _("Removed %(name)s.") % {"name": entry.gear_item.name}, token)
    return redirect("packing:statistics", pk=pack_list.pk)
