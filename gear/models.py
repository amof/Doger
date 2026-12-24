from functools import cache
from urllib.parse import urlsplit

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone, translation
from django.utils.translation import gettext_lazy as _
from django.utils.translation import pgettext, pgettext_lazy

from doger.names import folded

from .images import image_path

# The Categories every User starts with, stored in English. As long as a Category has one of these names, in any
# of Doger's languages, it is shown in the language of the page; once renamed, as the User wrote it.
DEFAULT_CATEGORIES = [
    pgettext_lazy("Category", "Shelter"), pgettext_lazy("Category", "Sleep System"), pgettext_lazy("Category", "Pack"),
    pgettext_lazy("Category", "Kitchen"), pgettext_lazy("Category", "Water"), pgettext_lazy("Category", "Clothing"),
    pgettext_lazy("Category", "Electronics"), pgettext_lazy("Category", "First Aid & Hygiene"),
    pgettext_lazy("Category", "Navigation & Tools"), pgettext_lazy("Category", "Food"), pgettext_lazy("Category", "Misc"),
]


@cache
def _default_names():
    """Every language's name of each default Category → its place in DEFAULT_CATEGORIES."""
    names = {}
    for code, _language in settings.LANGUAGES:
        with translation.override(code):
            for place, name in enumerate(DEFAULT_CATEGORIES):
                names.setdefault(str(name), place)
    return names


@cache
def _folded_default_names():
    return {folded(name): place for name, place in _default_names().items()}


def category_key(name):
    """Category names are the same when their keys are: case does not count, nor the language of a default one."""
    return _folded_default_names().get(folded(name), folded(name))


def fallback_category_name():
    """The Category of imported gear that names none: "Misc", in the language in use."""
    return pgettext("Category", "Misc")


def fallback_category(categories):
    """Among these, the default "Misc", else the first."""
    misc = category_key("Misc")
    return next((c for c in categories if category_key(c.name) == misc), None) or next(iter(categories), None)


class Category(models.Model):
    """A User-editable group that each Gear Item is filed under."""

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="categories")
    name = models.CharField(max_length=80)
    position = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["position", "name"]
        verbose_name_plural = "categories"
        constraints = [
            models.UniqueConstraint("owner", Lower("name"), name="unique_category_name_per_owner"),
        ]

    def __str__(self):
        """The name to show: a default one in the language in use. name is the one stored."""
        place = _default_names().get(self.name)
        return self.name if place is None else str(DEFAULT_CATEGORIES[place])

    @property
    def default_place(self):
        """Its place in DEFAULT_CATEGORIES, which has an icon for each, in any language; None for the User's own."""
        place = category_key(self.name)
        return place if isinstance(place, int) else None

    @classmethod
    def add_last(cls, owner, name):
        """A new Category, after the others."""
        last = owner.categories.aggregate(last=models.Max("position"))["last"]
        return owner.categories.create(name=name[:80], position=0 if last is None else last + 1)

    @classmethod
    def create_defaults(cls, owner):
        with translation.override("en"):
            cls.objects.bulk_create(
                cls(owner=owner, name=str(name), position=i) for i, name in enumerate(DEFAULT_CATEGORIES)
            )


def normalise_label(text):
    """'#Winter Camping ' → 'winter-camping'. No commas: they separate Labels in the form of a Gear Item."""
    return "-".join(text.replace(",", " ").strip().lstrip("#").lower().split())[:40]


class Label(models.Model):
    """A free-form tag marking a facet that cuts across Categories (ticket 07)."""

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="labels")
    name = models.CharField(max_length=40)

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["owner", "name"], name="unique_label_per_owner")]

    def __str__(self):
        return self.name

    @classmethod
    def forget_unused(cls, owner):
        """Labels no Gear Item carries any more disappear from suggestions and filters."""
        cls.objects.filter(owner=owner, gear_items=None).delete()


class GearItem(models.Model):
    """A physical piece of equipment a User owns."""

    class Status(models.TextChoices):
        OWNED = "owned", _("Owned")
        WISHLIST = "wishlist", _("Wishlist")
        RETIRED = "retired", _("Retired")

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="gear_items")
    # RESTRICT, not PROTECT: a Category holding Gear Items still cannot be deleted on its own,
    # but deleting its owner removes both.
    category = models.ForeignKey(Category, on_delete=models.RESTRICT, related_name="gear_items")
    name = models.CharField(max_length=150)
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.OWNED)
    brand = models.CharField(max_length=100, blank=True)
    weight_grams = models.PositiveIntegerField("weight per unit (g)", default=0)
    quantity_owned = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    price = models.DecimalField(max_digits=9, decimal_places=2, null=True, blank=True,
                                validators=[MinValueValidator(0)])
    purchase_date = models.DateField(null=True, blank=True)
    product_url = models.URLField("product URL", max_length=500, blank=True)
    notes = models.TextField(blank=True)
    image = models.ImageField(upload_to=image_path, blank=True)
    labels = models.ManyToManyField(Label, blank=True, related_name="gear_items")
    # Ticket 28: the Gear Item this one would replace; a lighter one makes a Swap.
    replaces = models.ForeignKey("self", on_delete=models.SET_NULL, null=True, blank=True,
                                 related_name="replaced_by")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.brand} {self.name}".strip()

    @property
    def total_weight_grams(self):
        return self.weight_grams * self.quantity_owned

    @property
    def product_site(self):
        """Where its product page is, as one says it: "durstongear.com"."""
        return (urlsplit(self.product_url).hostname or "").removeprefix("www.")

    @property
    def age(self):
        """Whole years since it was bought, if Doger knows when."""
        if self.purchase_date is None:
            return None
        today, bought = timezone.localdate(), self.purchase_date
        return max(0, today.year - bought.year - ((today.month, today.day) < (bought.month, bought.day)))

    @property
    def lighter_by(self):
        """Grams saved by carrying it rather than the one it replaces; 0 when it is heavier or replaces none."""
        return max(0, self.replaces.weight_grams - self.weight_grams) if self.replaces else 0

    @property
    def heavier_by(self):
        return max(0, self.weight_grams - self.replaces.weight_grams) if self.replaces else 0
