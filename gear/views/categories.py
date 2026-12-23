"""Ticket 06: a User edits their Categories."""

from django.contrib import messages
from django.db import transaction
from django.db.models import Count, F, Max, Q, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.utils.translation import ngettext
from django.views.decorators.http import require_POST

from doger.params import int_param

from ..forms import CategoryNameForm
from ..models import Category, GearItem, fallback_category


def _categories(user):
    """In their order, with how many Gear Items each holds, and what the Owned ones weigh, as on the Gear page."""
    return user.categories.annotate(
        item_count=Count("gear_items"),
        owned_grams=Sum(F("gear_items__weight_grams") * F("gear_items__quantity_owned"),
                        filter=Q(gear_items__status=GearItem.Status.OWNED), default=0),
    ).order_by(*Category._meta.ordering)  # which Django leaves out when it counts


def _save_order(categories):
    for position, c in enumerate(categories):
        if c.position != position:
            c.position = position
            c.save(update_fields=["position"])


def category_list(request):
    form = CategoryNameForm(request.POST or None, owner=request.user)
    if request.method == "POST" and form.is_valid():
        last = request.user.categories.aggregate(m=Max("position"))["m"]
        added = request.user.categories.create(name=form.cleaned_data["name"], position=(last or 0) + 1)
        messages.success(request, _("Added %(name)s.") % {"name": added})
        return redirect("gear:categories")
    return render(request, "gear/categories.html", {
        "nav": "gear", "categories": _categories(request.user), "form": form, "units": request.user.units,
    })


@require_POST
def category_rename(request, pk):
    category = get_object_or_404(Category, pk=pk, owner=request.user)
    form = CategoryNameForm(request.POST, owner=request.user, category=category)
    if form.is_valid():
        category.name = form.cleaned_data["name"]
        category.save(update_fields=["name"])
        messages.success(request, _("Renamed to %(name)s.") % {"name": category})
    else:
        messages.error(request, " ".join(form.errors["name"]))
    return redirect("gear:categories")


@require_POST
@transaction.atomic
def category_move(request, pk):
    category = get_object_or_404(Category, pk=pk, owner=request.user)
    ordered = list(request.user.categories.all())
    i = ordered.index(category)
    j = i - 1 if request.POST.get("direction") == "up" else i + 1
    if 0 <= j < len(ordered):
        ordered[i], ordered[j] = ordered[j], ordered[i]
        _save_order(ordered)
    return redirect("gear:categories")


@require_POST
@transaction.atomic
def category_order(request):
    """Their order on the page, once one was dragged: order= has the id of each. Those it does not name come last."""
    places = {int_param(pk): place for place, pk in enumerate(request.POST.getlist("order"))}
    _save_order(sorted(request.user.categories.all(), key=lambda c: places.get(c.pk, len(places))))
    return HttpResponse(status=204)


def category_delete(request, pk):
    category = get_object_or_404(_categories(request.user), pk=pk)
    others = request.user.categories.exclude(pk=category.pk)
    if not others.exists():
        messages.error(request, _("You need at least one Category."))
        return redirect("gear:categories")

    default_target = fallback_category(others)
    if request.method == "POST":
        with transaction.atomic():
            if category.item_count:
                target = get_object_or_404(others, pk=int_param(request.POST.get("target")))
                category.gear_items.update(category=target)
                messages.success(request, ngettext(
                    "Moved %(count)s Gear Item to %(target)s and deleted %(name)s.",
                    "Moved %(count)s Gear Items to %(target)s and deleted %(name)s.", category.item_count,
                ) % {"count": category.item_count, "target": target, "name": category})
            else:
                messages.success(request, _("Deleted %(name)s.") % {"name": category})
            category.delete()
        return redirect("gear:categories")
    return render(request, "gear/category_confirm_delete.html", {
        "nav": "gear", "category": category, "others": others, "default_target": default_target,
    })
