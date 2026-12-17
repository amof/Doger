from django import forms
from django.utils.translation import gettext_lazy as _

from doger import units as u
from gear.models import GearItem

from .models import PackList, Trek


class PackListForm(forms.ModelForm):
    class Meta:
        model = PackList
        fields = ["name", "description"]
        labels = {"name": _("Name"), "description": _("Description")}
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": _("e.g. Summer 3-day solo")}),
            "description": forms.Textarea(attrs={"rows": 2, "placeholder": _("Above the tree line, July–August, no resupply…")}),
        }

    # Ticket 29: typed in the User's units, stored in grams; empty means no target.
    target = forms.DecimalField(label=_("Target Base Weight"), required=False, min_value=0, max_digits=9,
                                decimal_places=1, widget=forms.NumberInput(attrs={"min": 0, "step": "any",
                                                                                  "placeholder": _("none")}))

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


class TrekForm(forms.ModelForm):
    class Meta:
        model = Trek
        fields = ["name", "start_date", "end_date", "distance_km", "notes"]
        labels = {"name": _("Name"), "start_date": _("Start date"), "end_date": _("End date"),
                  "distance_km": _("Distance (km)"), "notes": _("Notes")}
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": _("e.g. Lac de l'Eychauda loop")}),
            "start_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "end_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "distance_km": forms.NumberInput(attrs={"min": 0, "step": "0.1", "placeholder": _("optional")}),
            "notes": forms.Textarea(attrs={"rows": 3}),
        }

    def clean(self):
        data = super().clean()
        start, end = data.get("start_date"), data.get("end_date")
        if start and end and end < start:
            self.add_error("end_date", _("A Trek cannot end before it starts."))
        return data


class NewTrekForm(TrekForm):
    source = forms.ModelChoiceField(queryset=PackList.objects.none(), required=False, label=_("Copy Entries from"),
                                    empty_label=_("Nothing — start empty"))

    class Meta(TrekForm.Meta):
        fields = ["name", "start_date", "end_date", "distance_km"]

    def __init__(self, *args, owner, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["source"].queryset = owner.pack_lists.all()


class PlanTrekForm(TrekForm):
    """PROTOTYPE: a Trek planned from its Pack List's page, so there is no list to choose."""

    class Meta(TrekForm.Meta):
        fields = ["name", "start_date", "end_date", "distance_km"]


class MarkDoneForm(forms.Form):
    """Ticket 14: confirm end date and distance; resolve every Wishlist Gear Item first."""

    end_date = forms.DateField(label=_("End date"), widget=forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"))
    distance_km = forms.DecimalField(label=_("Distance"), required=False, min_value=0, max_digits=7, decimal_places=1,
                                     widget=forms.NumberInput(attrs={"min": 0, "step": "0.1", "placeholder": _("optional")}))

    def __init__(self, *args, trek, **kwargs):
        super().__init__(*args, **kwargs)
        self.trek = trek
        self.wishlist = list(
            GearItem.objects.filter(pk__in=trek.entries.values("gear_item"), status=GearItem.Status.WISHLIST).order_by("name")
        )
        for item in self.wishlist:
            self.fields[f"resolve_{item.pk}"] = forms.ChoiceField(
                label=item.name, choices=[("owned", _("I bought it")), ("remove", _("Remove"))], widget=forms.RadioSelect,
                error_messages={"required": _("Choose: you bought it, or remove it from this Trek.")},
            )

    def wishlist_fields(self):
        return [(item, self[f"resolve_{item.pk}"]) for item in self.wishlist]

    def clean_end_date(self):
        end = self.cleaned_data["end_date"]
        if end < self.trek.start_date:
            raise forms.ValidationError(_("A Trek cannot end before it starts."))
        return end


class SourceForm(forms.Form):
    link = forms.CharField(label=_("LighterPack share link"), required=False,
                           widget=forms.TextInput(attrs={"placeholder": "https://lighterpack.com/r/abc123"}))
    csv_file = forms.FileField(label=_("…or the CSV file you exported"), required=False,
                               widget=forms.ClearableFileInput(attrs={"accept": ".csv,text/csv"}))

    def clean(self):
        data = super().clean()
        if not data.get("link") and not data.get("csv_file"):
            raise forms.ValidationError(_("Paste a share link or choose a CSV file."))
        return data
