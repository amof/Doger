"""Ticket 13: Planned Treks and the packing checklist."""

import datetime

from django import forms
from django.contrib import messages
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from doger.params import int_param
from gear.models import GearItem

from . import undo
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
    source_pk = int_param(request.GET.get("from"))
    source = user.pack_lists.filter(pk=source_pk).first() if source_pk else None
    if source:
        initial.update(name=source.name, source=source)
    form = NewTrekForm(request.POST or None, owner=user, initial=initial)
    if request.method == "POST" and form.is_valid():
        trek, left_out = start_trek(user, form)
        if left_out:
            messages.warning(request, "Retired gear was not copied: " + ", ".join(left_out) + ".")
        return redirect("packing:trek", pk=trek.pk)
    treks = list(user.treks.select_related("source_pack_list"))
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
    if trek.is_done:
        # Dates, distance and Entries are history now; only name and notes stay editable.
        for name in ("start_date", "end_date", "distance_km"):
            form.fields[name].disabled = True
    if request.method == "POST":
        if form.is_valid():
            form.save()
            messages.success(request, "Saved.")
            return redirect("packing:trek", pk=pk)
    context = _checklist_context(request, trek)
    context["form"] = form
    if trek.is_done:
        return render(request, "packing/trek_done.html", context)
    context["done_form"] = MarkDoneForm(trek=trek, initial={"end_date": trek.end_date, "distance_km": trek.distance_km})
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
    """A Planned Trek is deleted at once with Undo (ticket 26); a Done Trek is history, so it asks first."""
    trek = get_object_or_404(Trek, pk=pk, owner=request.user)
    if request.method == "POST":
        token = None if trek.is_done else undo.remember(request, undo.snapshot_trek(trek))
        trek.delete()
        undo.snackbar(request, f"Deleted {trek.name}.", token)
        return redirect("packing:treks")
    return render(request, "packing/trek_confirm_delete.html", {"nav": "treks", "trek": trek})


class MarkDoneForm(forms.Form):
    """Ticket 14: confirm end date and distance; resolve every Wishlist Gear Item first."""

    end_date = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))
    distance_km = forms.DecimalField(label="Distance", required=False, min_value=0, max_digits=7, decimal_places=1,
                                     widget=forms.NumberInput(attrs={"min": 0, "step": "0.1", "placeholder": "optional"}))

    def __init__(self, *args, trek, **kwargs):
        super().__init__(*args, **kwargs)
        self.trek = trek
        self.wishlist = list(
            GearItem.objects.filter(pk__in=trek.entries.values("gear_item"), status=GearItem.Status.WISHLIST).order_by("name")
        )
        for item in self.wishlist:
            self.fields[f"resolve_{item.pk}"] = forms.ChoiceField(
                label=item.name, choices=[("owned", "I bought it"), ("remove", "Remove")], widget=forms.RadioSelect,
                error_messages={"required": "Choose: you bought it, or remove it from this Trek."},
            )

    def wishlist_fields(self):
        return [(item, self[f"resolve_{item.pk}"]) for item in self.wishlist]

    def clean_end_date(self):
        end = self.cleaned_data["end_date"]
        if end < self.trek.start_date:
            raise forms.ValidationError("A Trek cannot end before it starts.")
        return end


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
        messages.success(request, f"{trek.name} is Done. Its weights are frozen and it counts toward Usage.")
        return redirect("packing:trek", pk=pk)
    context = _checklist_context(request, trek)
    context.update(form=TrekForm(instance=trek), done_form=form, open_done=True)
    return render(request, "packing/trek.html", context, status=400)
