"""Treks: planned from their Pack List, packed with a checklist, corrected once back."""

from django.contrib import messages
from django.db import transaction
from django.db.models import OuterRef, Subquery
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from doger.params import int_param
from gear.models import GearItem

from .. import contents, undo
from ..forms import MarkDoneForm, TrekForm
from ..models import PackList, Trek
from ..outings import changes, story
from ..weights import group_by_category, summarize, target_gap
from .lists import _editor_context, _render_editor, _with_entries, pack_list_edit, plan_form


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
    with transaction.atomic():
        trek.save()
        contents.take(trek)  # also when it already left: a Trek noted down afterwards starts from the list as it is today
    return redirect("packing:trek", pk=trek.pk)


@require_POST
@transaction.atomic
def trek_file(request, pk):
    """Put a Trek that has no Pack List in one, or make a new one from what it carried."""
    trek = get_object_or_404(Trek, pk=pk, owner=request.user, source_pack_list=None)
    if request.POST.get("list") == "new":
        pack_list = PackList.objects.create(owner=request.user, name=trek.name)
        contents.copy(trek.entries.exclude(gear_item__status=GearItem.Status.RETIRED), pack_list)
    else:
        pack_list = get_object_or_404(request.user.pack_lists, pk=int_param(request.POST.get("list")))
    trek.source_pack_list = pack_list
    trek.save(update_fields=["source_pack_list"])
    contents.follow(trek)
    messages.success(request, _("%(trek)s is now in %(list)s.") % {"trek": trek.name, "list": pack_list.name})
    if request.POST.get("list") == "new":
        return redirect("packing:edit", pk=pack_list.pk)
    return redirect(f"{reverse('packing:treks')}?trek={trek.pk}")


def _home(trek):
    """The page a Trek is on: its Pack List's."""
    return redirect("packing:edit", pk=trek.source_pack_list_id) if trek.source_pack_list_id else redirect("packing:treks")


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
    form = TrekForm(request.POST or None, instance=trek)
    if trek.is_done:
        # Dates, distance and Entries are history now; only name and notes stay editable.
        for name in ("start_date", "end_date", "distance_km"):
            form.fields[name].disabled = True
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            contents.follow(form.save())  # new dates may have it ahead again
        messages.success(request, _("Saved."))
        return redirect("packing:trek", pk=pk)
    if request.method == "POST":
        trek.refresh_from_db()  # the form has put what it refused in it, dates too: the page is about the Trek as it is
    done_form = None if trek.is_done else MarkDoneForm(
        trek=trek, initial={"end_date": trek.end_date, "distance_km": trek.distance_km})
    return _trek_page(request, trek, form=form, done_form=done_form, open_done="done" in request.GET)


@require_POST
def set_packed(request, pk, entry_pk):
    """What the box says now, not the opposite of what was saved: the User may have ticked it more than once meanwhile."""
    trek = get_object_or_404(Trek, pk=pk, owner=request.user, status=Trek.Status.PLANNED)
    entry = get_object_or_404(trek.entries, pk=entry_pk)
    entry.packed = "packed" in request.POST
    entry.save(update_fields=["packed"])
    return render(request, "packing/_checklist_ticked.html", _checklist_context(request, trek))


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
    # First: a Trek that is Done follows its list no more, not even when a wish that is bought becomes Owned.
    trek.end_date = data["end_date"]
    trek.distance_km = data["distance_km"]
    trek.status = Trek.Status.DONE
    trek.done_at = timezone.now()
    trek.save()
    bought = [item for item in wishlist if data[f"resolve_{item.pk}"] == "owned"]
    for item in bought:
        item.status = GearItem.Status.OWNED
        item.save(update_fields=["status", "updated_at"])
    for entry in trek.entries.filter(gear_item__in=[item for item in wishlist if item not in bought]):
        contents.remove(entry)
    # Freeze weights: later edits to Gear Items do not change a Done Trek.
    trek.entries.update(frozen_weight_grams=Subquery(
        GearItem.objects.filter(pk=OuterRef("gear_item")).values("weight_grams")))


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
