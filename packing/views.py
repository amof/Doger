"""Ticket 10: Pack Lists and their editor."""

import contextlib

from django import forms
from django.contrib import messages
from django.db import transaction
from django.db.models import Prefetch
from django.core.exceptions import PermissionDenied
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from doger.params import int_param
from gear import units as u
from gear.models import GearItem

from . import undo
from .models import MAX_QUANTITY, PackList, PackListEntry, Trek
from .statistics import suggestion_count
from .weights import group_by_category, summarize, target_gap


class PackListForm(forms.ModelForm):
    class Meta:
        model = PackList
        fields = ["name", "description"]
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "e.g. Summer 3-day solo"}),
            "description": forms.Textarea(attrs={"rows": 2, "placeholder": "Above the tree line, July–August, no resupply…"}),
        }

    # Ticket 29: typed in the User's units, stored in grams; empty means no target.
    target = forms.DecimalField(label="Target Base Weight", required=False, min_value=0, max_digits=9,
                                decimal_places=1, widget=forms.NumberInput(attrs={"min": 0, "step": "any",
                                                                                  "placeholder": "none"}))

    def __init__(self, *args, units=u.METRIC, **kwargs):
        super().__init__(*args, **kwargs)
        self.units = units
        self.unit_label = u.unit_label(units)
        if self.instance.pk:
            self.initial["target"] = u.to_display(self.instance.target_base_weight_grams, units)

    def save(self, commit=True):
        target = self.cleaned_data.get("target")
        self.instance.target_base_weight_grams = None if target is None else u.to_grams(target, self.units)
        return super().save(commit)


def pack_list_index(request):
    form = PackListForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        pack_list = form.save(commit=False)
        pack_list.owner = request.user
        pack_list.save()
        return redirect("packing:edit", pk=pack_list.pk)
    # Every Entry of every Pack List in one query, not two queries per list.
    entries = Prefetch("entries", queryset=PackListEntry.objects.select_related("gear_item__category"))
    lists = [(pl, summarize(pl.entries.all())) for pl in request.user.pack_lists.prefetch_related(entries)]
    return render(request, "packing/index.html", {"nav": "lists", "lists": lists, "form": form})


def _container(request, kind, pk):
    """The Pack List or Trek whose Entries are edited; a Done Trek can no longer be edited."""
    if kind == "trek":
        trek = get_object_or_404(Trek, pk=pk, owner=request.user)
        if trek.is_done:
            raise PermissionDenied("A Done Trek can no longer be edited.")
        return trek
    return get_object_or_404(PackList, pk=pk, owner=request.user)


def _entry(request, kind, pk, entry_pk):
    container = _container(request, kind, pk)
    return container, get_object_or_404(container.entries, pk=entry_pk)


def _editor_context(request, container, kind="list"):
    entries = list(container.entries.select_related("gear_item__category"))
    summary = summarize(entries)
    user = request.user
    addable = (user.gear_items.exclude(status=GearItem.Status.RETIRED)
               .select_related("category").order_by("category__position", "name"))
    return {
        "nav": "treks" if kind == "trek" else "lists",
        "kind": kind,
        "container": container,
        "pack_list": container if kind == "list" else None,
        "trek": container if kind == "trek" else None,
        "entries_url": reverse("packing:trek_entry_add" if kind == "trek" else "packing:entry_add", args=[container.pk]),
        "groups": group_by_category(entries, user.categories.all()),
        "summary": summary,
        "target": target_gap(summary.base, container.target_base_weight_grams) if kind == "list" else None,
        "addable": addable,
        "labels": user.labels.all(),
        "units": user.units,
        "entry_count": len(entries),
        "notice": getattr(request, "editor_notice", ""),
    }


def _render_editor(request, container, kind="list", part=None, entry=None):
    """The editor's page; to htmx, only the part an action changed: the template named part.

    Sending back the whole editor after every click weighed about 90 KB for 40 Entries. With entry, the
    Entry an action changed or removed, the context also has that Entry, its Category and the Category's
    weight: None once the Category has no Entries left.
    """
    context = _editor_context(request, container, kind)
    if request.headers.get("HX-Request"):
        if entry is not None:
            category = entry.gear_item.category
            rows, grams = next(((r, g) for c, r, g in context["groups"] if c.pk == category.pk), ([], None))
            context.update(category=category, grams=grams, e=next((e for e in rows if e.pk == entry.pk), entry))
        return render(request, f"packing/{part or '_editor'}.html", context)
    template = "packing/trek_entries.html" if kind == "trek" else "packing/edit.html"
    if kind == "list":
        context["form"] = PackListForm(instance=container, units=request.user.units)
        context["suggestions"] = suggestion_count(container)
    return render(request, template, context)


