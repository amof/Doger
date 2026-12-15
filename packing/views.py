"""Ticket 10: Pack Lists and their editor."""

from django import forms
from django.contrib import messages
from django.db import transaction
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from gear.models import GearItem

from .models import PackList, PackListEntry
from .weights import group_by_category, summarize


class PackListForm(forms.ModelForm):
    class Meta:
        model = PackList
        fields = ["name", "description"]
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "e.g. Summer 3-day solo"}),
            "description": forms.Textarea(attrs={"rows": 2, "placeholder": "Above the tree line, July–August, no resupply…"}),
        }


def _entries(pack_list):
    return list(pack_list.entries.select_related("gear_item__category"))


def pack_list_index(request):
    form = PackListForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        pack_list = form.save(commit=False)
        pack_list.owner = request.user
        pack_list.save()
        return redirect("packing:edit", pk=pack_list.pk)
    lists = [(pl, summarize(_entries(pl))) for pl in request.user.pack_lists.all()]
    return render(request, "packing/index.html", {"nav": "lists", "lists": lists, "form": form})


def _editor_context(request, pack_list):
    entries = _entries(pack_list)
    user = request.user
    addable = (user.gear_items.exclude(status=GearItem.Status.RETIRED)
               .select_related("category").order_by("category__position", "name"))
    return {
        "nav": "lists",
        "pack_list": pack_list,
        "groups": group_by_category(entries, user.categories.all()),
        "summary": summarize(entries),
        "addable": addable,
        "labels": user.labels.all(),
        "units": user.units,
        "entry_count": len(entries),
        "notice": getattr(request, "editor_notice", ""),
    }


def _render_editor(request, pack_list):
    template = "packing/_editor.html" if request.headers.get("HX-Request") else "packing/edit.html"
    return render(request, template, _editor_context(request, pack_list))


def pack_list_edit(request, pk):
    pack_list = get_object_or_404(PackList, pk=pk, owner=request.user)
    form = PackListForm(request.POST or None, instance=pack_list)
    if request.method == "POST":
        if form.is_valid():
            form.save()
            messages.success(request, "Saved.")
        else:
            messages.error(request, "A Pack List needs a name.")
        return redirect("packing:edit", pk=pk)
    context = _editor_context(request, pack_list)
    context["form"] = form
    return render(request, "packing/edit.html", context)


@require_POST
def entry_add(request, pk):
    pack_list = get_object_or_404(PackList, pk=pk, owner=request.user)
    item = get_object_or_404(request.user.gear_items, pk=request.POST.get("gear_item"))
    if item.status == GearItem.Status.RETIRED:
        return HttpResponseBadRequest("Retired Gear Items cannot be added to a Pack List.")
    pack_list.entries.create(gear_item=item, quantity=1)
    pack_list.save(update_fields=["updated_at"])
    return _render_editor(request, pack_list)


@require_POST
def entries_add_label(request, pk):
    """Add every non-retired Gear Item with a Label that is not in the list yet (ticket 11)."""
    pack_list = get_object_or_404(PackList, pk=pk, owner=request.user)
    label = get_object_or_404(request.user.labels, name=request.POST.get("label", ""))
    present = set(pack_list.entries.values_list("gear_item_id", flat=True))
    to_add = [i for i in label.gear_items.exclude(status=GearItem.Status.RETIRED).order_by("name")
              if i.pk not in present]
    PackListEntry.objects.bulk_create(PackListEntry(pack_list=pack_list, gear_item=i) for i in to_add)
    if to_add:
        names = ", ".join(i.name for i in to_add)
        request.editor_notice = f"Added {len(to_add)} Gear Item{'s' if len(to_add) > 1 else ''} labelled #{label.name}: {names}."
    else:
        request.editor_notice = f"Every Gear Item labelled #{label.name} is already in this list."
    return _render_editor(request, pack_list)


@require_POST
def entry_update(request, pk, entry_pk):
    entry = get_object_or_404(PackListEntry, pk=entry_pk, pack_list__pk=pk, pack_list__owner=request.user)
    if "quantity" in request.POST:
        try:
            entry.quantity = max(1, int(request.POST["quantity"]))
        except ValueError:
            pass
    toggle = request.POST.get("toggle")
    if toggle == "worn":
        entry.worn, entry.consumable = not entry.worn, False
    elif toggle == "consumable":
        entry.consumable, entry.worn = not entry.consumable, False
    entry.save()
    return _render_editor(request, entry.pack_list)


@require_POST
def entry_remove(request, pk, entry_pk):
    entry = get_object_or_404(PackListEntry, pk=entry_pk, pack_list__pk=pk, pack_list__owner=request.user)
    pack_list = entry.pack_list
    entry.delete()
    return _render_editor(request, pack_list)


@require_POST
@transaction.atomic
def pack_list_duplicate(request, pk):
    original = get_object_or_404(PackList, pk=pk, owner=request.user)
    copy = PackList.objects.create(owner=request.user, name=f"{original.name} (copy)"[:120],
                                   description=original.description)
    PackListEntry.objects.bulk_create(
        PackListEntry(pack_list=copy, gear_item_id=e.gear_item_id, quantity=e.quantity,
                      worn=e.worn, consumable=e.consumable)
        for e in original.entries.all()
    )
    messages.success(request, f"Duplicated {original.name}.")
    return redirect("packing:edit", pk=copy.pk)


def pack_list_delete(request, pk):
    pack_list = get_object_or_404(PackList, pk=pk, owner=request.user)
    if request.method == "POST":
        pack_list.delete()
        messages.success(request, f"Deleted {pack_list.name}.")
        return redirect("packing:index")
    return render(request, "packing/confirm_delete.html", {"nav": "lists", "pack_list": pack_list})
