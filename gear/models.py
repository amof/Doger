from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models.functions import Lower

from .images import image_path

DEFAULT_CATEGORIES = [
    "Shelter", "Sleep System", "Pack", "Kitchen", "Water", "Clothing",
    "Electronics", "First Aid & Hygiene", "Navigation & Tools", "Food", "Misc",
]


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
        return self.name

    @classmethod
    def create_defaults(cls, owner):
        cls.objects.bulk_create(
            cls(owner=owner, name=name, position=i) for i, name in enumerate(DEFAULT_CATEGORIES)
        )


def folded(name):
    """A name as compared ignoring case, for every letter: SQLite's iexact and LOWER() fold ASCII letters only,
    so "Équipement" and "équipement" differ there. Compare names with this, in Python."""
    return name.casefold()


def normalise_label(text):
    """'#Winter Camping ' → 'winter-camping'"""
    return "-".join(text.strip().lstrip("#").lower().split())[:40]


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
        OWNED = "owned", "Owned"
        WISHLIST = "wishlist", "Wishlist"
        RETIRED = "retired", "Retired"

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="gear_items")
    # RESTRICT, not PROTECT: a Category holding Gear Items still cannot be deleted on its own,
    # but deleting its owner removes both.
    category = models.ForeignKey(Category, on_delete=models.RESTRICT, related_name="gear_items")
    name = models.CharField(max_length=150)
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.OWNED)
    brand = models.CharField(max_length=100, blank=True)
    model = models.CharField(max_length=150, blank=True)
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
