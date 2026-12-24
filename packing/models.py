import secrets

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import pgettext_lazy


class Shareable(models.Model):
    """A Share Link: a token set while sharing is on, a new one each time it is switched on."""

    share_token = models.CharField(max_length=32, unique=True, null=True, blank=True, editable=False)
    share_prefix = "/s/"

    class Meta:
        abstract = True

    def share(self):
        self.share_token = secrets.token_urlsafe(12)
        self.save(update_fields=["share_token"])

    def unshare(self):
        self.share_token = None
        self.save(update_fields=["share_token"])

    @property
    def share_url(self):
        return f"{settings.BASE_URL}{self.share_prefix}{self.share_token}/" if self.share_token else ""


class PackList(Shareable):
    """A reusable template listing the Gear Items to bring for a kind of outing."""

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="pack_lists")
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True)
    # Ticket 29: the Base Weight the User aims for with this list, if any.
    target_base_weight_grams = models.PositiveIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name



# The most of one Gear Item an Entry takes; larger numbers are typing mistakes (and overflow the database).
MAX_QUANTITY = 9999


class EntryBase(models.Model):
    """One line of a Pack List or Trek: a Gear Item, how many are taken, Worn or Consumable."""

    gear_item = models.ForeignKey("gear.GearItem", on_delete=models.CASCADE, related_name="+")
    quantity = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])
    worn = models.BooleanField(default=False)
    consumable = models.BooleanField(default=False)

    class Meta:
        abstract = True

    def __str__(self):
        return f"{self.quantity} × {self.gear_item}"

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

    @property
    def container(self):
        return self.pack_list


class Trek(Shareable):
    """A dated outing with its own Entries, copied from a Pack List or started empty."""

    class Status(models.TextChoices):
        PLANNED = "planned", pgettext_lazy("Trek", "Planned")
        DONE = "done", pgettext_lazy("Trek", "Done")

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="treks")
    name = models.CharField(max_length=120)
    start_date = models.DateField()
    end_date = models.DateField()
    distance_km = models.DecimalField("distance (km)", max_digits=7, decimal_places=1, null=True, blank=True,
                                      validators=[MinValueValidator(0)])
    notes = models.TextField(blank=True)
    status = models.CharField(max_length=8, choices=Status.choices, default=Status.PLANNED)
    source_pack_list = models.ForeignKey(PackList, on_delete=models.SET_NULL, null=True, blank=True,
                                         related_name="treks", help_text="For information only.")
    done_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    share_prefix = "/s/t/"

    class Meta:
        ordering = ["-start_date", "-pk"]
        constraints = [
            models.CheckConstraint(condition=Q(end_date__gte=models.F("start_date")), name="trek_ends_after_it_starts"),
        ]

    def __str__(self):
        return self.name

    @property
    def nights(self):
        return (self.end_date - self.start_date).days

    @property
    def is_done(self):
        return self.status == self.Status.DONE

    @property
    def has_left(self):
        """From the day after it starts: on the first morning the User may still be packing."""
        return timezone.localdate() > self.start_date

    @property
    def follows_list(self):
        """Until it leaves, a Trek has no contents of its own: it shows its Pack List (see contents.py)."""
        return not self.is_done and not self.has_left and self.source_pack_list_id is not None


class TrekEntry(EntryBase):
    trek = models.ForeignKey(Trek, on_delete=models.CASCADE, related_name="entries")
    packed = models.BooleanField(default=False)
    # Set when the Trek is marked Done (ticket 14).
    frozen_weight_grams = models.PositiveIntegerField(null=True, blank=True)
    # Stayed in the pack the whole time: marked by the User once the Trek has left, if they like.
    unused = models.BooleanField(default=False)

    class Meta:
        ordering = ["id"]
        verbose_name_plural = "trek entries"
        constraints = [
            models.CheckConstraint(condition=~Q(worn=True, consumable=True), name="trek_entry_worn_xor_consumable"),
        ]

    @property
    def container(self):
        return self.trek

    def weight_grams(self):
        if self.frozen_weight_grams is not None:
            return self.frozen_weight_grams * self.quantity
        return super().weight_grams()
