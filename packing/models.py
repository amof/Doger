from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q


class PackList(models.Model):
    """A reusable template listing the Gear Items to bring for a kind of outing."""

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="pack_lists")
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class EntryBase(models.Model):
    """One line of a Pack List or Trek: a Gear Item, how many are taken, Worn or Consumable."""

    gear_item = models.ForeignKey("gear.GearItem", on_delete=models.CASCADE, related_name="+")
    quantity = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    worn = models.BooleanField(default=False)
    consumable = models.BooleanField(default=False)

    class Meta:
        abstract = True

    @property
    def is_base(self):
        return not self.worn and not self.consumable

    def weight_grams(self):
        return self.gear_item.weight_grams * self.quantity


class PackListEntry(EntryBase):
    pack_list = models.ForeignKey(PackList, on_delete=models.CASCADE, related_name="entries")

    class Meta:
        ordering = ["id"]
        verbose_name_plural = "pack list entries"
        constraints = [
            models.CheckConstraint(condition=~Q(worn=True, consumable=True), name="packlist_entry_worn_xor_consumable"),
        ]