def pack_list_edit(request, pk):
    pack_list = get_object_or_404(PackList, pk=pk, owner=request.user)
    form = PackListForm(request.POST or None, instance=pack_list, units=request.user.units)
    if request.method == "POST":
        if form.is_valid():
            form.save()
            messages.success(request, "Saved.")
        elif "name" in form.errors:
            messages.error(request, "A Pack List needs a name.")
        else:
            messages.error(request, "The Target Base Weight must be a weight of 0 or more.")
        return redirect("packing:edit", pk=pk)
    context = _editor_context(request, pack_list)
    context["form"] = form
    context["suggestions"] = suggestion_count(pack_list)
    return render(request, "packing/edit.html", context)


@require_POST
def entry_add(request, pk, kind="list"):
    container = _container(request, kind, pk)
    item = get_object_or_404(request.user.gear_items, pk=int_param(request.POST.get("gear_item")))
    if item.status == GearItem.Status.RETIRED:
        return HttpResponseBadRequest("Retired Gear Items cannot be added.")
    container.entries.create(gear_item=item, quantity=1)
    return _render_editor(request, container, kind, "_entries_added")


@require_POST
def entries_add_label(request, pk, kind="list"):
    """Add every non-retired Gear Item with a Label that is not in the list yet (ticket 11)."""
    container = _container(request, kind, pk)
    label = get_object_or_404(request.user.labels, name=request.POST.get("label", ""))
    present = set(container.entries.values_list("gear_item_id", flat=True))
    to_add = [i for i in label.gear_items.exclude(status=GearItem.Status.RETIRED).order_by("name")
              if i.pk not in present]
    for i in to_add:
        container.entries.create(gear_item=i)
    if to_add:
        names = ", ".join(i.name for i in to_add)
        request.editor_notice = f"Added {len(to_add)} Gear Item{'s' if len(to_add) > 1 else ''} labelled #{label.name}: {names}."
    else:
        request.editor_notice = f"Every Gear Item labelled #{label.name} is already in this list."
    return _render_editor(request, container, kind, "_entries_added")


@require_POST
def entry_update(request, pk, entry_pk, kind="list"):
    container, entry = _entry(request, kind, pk, entry_pk)
    if "quantity" in request.POST:
        with contextlib.suppress(ValueError):  # not a number: the quantity stays as it was
            entry.quantity = min(max(1, int(request.POST["quantity"])), MAX_QUANTITY)
    toggle = request.POST.get("toggle")
    if toggle == "worn":
        entry.worn, entry.consumable = not entry.worn, False
    elif toggle == "consumable":
        entry.consumable, entry.worn = not entry.consumable, False
    entry.save()
    return _render_editor(request, container, kind, "_entry_changed", entry)


@require_POST
def entry_remove(request, pk, entry_pk, kind="list"):
    container, entry = _entry(request, kind, pk, entry_pk)
    token = undo.remember(request, undo.snapshot_entry(container, entry))
    name = entry.gear_item.name
    entry.delete()
    return undo.hx_snackbar(_render_editor(request, container, kind, "_entry_removed", entry), f"Removed {name}.", token)


@require_POST
@transaction.atomic
def pack_list_duplicate(request, pk):
    original = get_object_or_404(PackList, pk=pk, owner=request.user)
    copy = PackList.objects.create(owner=request.user, name=f"{original.name} (copy)"[:120],
                                   description=original.description,
                                   target_base_weight_grams=original.target_base_weight_grams)
    PackListEntry.objects.bulk_create(
        PackListEntry(pack_list=copy, gear_item_id=e.gear_item_id, quantity=e.quantity,
                      worn=e.worn, consumable=e.consumable)
        for e in original.entries.all()
    )
    messages.success(request, f"Duplicated {original.name}.")
    return redirect("packing:edit", pk=copy.pk)


@require_POST
def pack_list_delete(request, pk):
    """Ticket 26: deletes at once; the snackbar offers Undo."""
    pack_list = get_object_or_404(PackList, pk=pk, owner=request.user)
    token = undo.remember(request, undo.snapshot_pack_list(pack_list))
    pack_list.delete()
    undo.snackbar(request, f"Deleted {pack_list.name}.", token)
    return redirect("packing:index")


@require_POST
def undo_deletion(request, token):
    """Ticket 26: the Undo button of a snackbar. A Pack List or Trek opens again; an Entry's page reloads."""
    restored = undo.undo(request, token)
    if restored is None:
        messages.info(request, "Too late to undo.")
        return redirect("packing:index")
    messages.success(request, f"Restored {restored.name}." if restored.kind == "deleted" else "Restored.")
    if restored.kind == "deleted":
        return redirect("packing:trek" if isinstance(restored.obj, Trek) else "packing:edit", pk=restored.obj.pk)
    back = request.POST.get("next")
    if back and url_has_allowed_host_and_scheme(back, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return redirect(back)
    container = restored.obj
    return redirect("packing:trek_entries" if isinstance(container, Trek) else "packing:edit", pk=container.pk)
