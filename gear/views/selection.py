"""Several Gear Items changed at once on the Gear page, and the wishes that arrive. All of it by htmx."""

from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404, render
from django.utils.translation import gettext as _
from django.utils.translation import ngettext
from django.views.decorators.http import require_POST

from doger.params import int_param
from packing import undo
from packing.places import pack_lists_holding

from .. import changes
from ..inventory import Filters, Inventory, Selection
from ..models import GearItem, normalise_label
from .items import inventory_context


def _page(request):
    return Inventory(request.user, Filters.read(request.POST))


@require_POST
def show(request):
    """What is selected, with the buttons to change it. A POST for its length only: it changes nothing."""
    selection = Selection.read(_page(request), request.POST.get("items"))
    return render(request, "gear/_selection.html", {"selection": selection, "categories": request.user.categories.all(),
                                                    "statuses": GearItem.Status.choices})


def _who(items):
    return items[0].name if len(items) == 1 else ngettext("%(count)s Gear Item", "%(count)s Gear Items", len(items)) % {
        "count": len(items)}


def _answer(request, change, text, before):
    """The page with the change made, what is still selected, and a snackbar with Undo."""
    page = _page(request)
    shown = {i.pk for i in before.shown}
    selection = Selection.read(page, request.POST.get("items"))
    # What the change takes off the page leaves the selection too. What a search hides stays in it, so that gear
    # found by one search after the other can be changed more than once.
    selection.items = [i for i in selection.items if page.filters.keeps_status(i)
                       and (page.filters.keeps(i) or i.pk not in shown)]
    response = render(request, "gear/_inventory_changed.html", inventory_context(
        request, page, selection=selection, categories=request.user.categories.all(), statuses=GearItem.Status.choices))
    if not change.items:
        return response
    return undo.hx_snackbar(response, text, undo.remember(request, change.undo))


@require_POST
def change(request):
    """One change to the selected Gear Items: to_category, to_status, add_label or remove_label."""
    data, before = request.POST, _page(request)
    items = Selection.read(before, data.get("items")).items
    if "to_category" in data:
        category = get_object_or_404(request.user.categories, pk=int_param(data["to_category"]))
        done = changes.move_to(items, category)
        text = _("Moved %(gear)s to %(category)s.")
        values = {"category": category}
    elif data.get("to_status") in GearItem.Status.values:
        done = changes.set_status(items, data["to_status"])
        text = _("%(gear)s: now %(status)s.")
        values = {"status": GearItem.Status(data["to_status"]).label}
    elif label := normalise_label(data.get("add_label", "")):
        done = changes.add_label(request.user, items, label)
        text = _("Added #%(label)s to %(gear)s.")
        values = {"label": label}
    elif label := normalise_label(data.get("remove_label", "")):
        done = changes.remove_label(request.user, items, label)
        text = _("Removed #%(label)s from %(gear)s.")
        values = {"label": label}
    else:
        return HttpResponseBadRequest(_("Nothing to change."))
    text = text % {"gear": _who(done.items), **values} if done.items else ""
    held = sum(1 for i in done.items if i.list_count)
    if data.get("to_status") == GearItem.Status.RETIRED and held:
        text += " " + ngettext("%(count)s is still in a Pack List.", "%(count)s are still in a Pack List.", held) % {
            "count": held}
    return _answer(request, done, text, before)


def got_it(request, pk):
    """A wish arrived. When it replaces something Owned, a window first asks what becomes of that."""
    wish = get_object_or_404(request.user.gear_items.select_related("replaces", "category"), pk=pk,
                             status=GearItem.Status.WISHLIST)
    old = wish.replaces if wish.replaces and wish.replaces.status == GearItem.Status.OWNED else None
    if request.method != "POST":
        lists = pack_lists_holding(request.user).get(old.pk, 0) if old else 0
        return render(request, "gear/_got.html", {"wish": wish, "old": old, "lists": lists})
    before = _page(request)
    done = changes.got(wish, retire=bool(old and request.POST.get("retire")), swap=bool(old and request.POST.get("swap")))
    texts = [_("%(name)s is yours.") % {"name": wish.name}]
    if old and request.POST.get("retire"):
        texts.append(_("%(name)s is Retired.") % {"name": old.name})
    if done.swapped:
        texts.append(ngettext("Swapped in %(count)s Pack List.", "Swapped in %(count)s Pack Lists.", done.swapped)
                     % {"count": done.swapped})
    return _answer(request, done, " ".join(texts), before)
