"""Ticket 36: how much the photos of each User may take."""

import pytest
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage

from accounts import archive
from doger.fetch import Fetched
from gear import storage
from gear.images import tmp_image_name
from gear.tests.test_images import png, post, stored_files

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path / "media"
    return settings.MEDIA_ROOT


@pytest.fixture
def allow(monkeypatch):
    """Sets the limit in bytes: that of a real installation takes many photos to reach."""
    return lambda size: monkeypatch.setattr(storage, "limit", lambda user: None if user.is_superuser else size)


def test_the_limit_is_the_one_of_the_users_page_and_the_local_admin_has_none(hiker, instance_is_set_up):
    assert storage.limit(hiker) == 500_000_000

    instance_is_set_up.storage_limit_mb = 2
    instance_is_set_up.save()
    hiker.is_superuser = False
    assert storage.limit(hiker) == 2_000_000

    hiker.is_superuser = True
    assert storage.limit(hiker) is None


def test_smaller_versions_and_fetched_images_count_and_those_of_others_do_not(signed_in, hiker, other):
    assert storage.used(hiker) == 0
    post(signed_in, hiker, new_image=png())
    photo = storage.used(hiker)
    assert photo == default_storage.size(hiker.gear_items.get().image.name)

    b"".join(signed_in.get(f"/gear/{hiker.gear_items.get().pk}/image/thumb/").streaming_content)
    with_thumbnail = storage.used(hiker)
    assert with_thumbnail > photo

    default_storage.save(tmp_image_name(hiker, "a" * 32), ContentFile(b"12345"))
    default_storage.save(tmp_image_name(other, "b" * 32), ContentFile(b"1234567"))
    assert storage.used(hiker) == with_thumbnail + 5 and storage.used(other) == 7


def test_over_the_limit_a_photo_is_refused_and_the_rest_goes_on(signed_in, hiker, media, allow):
    allow(10)

    response = post(signed_in, hiker, new_image=png())
    assert "there is no room for this" in str(response.context["form"].errors["new_image"])
    assert stored_files(media) == [] and not hiker.gear_items.exists()

    assert post(signed_in, hiker).status_code == 302
    assert hiker.gear_items.count() == 1


def test_a_photo_can_take_the_place_of_another_at_the_limit(signed_in, hiker, allow):
    post(signed_in, hiker, new_image=png())
    item = hiker.gear_items.get()
    allow(storage.used(hiker))

    assert "new_image" in post(signed_in, hiker, new_image=png(), name="Second").context["form"].errors
    assert post(signed_in, hiker, item=item, new_image=png(color=(40, 120, 80, 255))).status_code == 302


def test_the_local_admin_goes_on(signed_in, hiker, allow):
    hiker.is_superuser = True
    hiker.save()
    allow(10)

    assert post(signed_in, hiker, new_image=png()).status_code == 302


def test_fetch_details_leaves_the_image_and_says_why(signed_in, media, monkeypatch, allow):
    from gear.views import autofill

    pages = {
        "https://x.org/p": Fetched("https://x.org/p", "text/html", (
            b'<meta property="og:title" content="Tent"><meta property="og:image" content="https://x.org/i">')),
        "https://x.org/i": Fetched("https://x.org/i", "image/png", png().read()),
    }
    monkeypatch.setattr(autofill, "fetch", lambda url, **kwargs: pages[url])
    allow(10)

    data = signed_in.post("/gear/autofill/", {"url": "https://x.org/p"}).json()

    assert data["fields"]["name"] == "Tent" and data["image_token"] == ""
    assert "there is no room for this" in data["notes"][0]
    assert stored_files(media) == []


def test_an_archive_that_would_go_over_is_refused_whole(signed_in, hiker, other, media, allow):
    for name in ("One", "Two"):
        post(signed_in, hiker, new_image=png(), name=name)
    upload = ContentFile(archive.export(hiker), name="doger.zip")
    before = stored_files(media)
    allow(storage.used(hiker) * 3 // 4)  # room for one of the two

    with pytest.raises(archive.ArchiveError, match="no room"):
        archive.import_(other, upload)

    assert not other.gear_items.exists() and stored_files(media) == before


def test_the_profile_says_how_much_is_used(signed_in, hiker):
    assert "Your photos take 0.0 MB of 500 MB." in signed_in.get("/auth/me/").content.decode()

    hiker.is_superuser = True
    hiker.save()
    assert "Your photos take 0.0 MB." in signed_in.get("/auth/me/").content.decode()
