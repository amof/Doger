"""Treks: planned from their Pack List, packed with a checklist, corrected once back, and kept in the journal."""

from django.contrib import messages
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from doger.params import int_param
from gear.models import GearItem

from .. import undo
from ..forms import MarkDoneForm, TrekForm
from ..models import PackList, PackListEntry, Trek
from ..outings import changes, follow, journal, story
from ..weights import group_by_category, summarize, target_gap
from .lists import _editor_context, _render_editor, _with_entries, pack_list_edit, plan_form


@transaction.atomic
def list_treks(request, pk):
    """A Pack List's Treks and how it evolved; a POST plans one more, which shows the list until it leaves."""
    pack_list = get_object_or_404(PackList, pk=pk, owner=request.user)
    if request.method != "POST":
        entries = list(pack_list.entries.select_related("gear_item__category"))
        return render(request, "packing/list_treks.html", {
            "nav": "lists", "pack_list": pack_list, "story": story(entries, _with_entries(pack_list.treks)),
            "target": target_gap(summarize(entries).base, pack_list.target_base_weight_grams),
            "units": request.user.units, "plan_form": plan_form(),
        })
    form = plan_form(request.POST)
    if not form.is_valid():
        return pack_list_edit(request, pk, planning=form)
    trek = form.save(commit=False)
    trek.owner, trek.source_pack_list = request.user, pack_list
    trek.save()
    follow(trek)  # also when it already left: a Trek noted down afterwards starts from the list as it is today
    return redirect("packing:trek", pk=trek.pk)


def trek_index(request):
    """The journal, every Trek by year. Other pages open it on a Pack List, a Gear Item or a year."""
    user = request.user
    q = request.GET.get("q", "").strip()
    pack_list = user.pack_lists.filter(pk=int_param(request.GET.get("list")) or 0).first()
    item = user.gear_items.filter(pk=int_param(request.GET.get("gear")) or 0).first()
    year = int_param(request.GET.get("year"))
    treks = _with_entries(user.treks.select_related("source_pack_list"))
    if pack_list:
        treks = treks.filter(source_pack_list=pack_list)
    if item:
        treks = treks.filter(entries__gear_item=item).distinct()
    ahead, years = journal(treks, q, year)
    filtered = bool(q or pack_list or item or year)
    for n, y in enumerate(years):
        y.unfolded = filtered or n < 2
    return render(request, "packing/treks.html", {
        "nav": "lists", "ahead": ahead, "years": years, "q": q, "pack_list": pack_list, "item": item, "year": year,
        "filtered": filtered, "pack_lists": user.pack_lists.all(), "units": user.units,
        "count": len(ahead) + sum(len(y.steps) for y in years),
    })


@require_POST
@transaction.atomic
def trek_file(request, pk):
    """Put a Trek that has no Pack List in one, or make a new one from what it carried."""
    trek = get_object_or_404(Trek, pk=pk, owner=request.user, source_pack_list=None)
    if request.POST.get("list") == "new":
        pack_list = PackList.objects.create(owner=request.user, name=trek.name)
        PackListEntry.objects.bulk_create(
            PackListEntry(pack_list=pack_list, gear_item_id=e.gear_item_id, quantity=e.quantity, worn=e.worn,
                          consumable=e.consumable)
            for e in trek.entries.exclude(gear_item__status=GearItem.Status.RETIRED))
    else:
        pack_list = get_object_or_404(request.user.pack_lists, pk=int_param(request.POST.get("list")))
    trek.source_pack_list = pack_list
    trek.save(update_fields=["source_pack_list"])
    messages.success(request, _("%(trek)s is now in %(list)s.") % {"trek": trek.name, "list": pack_list.name})
    return redirect("packing:edit" if request.POST.get("list") == "new" else "packing:index",
                    **({"pk": pack_list.pk} if request.POST.get("list") == "new" else {}))


def _home(trek):
    """The page a Trek is on: its Pack List's."""
    return redirect("packing:edit", pk=trek.source_pack_list_id) if trek.source_pack_list_id else redirect("packing:index")


def _trek_page(request, trek, status=200, **extra):
    """A Trek looks like its Pack List, in three modes: "pack" ticks what is in the pack, "edit" (once it
    left) corrects what was carried with the list's own editor, "done" only shows it."""
    mode = "done" if trek.is_done else "edit" if trek.has_left else "pack"
    context = _editor_context(request, trek, "trek") if mode == "edit" else _checklist_context(request, trek)
    context.update(mode=mode, **extra)
    return render(request, "packing/trek.html", context, status=status)


