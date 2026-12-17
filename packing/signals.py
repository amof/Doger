"""Treks that have not left yet follow every change of their Pack List (see outings.py)."""

from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from gear.models import GearItem

from .models import PackListEntry
from .outings import follow_all


@receiver(post_save, sender=PackListEntry)
@receiver(post_delete, sender=PackListEntry)
def planned_treks_follow_their_list(sender, instance, raw=False, **kwargs):
    if not raw:
        follow_all(source_pack_list_id=instance.pack_list_id)


@receiver(post_save, sender=GearItem)
def retired_gear_stays_home(sender, instance, created, raw=False, **kwargs):
    if not raw and not created:
        follow_all(source_pack_list__entries__gear_item=instance)
