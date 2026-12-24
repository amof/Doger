import re
import sys
from pathlib import Path

import pytest
from django.db import connection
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


_ROOT = Path(__file__).parent
_WRITES_ENTRIES = re.compile(r'(INSERT INTO|UPDATE|DELETE FROM) "packing_packlistentry"')


def _who_writes_entries():
    """The file of Doger that writes the Entries of a Pack List right now; None when it may."""
    frame = sys._getframe(1)
    while frame:
        code, obj = frame.f_code, frame.f_locals.get("self")
        path = Path(code.co_filename)
        if code.co_name == "delete" and "django" in path.parts:
            model = getattr(obj, "model", type(obj))  # of a QuerySet, or of the object itself
            if getattr(model, "__name__", "") in ("PackList", "GearItem", "User"):
                return None  # they take their Entries with them
        if path.is_relative_to(_ROOT) and ".venv" not in path.parts and path != Path(__file__):
            name = path.relative_to(_ROOT).as_posix()
            return None if name == "packing/contents.py" or "/tests/" in name or "/migrations/" in name else name
        frame = frame.f_back
    return None


@pytest.fixture(autouse=True)
def entries_of_a_pack_list_change_in_contents(db):
    """Elsewhere, the Treks that follow the list would be left behind. Tests may write what they start from."""
    def watch(execute, sql, params, many, context):
        if _WRITES_ENTRIES.match(sql) and (name := _who_writes_entries()):
            pytest.fail(f"{name} changes the Entries of a Pack List: packing/contents.py has to do it.")
        return execute(sql, params, many, context)

    with connection.execute_wrapper(watch):
        yield
