from django.conf import settings
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from .images import delete_photo, forget_tmp_images_of
from .models import Category, GearItem


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def give_new_users_the_default_categories(sender, instance, created, raw=False, **kwargs):
    if created and not raw:
        Category.create_defaults(instance)


@receiver(post_delete, sender=GearItem)
def delete_the_image_file(sender, instance, **kwargs):
    if instance.image:
        delete_photo(instance.image.storage, instance.image.name)


@receiver(post_delete, sender=settings.AUTH_USER_MODEL)
def delete_the_fetched_images(sender, instance, **kwargs):
    forget_tmp_images_of(instance.pk)
