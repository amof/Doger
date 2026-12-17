"""Deleting a User removes everything they own, and nothing of anyone else's."""

import datetime

import pytest
from django.db.models import RestrictedError

from gear.models import Category, GearItem
from gear.tests.conftest import hiker, make_item, other  # noqa: F401
from packing.models import PackList, Trek

pytestmark = pytest.mark.django_db


@pytest.fixture
def hikers_things(hiker, make_item):
    tent = make_item("X-Mid 1")
    pack_list = hiker.pack_lists.create(name="Summer")
    pack_list.entries.create(gear_item=tent)
    trek = hiker.treks.create(name="GR20", start_date=datetime.date(2026, 6, 1), end_date=datetime.date(2026, 6, 3))
    trek.entries.create(gear_item=tent)
    return tent


def test_a_user_with_gear_pack_lists_and_treks_can_be_deleted(hiker, other, hikers_things, make_item):
    make_item("Their tent", owner=other)

    hiker.delete()

    assert not GearItem.objects.filter(owner_id=hiker.pk).exists()
    assert not Category.objects.filter(owner_id=hiker.pk).exists()
    assert not PackList.objects.filter(owner_id=hiker.pk).exists()
    assert not Trek.objects.filter(owner_id=hiker.pk).exists()
    assert other.gear_items.filter(name="Their tent").exists()


def test_the_admin_deletes_a_user_with_gear(client, django_user_model, hiker, hikers_things):
    admin = django_user_model.objects.create_superuser("admin", password="pw-for-the-test")
    client.force_login(admin)

    response = client.post(f"/admin/accounts/user/{hiker.pk}/delete/", {"post": "yes"})

    assert response.status_code == 302
    assert not django_user_model.objects.filter(pk=hiker.pk).exists()


def test_a_category_that_still_holds_gear_cannot_be_deleted_on_its_own(hiker, make_item):
    make_item("X-Mid 1", category="Shelter")

    with pytest.raises(RestrictedError):
        hiker.categories.get(name="Shelter").delete()
