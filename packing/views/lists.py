"""Ticket 10: Pack Lists and their editor."""

import contextlib
import datetime
import json
from collections import Counter

from django.contrib import messages
from django.db import transaction
from django.db.models import Prefetch
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.utils.translation import ngettext
from django.views.decorators.http import require_POST, require_safe

from doger.params import int_param
from gear.models import GearItem

from .. import undo
from ..forms import PackListForm, PlanTrekForm
from ..models import MAX_QUANTITY, PackList, PackListEntry, Trek, TrekEntry
from ..outings import Step, follow, story
from ..places import entries_url
from ..statistics import hints, suggestion_count
from ..weights import group_by_category, summarize, target_gap


def pack_list_index(request):
    form = PackListForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        pack_list = form.save(commit=False)
        pack_list.owner = request.user
        pack_list.save()
        return redirect("packing:edit", pk=pack_list.pk)
    # Every Entry of every Pack List in one query, not two queries per list. Same for the Treks.
    entries = Prefetch("entries", queryset=PackListEntry.objects.select_related("gear_item__category"))
    by_list = {}
    for trek in _with_entries(request.user.treks):
        by_list.setdefault(trek.source_pack_list_id, []).append(trek)
    lists = []
    for pl in request.user.pack_lists.prefetch_related(entries):
        tale = story(list(pl.entries.all()), by_list.get(pl.pk, []))
        lists.append({"pack_list": pl, "story": tale})
    unfiled = by_list.get(None, [])
    steps = [(s, row["pack_list"]) for row in lists for s in (*row["story"].planned, *row["story"].gone)]
    steps += [(Step(trek=t, base=summarize(t.entries.all()).base), None) for t in unfiled]
    steps.sort(key=lambda pair: (pair[0].trek.start_date, pair[0].trek.pk), reverse=True)
    # Every Trek not Done yet, then the latest ones: about as many rows as there are lists, so both columns match.
    room = min(max(len(lists), 4), 8) - sum(1 for s, _list in steps if not s.trek.is_done)
    shown = []
    for step, pack_list in steps:
        if step.trek.is_done:
            room -= 1
        if not step.trek.is_done or room >= 0:
            shown.append((step, pack_list))
    return render(request, "packing/index.html", {
        "nav": "lists", "lists": lists, "form": form, "units": request.user.units, "treks": shown,
        "next": True,  # no Trek at hand in the top bar: this page shows it
        "trek_count": len(steps), "unfiled": unfiled,
        "unfiled_ahead": any(not t.is_done and not t.has_left for t in unfiled), "this_year": timezone.localdate().year,
    })


def _with_entries(treks):
    return treks.prefetch_related(Prefetch("entries", queryset=TrekEntry.objects.select_related("gear_item__category")))


def treks_button(pack_list):
    """The Treks button of the list's page; none for a list never taken out."""
    treks = list(pack_list.treks.all())
    return {"shown": bool(treks), "to_close": any(t.has_left and not t.is_done for t in treks),
            "count": sum(1 for t in treks if t.is_done or t.has_left)}


def plan_form(data=None):
    today = timezone.localdate()
    return PlanTrekForm(data, initial={"start_date": today + datetime.timedelta(days=7),
                                       "end_date": today + datetime.timedelta(days=9)})


def _container(request, kind, pk):
    """The Pack List or Trek whose Entries are edited; a Done Trek can no longer be edited."""
    if kind == "trek":
        trek = get_object_or_404(Trek, pk=pk, owner=request.user)
        if trek.is_done:
            raise PermissionDenied("A Done Trek can no longer be edited.")
        if trek.follows_list:
            raise PermissionDenied("This Trek follows its Pack List: change the list.")
        return trek
    return get_object_or_404(PackList, pk=pk, owner=request.user)


def _entry(request, kind, pk, entry_pk):
    container = _container(request, kind, pk)
    return container, get_object_or_404(container.entries, pk=entry_pk)


