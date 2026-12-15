from django.core.management.base import BaseCommand, CommandError

from instance.models import InstanceSettings


class Command(BaseCommand):
    help = "Print a new one-time code for the setup page (replaces the previous one)."

    def handle(self, *args, **options):
        instance = InstanceSettings.load()
        if instance.is_set_up:
            raise CommandError("Doger is already set up; the setup page is closed.")
        self.stdout.write(f"Setup code: {instance.new_setup_code()}")
