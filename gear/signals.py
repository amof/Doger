from functools import partial

from django.conf import settings
from django.db import transaction
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from .images import delete_photo, forget_tmp_images_of
from .models import Category, GearItem


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def give_new_users_the_default_categories(sender, instance, created, raw=False, **kwargs):
    if created and not raw:
        Category.create_defaults(instance)


# Files go once the deletion is certain: a transaction that fails puts the Gear Items back, not their photos. robust:
# a file that cannot be deleted is logged, and the others go all the same.

@receiver(post_delete, sender=GearItem)
def delete_the_image_file(sender, instance, **kwargs):
    if instance.image:
        transaction.on_commit(partial(delete_photo, instance.image.storage, instance.image.name), robust=True)


@receiver(post_delete, sender=settings.AUTH_USER_MODEL)
def delete_the_fetched_images(sender, instance, **kwargs):
    transaction.on_commit(partial(forget_tmp_images_of, instance.pk), robust=True)