def _editor_context(request, container, kind="list"):
    entries = list(container.entries.select_related("gear_item__category"))
    summary = summarize(entries)
    user = request.user
    found = hints(container, entries) if kind == "list" else {}
    for e in entries:
        e.hint = found.get(e.pk)
    return {
        "nav": "lists",
        "kind": kind,
        "container": container,
        "pack_list": container if kind == "list" else None,
        "trek": container if kind == "trek" else None,
        "entries_url": entries_url(container),
        "groups": group_by_category(entries, user.categories.all()),
        "summary": summary,
        "target": target_gap(summary.base, container.target_base_weight_grams) if kind == "list" else None,
        "units": user.units,
        "entry_count": len(entries),
    }


def _render_editor(request, container, kind="list", part=None, entry=None):
    """The editor's page; to htmx, only the part an action changed: the template named part.

    Sending back the whole editor after every click weighed about 90 KB for 40 Entries. With entry, the
    Entry an action changed or removed, the context also has that Entry, its Category and the Category's
    weight: None once the Category has no Entries left.
    """
    if "elsewhere" in request.POST:  # from the page of a Gear Item, which shows nothing of the editor
        return HttpResponse(status=204)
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
        context.update(plan_form=plan_form(), treks_button=treks_button(container))
        context["suggestions"] = suggestion_count(container)
    return render(request, template, context)


def pack_list_edit(request, pk, planning=None):
    """planning is the form of a Trek that could not be planned, to show again with its errors."""
    pack_list = get_object_or_404(PackList, pk=pk, owner=request.user)
    form = PackListForm(request.POST or None, instance=pack_list, units=request.user.units)
    if request.method == "POST" and planning is None:
        if form.is_valid():
            form.save()
            messages.success(request, _("Saved."))
        elif "name" in form.errors:
            messages.error(request, _("A Pack List needs a name."))
        else:
            messages.error(request, _("The Target Base Weight must be a weight of 0 or more."))
        return redirect("packing:edit", pk=pk)
    for trek in pack_list.treks.all():
        if trek.follows_list:
            follow(trek)
    context = _editor_context(request, pack_list)
    context["form"] = PackListForm(instance=pack_list, units=request.user.units) if planning else form
    context.update(plan_form=planning or plan_form(), open_plan=planning is not None or "plan" in request.GET, treks_button=treks_button(pack_list))
    context["suggestions"] = suggestion_count(pack_list)
    context["can_compare"] = request.user.pack_lists.exclude(pk=pack_list.pk).exists()
    return render(request, "packing/edit.html", context)


# How an Entry is taken. The sheet beside the page shows a Gear Item again when its Entries change.
WAYS = ("packed", "worn", "consumable")
ENTRIES_EVENT = "doger:entries"


def _changed(response):
    response["HX-Trigger"] = json.dumps({ENTRIES_EVENT: {}})
    return response


@require_safe
def entry_choose(request, pk, kind="list"):
    """The sheet to add Gear Items from: all that are not Retired, as the same one may have several Entries."""
    container = _container(request, kind, pk)
    held = Counter(container.entries.values_list("gear_item_id", flat=True))
    items = list(request.user.gear_items.exclude(status=GearItem.Status.RETIRED).select_related("category")
                 .prefetch_related("labels").order_by("category__position", "name"))
    for item in items:
        item.taken = held[item.pk]
    return render(request, "packing/_choose.html", {
        "items": items, "labels": request.user.labels.all(), "entries_url": entries_url(container), "units": request.user.units})