def _checklist_context(request, trek):
    entries = list(trek.entries.select_related("gear_item__category"))
    packed = sum(1 for e in entries if e.packed)
    summary = summarize(entries)
    return {
        "nav": "lists", "trek": trek, "units": request.user.units,
        "groups": [(c, rows, sum(1 for e in rows if e.packed), grams)
                   for c, rows, grams in group_by_category(entries, request.user.categories.all())],
        "summary": summary,
        "target": target_gap(summary.base, trek.source_pack_list.target_base_weight_grams) if trek.follows_list else None,
        "packed": packed, "total": len(entries),
        "progress": round(100 * packed / len(entries)) if entries else 0,
        "since": changes(entries, trek.source_pack_list.entries.select_related("gear_item"))
        if trek.source_pack_list and not trek.follows_list else None,
    }


def trek_detail(request, pk):
    trek = get_object_or_404(Trek, pk=pk, owner=request.user)
    if trek.follows_list:
        follow(trek)
    form = TrekForm(request.POST or None, instance=trek)
    if trek.is_done:
        # Dates, distance and Entries are history now; only name and notes stay editable.
        for name in ("start_date", "end_date", "distance_km"):
            form.fields[name].disabled = True
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, _("Saved."))
        return redirect("packing:trek", pk=pk)
    done_form = None if trek.is_done else MarkDoneForm(
        trek=trek, initial={"end_date": trek.end_date, "distance_km": trek.distance_km})
    return _trek_page(request, trek, form=form, done_form=done_form)


@require_POST
def toggle_packed(request, pk, entry_pk):
    trek = get_object_or_404(Trek, pk=pk, owner=request.user, status=Trek.Status.PLANNED)
    entry = get_object_or_404(trek.entries, pk=entry_pk)
    entry.packed = not entry.packed
    entry.save(update_fields=["packed"])
    return render(request, "packing/_checklist.html", {**_checklist_context(request, trek), "oob": True})


@require_POST
def toggle_unused(request, pk, entry_pk):
    """Mark what stayed in the pack the whole time, once the Trek has left; the list's statistics count it."""
    trek = get_object_or_404(Trek, pk=pk, owner=request.user)
    if not trek.is_done and not trek.has_left:
        raise Http404("This Trek has not left yet.")
    entry = get_object_or_404(trek.entries.select_related("gear_item"), pk=entry_pk)
    entry.unused = not entry.unused
    entry.save(update_fields=["unused"])
    return render(request, "packing/_unused_flag.html", {"trek": trek, "e": entry})


def trek_entries(request, pk):
    trek = get_object_or_404(Trek, pk=pk, owner=request.user)
    if trek.is_done or trek.has_left:  # the Trek's own page
        return redirect("packing:trek", pk=pk)
    if trek.follows_list:
        return redirect("packing:edit", pk=trek.source_pack_list_id)
    return _render_editor(request, trek, "trek")


def trek_delete(request, pk):
    """A Planned Trek is deleted at once with Undo (ticket 26); a Done Trek is history, so it asks first."""
    trek = get_object_or_404(Trek, pk=pk, owner=request.user)
    if request.method == "POST":
        token = None if trek.is_done else undo.remember(request, undo.snapshot_trek(trek))
        trek.delete()
        undo.snackbar(request, _("Deleted %(name)s.") % {"name": trek.name}, token)
        return _home(trek)
    return render(request, "packing/trek_confirm_delete.html", {"nav": "lists", "trek": trek})


@transaction.atomic
def mark_done(trek, data, wishlist):
    for item in wishlist:
        if data[f"resolve_{item.pk}"] == "owned":
            item.status = GearItem.Status.OWNED
            item.save(update_fields=["status", "updated_at"])
        else:
            trek.entries.filter(gear_item=item).delete()
    # Freeze weights: later edits to Gear Items do not change a Done Trek.
    for entry in trek.entries.select_related("gear_item"):
        entry.frozen_weight_grams = entry.gear_item.weight_grams
        entry.save(update_fields=["frozen_weight_grams"])
    trek.end_date = data["end_date"]
    trek.distance_km = data["distance_km"]
    trek.status = Trek.Status.DONE
    trek.done_at = timezone.now()
    trek.save()


@require_POST
def trek_mark_done(request, pk):
    trek = get_object_or_404(Trek, pk=pk, owner=request.user, status=Trek.Status.PLANNED)
    form = MarkDoneForm(request.POST, trek=trek)
    if form.is_valid():
        mark_done(trek, form.cleaned_data, form.wishlist)
        messages.success(request, _("%(name)s is Done. Its weights are frozen and it counts toward Usage.")
                         % {"name": trek.name})
        return redirect("packing:trek", pk=pk)
    return _trek_page(request, trek, status=400, form=TrekForm(instance=trek), done_form=form, open_done=True)
