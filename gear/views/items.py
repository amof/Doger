from django.contrib import messages
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.cache import patch_vary_headers
from django.utils.translation import gettext as _
from django.views.decorators.http import require_safe

from packing.places import lighter_than, lists_for, place_of, treks_of
from packing.usage import usage_by_gear_item, was_on_a_done_trek

from ..forms import GearItemForm
from ..images import open_card, open_thumbnail
from ..inventory import VIEWS, Filters, Inventory
from ..models import GearItem, Label


def home(request):
    """Where Doger opens: Lists & Treks once the User has a Pack List, their gear until then.

    The inventory used to be here: a link to it with a filter (/?status=wishlist) still shows it. On that page "All"
    leads to "?", which htmx asks for here.
    """
    if not request.GET and not request.headers.get("HX-Request") and request.user.pack_lists.exists():
        return redirect("packing:index")
    return inventory(request)


def inventory(request):
    """The Gear page. htmx asks for it again with other filters and gets only what changes: the gear, and what it
    adds up to."""
    if request.GET.get("view") in VIEWS:
        request.session["gear_view"] = request.GET["view"]
    page = Inventory(request.user, Filters.read(request.GET))
    partial = request.headers.get("HX-Request") and not request.headers.get("HX-History-Restore-Request")
    response = render(request, "gear/_inventory_changed.html" if partial else "gear/inventory.html",
                      inventory_context(request, page))
    if partial:
        # Typing a search is one step in the browser's history, not one for each letter.
        typed = request.headers.get("HX-Trigger") == "gear-search"
        response["HX-Replace-Url" if typed else "HX-Push-Url"] = reverse("gear:inventory") + page.filters.link()
    # The same address has two answers; without this, the browser's Back button could show the partial one.
    patch_vary_headers(response, ["HX-Request"])
    return response


def inventory_context(request, page, **extra):
    view = request.session.get("gear_view", "grid")
    return {"nav": "gear", "page": page, "filters": page.filters, "groups": page.groups, "overview": page.overview,
            "view": view, "other_view": "grid" if view == "list" else "list", "has_any_gear": bool(page.everything), **extra}


def _brands(user):
    return (user.gear_items.exclude(brand="").order_by("brand")
            .values_list("brand", flat=True).distinct())


def _edit(request, item, title):
    form = GearItemForm(request.POST or None, request.FILES or None, instance=item, owner=request.user)
    if request.method == "POST" and form.is_valid():
        saved = form.save()
        messages.success(request, _("Saved %(name)s.") % {"name": saved.name})
        if "add_another" in request.POST:
            return redirect("gear:item_create")
        if item is not None:
            return redirect("gear:item", pk=saved.pk)
        # The page opens on what is Owned or wished for; a Wishlist or Retired one is shown with its like.
        status = "" if saved.status == GearItem.Status.OWNED else f"?status={saved.status}"
        return redirect(f"{reverse('gear:inventory')}{status}#item-{saved.pk}")
    return render(request, "gear/item_form.html", {
        "nav": "gear", "form": form, "title": title, "item": item, "brands": _brands(request.user),
        "known_labels": request.user.labels.all(),
    })


def _read(request, pk):
    item = get_object_or_404(GearItem.objects.select_related("category", "replaces__category").prefetch_related("labels"),
                             pk=pk, owner=request.user)
    item.usage = usage_by_gear_item(request.user).get(item.pk)
    lists = lists_for(item)
    return item, {"nav": "gear", "item": item, "units": request.user.units, "currency": request.user.currency,
                  "lists": lists, "listed": any(x.entries for x in lists), "outings": treks_of(item),
                  "lighter": lighter_than(item)}


@require_safe
def item_page(request, pk):
    """A Gear Item to read: what it is, the Pack Lists that take it and the Treks it went on."""
    _item, context = _read(request, pk)
    return render(request, "gear/item.html", context)


@require_safe
def item_sheet(request, pk):
    """The same beside the page one is on; ?from= says which Pack List or Trek that is, where it can be changed."""
    item, context = _read(request, pk)
    place = place_of(request.user, request.GET.get("from"), item)
    return render(request, "gear/_sheet.html", {**context, "place": place})


def item_create(request):
    return _edit(request, None, _("Add Gear Item"))


def item_edit(request, pk):
    item = get_object_or_404(GearItem, pk=pk, owner=request.user)
    return _edit(request, item, _("Edit %(name)s") % {"name": item.name})


def item_delete(request, pk):
    """Delete a Gear Item entered by mistake (retiring is for gear you no longer have)."""
    item = get_object_or_404(GearItem, pk=pk, owner=request.user)
    if was_on_a_done_trek(item):
        # Usage is history: gear that went on a Done Trek can only be retired (ticket 15).
        if request.method == "POST":
            messages.error(request, _("%(name)s went on a Done Trek, so it can't be deleted. Retire it instead.")
                           % {"name": item.name})
            return redirect("gear:item", pk=pk)
        return render(request, "gear/item_confirm_delete.html", {"nav": "gear", "item": item, "used": True})
    if request.method == "POST":
        name = item.name
        item.delete()
        Label.forget_unused(request.user)
        messages.success(request, _("Deleted %(name)s.") % {"name": name})
        return redirect("gear:inventory")
    return render(request, "gear/item_confirm_delete.html", {"nav": "gear", "item": item})


def item_image(request, pk, smaller=None):
    """A Gear Item's photo, or its version for lists ("thumb") or cards ("card"), only for its owner (ticket 08)."""
    item = get_object_or_404(GearItem, pk=pk, owner=request.user)
    if not item.image:
        raise Http404("No image")
    try:
        photo = {"thumb": open_thumbnail, "card": open_card}[smaller](item.image) if smaller else item.image.open("rb")
        response = FileResponse(photo, content_type="image/webp")
    except FileNotFoundError as exc:
        raise Http404("Image file missing") from exc
    # The file name changes with every new photo, so the browser may keep it.
    response["Cache-Control"] = "private, max-age=31536000, immutable"
    return response
