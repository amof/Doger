"""PROTOTYPE (see outings.py): Treks that have not left yet follow every change of their Pack List."""

from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from .models import PackListEntry, Trek
from .outings import follow_all


@receiver(post_save, sender=PackListEntry)
@receiver(post_delete, sender=PackListEntry)
def planned_treks_follow_their_list(sender, instance, raw=False, **kwargs):
    if not raw:
        follow_all(instance.pack_list_id, Trek.objects.all())