@require_POST
def entry_add(request, pk, kind="list"):
    container = _container(request, kind, pk)
    item = get_object_or_404(request.user.gear_items, pk=int_param(request.POST.get("gear_item")))
    if item.status == GearItem.Status.RETIRED:
        return HttpResponseBadRequest(_("Retired Gear Items cannot be added."))
    container.entries.create(gear_item=item, quantity=1)
    return _changed(_render_editor(request, container, kind, "_entries_added"))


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
        text = ngettext(
            "Added %(count)s Gear Item labelled #%(label)s: %(names)s.",
            "Added %(count)s Gear Items labelled #%(label)s: %(names)s.", len(to_add),
        ) % {"count": len(to_add), "label": label.name, "names": names}
    else:
        text = _("Every Gear Item labelled #%(label)s is already in this list.") % {
            "label": label.name}
    return undo.hx_snackbar(_render_editor(request, container, kind, "_entries_added"), text, also={ENTRIES_EVENT: {}})


@require_POST
def entry_update(request, pk, entry_pk, kind="list"):
    container, entry = _entry(request, kind, pk, entry_pk)
    if "quantity" in request.POST:
        with contextlib.suppress(ValueError):  # not a number: the quantity stays as it was
            entry.quantity = min(max(1, int(request.POST["quantity"])), MAX_QUANTITY)
    if request.POST.get("way") in WAYS:
        entry.worn, entry.consumable = (request.POST["way"] == way for way in ("worn", "consumable"))
    entry.save()
    return _changed(_render_editor(request, container, kind, "_entry_changed", entry))


@require_POST
def entry_remove(request, pk, entry_pk, kind="list"):
    container, entry = _entry(request, kind, pk, entry_pk)
    token = undo.remember(request, undo.snapshot_entry(container, entry))
    name = entry.gear_item.name
    entry.delete()
    return undo.hx_snackbar(_render_editor(request, container, kind, "_entry_removed", entry),
                            _("Removed %(name)s.") % {"name": name}, token, also={ENTRIES_EVENT: {}})


@require_POST
@transaction.atomic
def pack_list_duplicate(request, pk):
    original = get_object_or_404(PackList, pk=pk, owner=request.user)
    copy = PackList.objects.create(owner=request.user, name=(_("%(name)s (copy)") % {"name": original.name})[:120],
                                   description=original.description,
                                   target_base_weight_grams=original.target_base_weight_grams)
    PackListEntry.objects.bulk_create(
        PackListEntry(pack_list=copy, gear_item_id=e.gear_item_id, quantity=e.quantity,
                      worn=e.worn, consumable=e.consumable)
        for e in original.entries.all()
    )
    messages.success(request, _("Duplicated %(name)s.") % {"name": original.name})
    return redirect("packing:edit", pk=copy.pk)


@require_POST
def pack_list_delete(request, pk):
    """Ticket 26: deletes at once; the snackbar offers Undo."""
    pack_list = get_object_or_404(PackList, pk=pk, owner=request.user)
    token = undo.remember(request, undo.snapshot_pack_list(pack_list))
    pack_list.delete()
    undo.snackbar(request, _("Deleted %(name)s.") % {"name": pack_list.name}, token)
    return redirect("packing:index")


@require_POST
def undo_deletion(request, token):
    """Ticket 26: the Undo button of a snackbar. A Pack List or Trek opens again; an Entry's page reloads."""
    restored = undo.undo(request, token)
    if request.headers.get("HX-Request"):  # the Gear page, which then shows its gear again in place
        text = _("Too late to undo.") if restored is None else _("Restored.")
        return undo.hx_snackbar(HttpResponse(status=204), text, also={"doger:undone": {}})
    if restored is None:
        messages.info(request, _("Too late to undo."))
        return redirect("packing:index")
    messages.success(request, _("Restored %(name)s.") % {"name": restored.name} if restored.kind == "deleted"
                     else _("Restored."))
    if restored.kind == "deleted":
        return redirect("packing:trek" if isinstance(restored.obj, Trek) else "packing:edit", pk=restored.obj.pk)
    back = request.POST.get("next")
    if back and url_has_allowed_host_and_scheme(back, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return redirect(back)
    if restored.kind == "gear":
        return redirect("gear:inventory")
    container = restored.obj
    return redirect("packing:trek_entries" if isinstance(container, Trek) else "packing:edit", pk=container.pk)
