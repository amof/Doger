"""Ticket 13: Planned Treks and the packing checklist (ADR 0001)."""

import datetime

from django import forms
from django.contrib import messages
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from gear.models import GearItem

from .models import PackList, Trek, TrekEntry
from .views import _render_editor
from .weights import group_by_category, summarize


class TrekForm(forms.ModelForm):
    class Meta:
        model = Trek
        fields = ["name", "start_date", "end_date", "distance_km", "notes"]
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "e.g. Lac de l'Eychauda loop"}),
            "start_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "end_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "distance_km": forms.NumberInput(attrs={"min": 0, "step": "0.1", "placeholder": "optional"}),
            "notes": forms.Textarea(attrs={"rows": 3}),
        }

    def clean(self):
        data = super().clean()
        start, end = data.get("start_date"), data.get("end_date")
        if start and end and end < start:
            self.add_error("end_date", "A Trek cannot end before it starts.")
        return data


class NewTrekForm(TrekForm):
    source = forms.ModelChoiceField(queryset=PackList.objects.none(), required=False, label="Copy Entries from",
                                    empty_label="Nothing — start empty")

    class Meta(TrekForm.Meta):
        fields = ["name", "start_date", "end_date", "distance_km"]

    def __init__(self, *args, owner, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["source"].queryset = owner.pack_lists.all()


@transaction.atomic
def start_trek(owner, form):
    """Create the Trek; copy the source Pack List's Entries except Retired gear. Returns (trek, left_out)."""
    trek = form.save(commit=False)
    trek.owner = owner
    source = form.cleaned_data.get("source")
    trek.source_pack_list = source
    trek.save()
    left_out = []
    if source:
        for e in source.entries.select_related("gear_item"):
            if e.gear_item.status == GearItem.Status.RETIRED:
                left_out.append(e.gear_item.name)
                continue
            TrekEntry.objects.create(trek=trek, gear_item=e.gear_item, quantity=e.quantity,
                                     worn=e.worn, consumable=e.consumable)
    return trek, left_out


def trek_index(request):
    user = request.user
    today = timezone.localdate()
    initial = {"start_date": today, "end_date": today + datetime.timedelta(days=2)}
    source = user.pack_lists.filter(pk=request.GET.get("from") or 0).first()
    if source:
        initial.update(name=source.name, source=source)
    form = NewTrekForm(request.POST or None, owner=user, initial=initial)
    if request.method == "POST" and form.is_valid():
        trek, left_out = start_trek(user, form)
        if left_out:
            messages.warning(request, "Retired gear was not copied: " + ", ".join(left_out) + ".")
        return redirect("packing:trek", pk=trek.pk)
    treks = list(user.treks.all())
    return render(request, "packing/treks.html", {
        "nav": "treks", "form": form,
        "planned": [t for t in treks if not t.is_done], "done": [t for t in treks if t.is_done],
        "open_form": bool(source) or request.method == "POST",
    })


def _checklist_context(request, trek):
    entries = list(trek.entries.select_related("gear_item__category"))
    packed = sum(1 for e in entries if e.packed)
    return {
        "nav": "treks", "trek": trek, "units": request.user.units,
        "groups": [(c, rows, sum(1 for e in rows if e.packed)) for c, rows, _ in group_by_category(entries, request.user.categories.all())],
        "summary": summarize(entries),
        "packed": packed, "total": len(entries),
        "progress": round(100 * packed / len(entries)) if entries else 0,
    }


def trek_detail(request, pk):
    trek = get_object_or_404(Trek, pk=pk, owner=request.user)
    form = TrekForm(request.POST or None, instance=trek)
    if request.method == "POST":
        if form.is_valid():
            form.save()
            messages.success(request, "Saved.")
            return redirect("packing:trek", pk=pk)
    context = _checklist_context(request, trek)
    context["form"] = form
    return render(request, "packing/trek.html", context)


@require_POST
def toggle_packed(request, pk, entry_pk):
    trek = get_object_or_404(Trek, pk=pk, owner=request.user, status=Trek.Status.PLANNED)
    entry = get_object_or_404(trek.entries, pk=entry_pk)
    entry.packed = not entry.packed
    entry.save(update_fields=["packed"])
    return render(request, "packing/_checklist.html", _checklist_context(request, trek))


def trek_entries(request, pk):
    trek = get_object_or_404(Trek, pk=pk, owner=request.user)
    if trek.is_done:
        return redirect("packing:trek", pk=pk)
    return _render_editor(request, trek, "trek")


def trek_delete(request, pk):
    trek = get_object_or_404(Trek, pk=pk, owner=request.user)
    if request.method == "POST":
        trek.delete()
        messages.success(request, f"Deleted {trek.name}.")
        return redirect("packing:treks")
    return render(request, "packing/trek_confirm_delete.html", {"nav": "treks", "trek": trek})
