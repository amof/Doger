"""Deleting a User removes everything they own, and nothing of anyone else's."""

import datetime

import pytest
from django.db.models import RestrictedError

from gear.models import Category, GearItem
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


@pytest.fixture
def signed_in_hiker(client, hiker):
    client.force_login(hiker)
    return client


def test_a_user_deletes_their_account_and_everything_in_it(signed_in_hiker, django_user_model, hiker, other,
                                                            hikers_things, make_item, settings, tmp_path,
                                                            django_capture_on_commit_callbacks):
    from django.core.files.uploadedfile import SimpleUploadedFile

    settings.MEDIA_ROOT = tmp_path
    hikers_things.image.save("image.webp", SimpleUploadedFile("t.webp", b"RIFF....WEBP"))
    make_item("Their tent", owner=other)

    with django_capture_on_commit_callbacks(execute=True):
        response = signed_in_hiker.post("/auth/me/delete/", {"username": "hiker"}, follow=True)

    assert response.redirect_chain[-1][0] == "/auth/me/deleted/"
    assert "Your account is deleted" in response.content.decode()
    assert not django_user_model.objects.filter(username="hiker").exists()
    assert not [p for p in tmp_path.rglob("*") if p.is_file()]
    assert other.gear_items.filter(name="Their tent").exists()
    assert signed_in_hiker.get("/").status_code == 302  # signed out


def test_the_username_must_be_typed_to_delete(signed_in_hiker, django_user_model, hiker):
    response = signed_in_hiker.post("/auth/me/delete/", {"username": "Hiker"}, follow=True)

    assert django_user_model.objects.filter(pk=hiker.pk).exists()
    assert "Type your username" in response.content.decode()


def test_an_admin_cannot_delete_their_account_from_the_profile(client, django_user_model):
    admin = django_user_model.objects.create_superuser("admin", password="pw-for-the-test")
    client.force_login(admin)

    response = client.post("/auth/me/delete/", {"username": "admin"}, follow=True)

    assert django_user_model.objects.filter(pk=admin.pk).exists()
    assert "admin pages" in response.content.decode()


def test_the_profile_offers_it_and_only_a_post_deletes(signed_in_hiker, django_user_model, hiker):
    page = signed_in_hiker.get("/auth/me/").content.decode()

    assert 'action="/auth/me/delete/"' in page and "Download all my data" in page
    assert signed_in_hiker.get("/auth/me/delete/").status_code == 405
    assert django_user_model.objects.filter(pk=hiker.pk).exists()
