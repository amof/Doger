"""Gear that is Retired leaves the Treks that follow a Pack List, and comes back with its status (see contents.py)."""

from django.db.models.signals import post_save
from django.dispatch import receiver

from gear.models import GearItem

from .contents import gear_changed


@receiver(post_save, sender=GearItem)
def retired_gear_stays_home(sender, instance, created, raw=False, **kwargs):
    if not raw and not created:
        gear_changed(instance)
