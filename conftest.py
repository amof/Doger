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


# Users and Gear Items for the tests of every app.

@pytest.fixture
def hiker(django_user_model):
    return django_user_model.objects.create(username="hiker")


@pytest.fixture
def other(django_user_model):
    return django_user_model.objects.create(username="other")


@pytest.fixture
def signed_in(client, hiker):
    client.force_login(hiker)
    return client


@pytest.fixture
def make_item(hiker):
    def make(name="X-Mid 1", category="Shelter", owner=None, **fields):
        owner = owner or hiker
        return owner.gear_items.create(name=name, category=owner.categories.get(name=category), **fields)
    return make


@pytest.fixture
def media(settings, tmp_path):
    """An empty folder for the photos of this test."""
    settings.MEDIA_ROOT = tmp_path / "media"
    return settings.MEDIA_ROOT


@pytest.fixture(autouse=True)
def empty_cache():
    """Counts of wrong passwords must not carry from one test to the next."""
    from django.core.cache import cache

    cache.clear()
    yield
    cache.clear()


@pytest.fixture(autouse=True)
def in_english():
    """Every request sets its language for its thread, which a test shares with the next one."""
    from django.utils import translation

    translation.activate("en")
    yield
    translation.activate("en")
