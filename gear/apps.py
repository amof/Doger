from django.apps import AppConfig


class GearConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "gear"

    def ready(self):
        from . import signals  # noqa: F401
