from django import forms

from .models import GearItem


class GearItemForm(forms.ModelForm):
    class Meta:
        model = GearItem
        fields = ["name", "brand", "model", "category", "weight_grams", "quantity_owned",
                  "price", "purchase_date", "product_url", "notes"]
        labels = {"weight_grams": "Weight per unit", "quantity_owned": "Quantity owned"}
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": "e.g. Microlight Alpine jacket", "autofocus": True}),
            "brand": forms.TextInput(attrs={"list": "brands", "placeholder": "Start typing…", "autocomplete": "off"}),
            "model": forms.TextInput(attrs={"placeholder": "Size, version, colour…"}),
            "weight_grams": forms.NumberInput(attrs={"min": 0, "placeholder": "0"}),
            "quantity_owned": forms.NumberInput(attrs={"min": 1}),
            "price": forms.NumberInput(attrs={"min": 0, "step": "0.01", "placeholder": "0"}),
            "purchase_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "product_url": forms.URLInput(attrs={"placeholder": "https://…"}),
            "notes": forms.Textarea(attrs={"rows": 3, "placeholder": "Size M, re-proofed 2025, hood fits over helmet…"}),
        }

    def __init__(self, *args, owner, **kwargs):
        super().__init__(*args, **kwargs)
        self.owner = owner
        # Only the User's own Categories can be chosen.
        self.fields["category"].queryset = owner.categories.all()
        self.fields["category"].empty_label = None

    def save(self, commit=True):
        self.instance.owner = self.owner
        return super().save(commit)
