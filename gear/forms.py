from django import forms

from . import units as u
from .models import GearItem


class GearItemForm(forms.ModelForm):
    class Meta:
        model = GearItem
        fields = ["name", "status", "brand", "model", "category", "quantity_owned",
                  "price", "purchase_date", "product_url", "notes"]
        labels = {"quantity_owned": "Quantity owned"}
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "e.g. Microlight Alpine jacket", "autofocus": True}),
            "brand": forms.TextInput(attrs={"list": "brands", "placeholder": "Start typing…", "autocomplete": "off"}),
            "model": forms.TextInput(attrs={"placeholder": "Size, version, colour…"}),
            "quantity_owned": forms.NumberInput(attrs={"min": 1}),
            "price": forms.NumberInput(attrs={"min": 0, "step": "0.01", "placeholder": "0"}),
            "purchase_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "product_url": forms.URLInput(attrs={"placeholder": "https://…"}),
            "notes": forms.Textarea(attrs={"rows": 3, "placeholder": "Size M, re-proofed 2025, hood fits over helmet…"}),
        }

    # Typed in the User's units, stored in grams (ticket 04).
    weight = forms.DecimalField(label="Weight per unit", min_value=0, max_digits=9, decimal_places=1,
                                widget=forms.NumberInput(attrs={"min": 0, "step": "any", "placeholder": "0"}))

    field_order = ["name", "brand", "model", "category", "weight", "quantity_owned"]

    def __init__(self, *args, owner, **kwargs):
        super().__init__(*args, **kwargs)
        self.owner = owner
        self.units = owner.units
        self.unit_label = u.unit_label(self.units)
        self.currency_symbol = u.CURRENCIES.get(owner.currency, owner.currency).strip()
        if self.instance.pk:
            self.initial["weight"] = u.to_display(self.instance.weight_grams, self.units)
        else:
            # Retired is only for gear you had (ticket 05).
            self.fields["status"].choices = [
                c for c in self.fields["status"].choices if c[0] != GearItem.Status.RETIRED
            ]
        self.fields["status"].widget = forms.RadioSelect(choices=self.fields["status"].choices)
        self.fields["status"].required = False
        if not self.instance.pk:
            self.initial.setdefault("status", GearItem.Status.OWNED)
        # Only the User's own Categories can be chosen.
        self.fields["category"].queryset = owner.categories.all()
        self.fields["category"].empty_label = None

    def clean_status(self):
        return self.cleaned_data.get("status") or self.instance.status or GearItem.Status.OWNED

    def save(self, commit=True):
        self.instance.owner = self.owner
        self.instance.weight_grams = u.to_grams(self.cleaned_data["weight"], self.units)
        return super().save(commit)
