"""Ticket 08: Gear Item images."""

import io
from pathlib import Path

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def media(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path / "media"
    return settings.MEDIA_ROOT


def png(width=2000, height=1500, color=(40, 120, 80, 255)):
    buf = io.BytesIO()
    Image.new("RGBA", (width, height), color).save(buf, "PNG")
    return SimpleUploadedFile("photo.png", buf.getvalue(), content_type="image/png")


def post(client, hiker, item=None, **extra):
    data = {"name": "X-Mid 1", "category": hiker.categories.get(name="Shelter").pk, "weight": 794,
            "quantity_owned": 1, **extra}
    return client.post(f"/gear/{item.pk}/" if item else "/gear/new/", data)


def stored_files(media):
    return sorted(p for p in Path(media).rglob("*") if p.is_file())


def test_uploading_a_photo_stores_it_resized_as_webp(signed_in, hiker, media):
    post(signed_in, hiker, new_image=png())

    item = hiker.gear_items.get()
    assert item.image.name.startswith(f"gear/{hiker.pk}/") and item.image.name.endswith(".webp")
    with Image.open(item.image.path) as img:
        assert img.format == "WEBP"
        assert max(img.size) == 1000
    assert stored_files(media) == [Path(item.image.path)]


def test_a_file_that_is_not_an_image_is_refused(signed_in, hiker, media):
    fake = SimpleUploadedFile("evil.jpg", b"<?php echo 'hi'; ?>", content_type="image/jpeg")

    response = post(signed_in, hiker, new_image=fake)

    assert "new_image" in response.context["form"].errors
    assert not hiker.gear_items.exists()
    assert stored_files(media) == []


def test_too_large_files_are_refused(signed_in, hiker, settings):
    settings.GEAR_IMAGE_MAX_BYTES = 1000

    response = post(signed_in, hiker, new_image=png())

    assert "new_image" in response.context["form"].errors


def test_replacing_a_photo_deletes_the_old_file(signed_in, hiker, media):
    post(signed_in, hiker, new_image=png())
    item = hiker.gear_items.get()
    old = Path(item.image.path)

    post(signed_in, hiker, item=item, new_image=png(color=(200, 10, 10, 255)))

    item.refresh_from_db()
    assert not old.exists()
    assert stored_files(media) == [Path(item.image.path)]


def test_removing_a_photo_deletes_the_file(signed_in, hiker, media):
    post(signed_in, hiker, new_image=png())
    item = hiker.gear_items.get()

    post(signed_in, hiker, item=item, remove_image="on")

    item.refresh_from_db()
    assert not item.image
    assert stored_files(media) == []


def test_editing_other_fields_keeps_the_photo(signed_in, hiker):
    post(signed_in, hiker, new_image=png())
    item = hiker.gear_items.get()
    name = item.image.name

    post(signed_in, hiker, item=item, name="X-Mid 1 (2023)")

    item.refresh_from_db()
    assert item.image.name == name


def test_deleting_the_gear_item_deletes_its_photo(signed_in, hiker, media):
    post(signed_in, hiker, new_image=png())
    item = hiker.gear_items.get()

    signed_in.post(f"/gear/{item.pk}/delete/")

    assert stored_files(media) == []


def test_only_the_owner_can_see_the_photo(signed_in, hiker, other, client):
    post(signed_in, hiker, new_image=png())
    item = hiker.gear_items.get()

    mine = signed_in.get(f"/gear/{item.pk}/image/")
    assert mine.status_code == 200
    assert mine["Content-Type"] == "image/webp"
    assert "private" in mine["Cache-Control"]

    client.force_login(other)
    assert client.get(f"/gear/{item.pk}/image/").status_code == 404
    client.logout()
    assert client.get(f"/gear/{item.pk}/image/").status_code == 302  # to sign-in


def test_inventory_shows_a_thumbnail_or_a_placeholder(signed_in, hiker, make_item):
    post(signed_in, hiker, new_image=png())
    make_item("Quilt", "Sleep System")
    item = hiker.gear_items.get(name="X-Mid 1")

    html = signed_in.get("/").content.decode()

    assert f'src="/gear/{item.pk}/image/' in html
    assert '<span class="thumb" aria-hidden="true">S</span>' in html


def test_image_formats_doger_does_not_use_are_refused(signed_in, hiker, media):
    buf = io.BytesIO()
    Image.new("RGB", (40, 30)).save(buf, "BMP")

    response = post(signed_in, hiker, new_image=SimpleUploadedFile("photo.bmp", buf.getvalue(), content_type="image/bmp"))

    assert "new_image" in response.context["form"].errors
    assert stored_files(media) == []


@pytest.mark.filterwarnings("ignore::PIL.Image.DecompressionBombWarning")  # Pillow warns; Doger refuses
def test_images_with_too_many_pixels_are_refused_before_decoding(signed_in, hiker, media):
    # 42 million pixels: over Doger's limit, yet under the point where Pillow itself refuses.
    buf = io.BytesIO()
    Image.new("1", (7000, 6000)).save(buf, "PNG")

    response = post(signed_in, hiker, new_image=SimpleUploadedFile("huge.png", buf.getvalue(), content_type="image/png"))

    assert "too many pixels" in str(response.context["form"].errors["new_image"])
    assert stored_files(media) == []
