from django.conf import settings
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import Category


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def give_new_users_the_default_categories(sender, instance, created, raw=False, **kwargs):
    if created and not raw:
        Category.create_defaults(instance)
