import pytest
from django.utils import timezone


@pytest.fixture(autouse=True)
def instance_is_set_up(db):
    """Most tests run against an installation that went through the setup page."""
    from instance.models import InstanceSettings

    instance = InstanceSettings.load()
    instance.setup_completed_at = timezone.now()
    instance.save()
    return instance
