from django.contrib import messages
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _

from doger.params import int_param

from packing.usage import done_treks_summary, usage_by_gear_item, was_on_a_done_trek

from ..forms import GearItemForm
from ..images import open_thumbnail
from ..models import GearItem, Label


def home(request):
    """Where Doger opens: Lists & Treks once the User has a Pack List, their gear until then.

    The inventory used to be here: a link to it with a filter (/?status=wishlist) still shows it.
    """
    if not request.GET and request.user.pack_lists.exists():
        return redirect("packing:index")
    return inventory(request)


def inventory(request):
    """The Gear inventory: the User's Gear Items grouped by Category."""
    user = request.user
    categories = list(user.categories.all())
    all_items = list(user.gear_items.select_related("category", "replaces").prefetch_related("labels"))
    usage = usage_by_gear_item(user)
    for i in all_items:
        i.usage = usage.get(i.pk)

    status = request.GET.get("status", GearItem.Status.OWNED)
    if status not in GearItem.Status.values:
        status = GearItem.Status.OWNED
    owned = [i for i in all_items if i.status == GearItem.Status.OWNED]

    q = request.GET.get("q", "").strip()
    category_id = request.GET.get("category", "")
    label = request.GET.get("label", "")
    items = [i for i in all_items if i.status == status]
    if label:
        items = [i for i in items if any(lb.name == label for lb in i.labels.all())]
    if q:
        items = [i for i in items if q.lower() in f"{i.name} {i.brand}".lower()]
    category_pk = int_param(category_id)
    if category_pk is not None:
        items = [i for i in items if i.category_id == category_pk]

    groups = []
    for category in categories:
        rows = [i for i in items if i.category_id == category.pk]
        if rows:
            groups.append({
                "category": category,
                "items": rows,
                "weight_grams": sum(i.total_weight_grams for i in rows),
            })

    context = {
        "nav": "gear",
        "groups": groups,
        "categories": categories,
        "q": q,
        "category_id": category_id,
        "label": label,
        "labels": user.labels.all(),
        "status": status,
        "tabs": [
            {"value": value, "label": label, "count": sum(1 for i in all_items if i.status == value)}
            for value, label in GearItem.Status.choices
        ],
        "has_any_gear": bool(all_items),
        "tiles": {
            "count": len(owned),
            "wishlist": sum(1 for i in all_items if i.status == GearItem.Status.WISHLIST),
            "weight_grams": sum(i.total_weight_grams for i in owned),
            "value": sum((i.price or 0) * i.quantity_owned for i in owned),
            "done": done_treks_summary(user),
        },
    }
    return render(request, "gear/inventory.html", context)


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
        return redirect(reverse("gear:inventory") + f"?status={saved.status}#item-{saved.pk}")
    return render(request, "gear/item_form.html", {
        "nav": "gear", "form": form, "title": title, "item": item, "brands": _brands(request.user),
        "known_labels": request.user.labels.all(),
        "in_lists": request.user.pack_lists.filter(entries__gear_item=item).distinct() if item else [],
        "on_treks": list(request.user.treks.filter(entries__gear_item=item).distinct()) if item else [],
    })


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
            return redirect("gear:item_edit", pk=pk)
        return render(request, "gear/item_confirm_delete.html", {"nav": "gear", "item": item, "used": True})
    if request.method == "POST":
        name = item.name
        item.delete()
        Label.forget_unused(request.user)
        messages.success(request, _("Deleted %(name)s.") % {"name": name})
        return redirect("gear:inventory")
    return render(request, "gear/item_confirm_delete.html", {"nav": "gear", "item": item})


def item_image(request, pk, thumb=False):
    """A Gear Item's photo, or its thumbnail for lists, only for its owner (ticket 08)."""
    item = get_object_or_404(GearItem, pk=pk, owner=request.user)
    if not item.image:
        raise Http404("No image")
    try:
        response = FileResponse(open_thumbnail(item.image) if thumb else item.image.open("rb"),
                                content_type="image/webp")
    except FileNotFoundError as exc:
        raise Http404("Image file missing") from exc
    # The file name changes with every new photo, so the browser may keep it.
    response["Cache-Control"] = "private, max-age=31536000, immutable"
    return response
