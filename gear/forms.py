from django import forms
from django.db.models import Q
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _

from doger import units as u
from .images import delete_photo, process_upload, tmp_image_name
from .models import GearItem, Label, category_key, normalise_label
from .storage import check_room


class GearItemForm(forms.ModelForm):
    class Meta:
        model = GearItem
        fields = ["name", "status", "brand", "category", "quantity_owned",
                  "price", "purchase_date", "product_url", "notes", "replaces"]
        labels = {
            # The name of a Gear Item is its maker's, after its Category and brand: Shelter, Durston, X-Mid 1.
            "name": _("Model"), "status": _("Status"), "brand": _("Brand"), "category": _("Category"),
            "quantity_owned": _("Quantity owned"), "price": _("Price"), "purchase_date": _("Purchase date"),
            "product_url": _("Product URL"), "notes": _("Notes"), "replaces": _("Replaces"),
        }
        help_texts = {
            "replaces": _("optional; if this one is lighter, Pack Lists holding the other suggest a Swap"),
        }
        widgets = {
            "name": forms.TextInput(attrs={"placeholder": _("e.g. Microlight Alpine jacket")}),
            "brand": forms.TextInput(attrs={"list": "brands", "placeholder": _("Start typing…"), "autocomplete": "off"}),
            "quantity_owned": forms.NumberInput(attrs={"min": 1}),
            "price": forms.NumberInput(attrs={"min": 0, "step": "0.01", "placeholder": "0"}),
            "purchase_date": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d"),
            "product_url": forms.URLInput(attrs={"placeholder": "https://…"}),
            "notes": forms.Textarea(attrs={"rows": 3, "placeholder": _("Size M, re-proofed 2025, hood fits over helmet…")}),
        }

    # Typed in the User's units, stored in grams (ticket 04).
    weight = forms.DecimalField(label=_("Weight per unit"), min_value=0, max_digits=9, decimal_places=1,
                                widget=forms.NumberInput(attrs={"min": 0, "step": "any", "placeholder": "0"}))

    # Comma-separated in the form; the chip input in doger.js fills it (ticket 07).
    labels_text = forms.CharField(label=_("Labels"), required=False, max_length=500,
                                  help_text=_("optional, for filtering; never affect totals"),
                                  widget=forms.TextInput(attrs={"placeholder": _("winter, rain…")}))

    new_image = forms.FileField(label=_("Photo"), required=False,
                                widget=forms.ClearableFileInput(attrs={"accept": "image/jpeg,image/png,image/webp"}))
    remove_image = forms.BooleanField(label=_("Remove the photo"), required=False)
    # Token of an image found by "Fetch details" (ticket 09).
    fetched_image = forms.RegexField(regex=r"^[0-9a-f]{32}$", required=False, widget=forms.HiddenInput)

    def __init__(self, *args, owner, **kwargs):
        super().__init__(*args, **kwargs)
        self.owner = owner
        self.units = owner.units
        self.unit_label = u.unit_label(self.units)
        self.currency_symbol = u.CURRENCIES.get(owner.currency, owner.currency).strip()
        if self.instance.pk:
            self.initial["weight"] = u.to_display(self.instance.weight_grams, self.units)
            self.initial["labels_text"] = ", ".join(self.instance.labels.values_list("name", flat=True))
        else:
            # Retired is only for gear you had (ticket 05).
            self.fields["status"].choices = [
                c for c in self.fields["status"].choices if c[0] != GearItem.Status.RETIRED
            ]
        self.fields["status"].widget = forms.RadioSelect(choices=self.fields["status"].choices)
        self.fields["status"].required = False
        if not self.instance.pk:
            self.initial.setdefault("status", GearItem.Status.OWNED)
            self.fields["name"].widget.attrs["autofocus"] = True
        # Only the User's own Categories can be chosen.
        self.fields["category"].queryset = owner.categories.all()
        self.fields["category"].empty_label = None
        self._replaces_choices()

    def _replaces_choices(self):
        """Ticket 28: the User's own Gear Items, by Category, except this one and Retired ones (unless chosen)."""
        field = self.fields["replaces"]
        current = self.instance.replaces_id if self.instance.pk else None
        candidates = self.owner.gear_items.select_related("category").order_by("category__position", "category__name",
                                                                               "name")
        if self.instance.pk:
            candidates = candidates.exclude(pk=self.instance.pk)
        candidates = candidates.exclude(Q(status=GearItem.Status.RETIRED) & ~Q(pk=current))
        field.queryset = candidates
        field.required = False
        groups = {}
        for item in candidates:
            label = f"{item.brand} {item.name}".strip()
            groups.setdefault(str(item.category), []).append((item.pk, label))
        field.widget.choices = [("", _("Nothing"))] + list(groups.items())

    def clean_status(self):
        return self.cleaned_data.get("status") or self.instance.status or GearItem.Status.OWNED

    def clean_new_image(self):
        uploaded = self.cleaned_data.get("new_image")
        if not uploaded:
            return None
        photo = process_upload(uploaded)
        check_room(self.owner, photo.size, replacing=self.instance.image.name if self.instance.pk else "")
        return photo

    def clean_labels_text(self):
        names = [normalise_label(part) for part in self.cleaned_data["labels_text"].split(",")]
        return list(dict.fromkeys(n for n in names if n))

    def clean_fetched_image(self):
        from django.core.files.storage import default_storage

        token = self.cleaned_data.get("fetched_image")
        if token and not default_storage.exists(tmp_image_name(self.owner, token)):
            raise forms.ValidationError(_("The fetched image has expired; fetch the details again."))
        return token

    def save(self, commit=True):
        self.instance.owner = self.owner
        # Only when it was changed: shown to a tenth of an ounce, 1 g would come back as 0 g.
        if "weight" in self.changed_data:
            self.instance.weight_grams = u.to_grams(self.cleaned_data["weight"], self.units)
        old_image = self.instance.image.name if self.instance.pk else ""
        new_image = self.cleaned_data.get("new_image")
        fetched_name = None
        if self.cleaned_data.get("fetched_image"):
            from django.core.files.base import ContentFile
            from django.core.files.storage import default_storage

            # Deleted below even when an uploaded photo wins over it.
            fetched_name = tmp_image_name(self.owner, self.cleaned_data["fetched_image"])
            if not new_image:
                with default_storage.open(fetched_name, "rb") as f:
                    new_image = ContentFile(f.read(), name="image.webp")
        if new_image or self.cleaned_data.get("remove_image"):
            self.instance.image = None
        item = super().save(commit)
        if new_image:
            item.image.save("image.webp", new_image, save=True)
        if old_image and old_image != item.image.name:
            delete_photo(item.image.storage, old_image)
        if fetched_name:
            item.image.storage.delete(fetched_name)
        labels = [Label.objects.get_or_create(owner=self.owner, name=n)[0] for n in self.cleaned_data["labels_text"]]
        item.labels.set(labels)
        Label.forget_unused(self.owner)
        return item


class CategoryNameForm(forms.Form):
    name = forms.CharField(label=_("Name"), max_length=80)

    def __init__(self, *args, owner, category=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.owner, self.category = owner, category

    def clean_name(self):
        name = " ".join(self.cleaned_data["name"].split())
        others = self.owner.categories.exclude(pk=self.category.pk) if self.category else self.owner.categories.all()
        same = next((c for c in others if category_key(c.name) == category_key(name)), None)
        if same:
            raise forms.ValidationError(gettext("You already have a Category called “%(name)s”.") % {"name": same})
        return name
