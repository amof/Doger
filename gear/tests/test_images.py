"""Ticket 08: Gear Item images."""

import io
import struct
from pathlib import Path

import pytest
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction
from PIL import Image

from gear import images

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("media")]


def png(width=2000, height=1500, color=(40, 120, 80, 255)):
    buf = io.BytesIO()
    Image.new("RGBA", (width, height), color).save(buf, "PNG")
    return SimpleUploadedFile("photo.png", buf.getvalue(), content_type="image/png")


def post(client, hiker, item=None, **extra):
    data = {"name": "X-Mid 1", "category": hiker.categories.get(name="Shelter").pk, "weight": 794,
            "quantity_owned": 1, **extra}
    return client.post(f"/gear/{item.pk}/edit/" if item else "/gear/new/", data)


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
    signed_in.get(f"/gear/{item.pk}/image/thumb/").close()

    post(signed_in, hiker, item=item, new_image=png(color=(200, 10, 10, 255)))

    item.refresh_from_db()
    assert not old.exists()
    assert stored_files(media) == [Path(item.image.path)]


def test_removing_a_photo_deletes_the_file(signed_in, hiker, media):
    post(signed_in, hiker, new_image=png())
    item = hiker.gear_items.get()

    signed_in.get(f"/gear/{item.pk}/image/thumb/").close()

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


def test_deleting_the_gear_item_deletes_its_photo(signed_in, hiker, media, django_capture_on_commit_callbacks):
    post(signed_in, hiker, new_image=png())
    item = hiker.gear_items.get()
    signed_in.get(f"/gear/{item.pk}/image/thumb/").close()

    with django_capture_on_commit_callbacks(execute=True):
        signed_in.post(f"/gear/{item.pk}/delete/")

    assert stored_files(media) == []


def test_a_gear_item_that_is_not_deleted_after_all_keeps_its_photo(signed_in, hiker, media):
    # Its file went at once: when the rest failed, the database went back and the photo did not.
    post(signed_in, hiker, new_image=png())
    item = hiker.gear_items.get()

    with pytest.raises(ZeroDivisionError), transaction.atomic():
        item.delete()
        raise ZeroDivisionError

    assert stored_files(media) == [Path(hiker.gear_items.get().image.path)]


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


def test_the_gear_page_shows_the_photo_or_the_icon_of_the_category(signed_in, hiker, make_item):
    post(signed_in, hiker, new_image=png())
    make_item("Quilt", "Sleep System")
    item = hiker.gear_items.get(name="X-Mid 1")

    html = signed_in.get("/").content.decode()

    assert f'src="/gear/{item.pk}/image/card/?v=' in html
    assert html.count('class="no-photo"') == 1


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


# A PNG whose header chunk is cut short: Pillow raises ValueError, which once got through as a 500.
DAMAGED_PNG = b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\x00IHDR" + b"\x00" * 4


def test_a_damaged_image_is_refused_with_a_form_error(signed_in, hiker, media):
    damaged = SimpleUploadedFile("photo.png", DAMAGED_PNG, content_type="image/png")

    response = post(signed_in, hiker, new_image=damaged)

    assert response.status_code == 200
    assert "not an image Doger can read" in str(response.context["form"].errors["new_image"])
    assert not hiker.gear_items.exists()
    assert stored_files(media) == []


@pytest.mark.parametrize("error", [ValueError("tile cannot extend outside image"), struct.error("unpack"),
                                   IndexError("list index out of range"), EOFError(), TypeError("bad")])
def test_whatever_pillow_raises_on_a_damaged_file_is_a_validation_error(monkeypatch, error):
    def fail(*args, **kwargs):
        raise error

    monkeypatch.setattr(images.ImageOps, "exif_transpose", fail)

    with pytest.raises(ValidationError, match="not an image Doger can read"):
        images.process_upload(SimpleUploadedFile("photo.png", png(20, 20).read()))


def test_lists_get_a_small_square_thumbnail_made_once(signed_in, hiker, media):
    # Lists showed the 1000 px photo in a 36 px square: about 90 KB each instead of a few.
    post(signed_in, hiker, new_image=png())
    item = hiker.gear_items.get()

    first = signed_in.get(f"/gear/{item.pk}/image/thumb/")

    assert first.status_code == 200 and first["Content-Type"] == "image/webp"
    assert "private" in first["Cache-Control"] and "immutable" in first["Cache-Control"]
    with Image.open(io.BytesIO(b"".join(first.streaming_content))) as img:
        assert img.size == (images.THUMB_SIDE, images.THUMB_SIDE)
    thumb = Path(images.thumb_name(item.image.path))
    assert stored_files(media) == sorted([Path(item.image.path), thumb])
    made_at = thumb.stat().st_mtime_ns
    assert signed_in.get(f"/gear/{item.pk}/image/thumb/").status_code == 200
    assert thumb.stat().st_mtime_ns == made_at


@pytest.mark.parametrize("size, shown", [((900, 600), (480, 320)), ((300, 400), (300, 400))])
def test_cards_get_the_whole_photo_smaller_but_never_larger(signed_in, hiker, media, size, shown,
                                                            django_capture_on_commit_callbacks):
    post(signed_in, hiker, new_image=png(*size))
    item = hiker.gear_items.get()

    response = signed_in.get(f"/gear/{item.pk}/image/card/")

    with Image.open(io.BytesIO(b"".join(response.streaming_content))) as img:
        assert img.size == shown
    assert Path(images.card_name(item.image.path)) in stored_files(media)

    with django_capture_on_commit_callbacks(execute=True):
        signed_in.post(f"/gear/{item.pk}/delete/")
    assert stored_files(media) == []


def test_only_the_owner_can_see_the_thumbnail(signed_in, hiker, other, client, make_item):
    post(signed_in, hiker, new_image=png())
    item = hiker.gear_items.get()
    client.force_login(other)

    assert client.get(f"/gear/{item.pk}/image/thumb/").status_code == 404
    assert client.get(f"/gear/{item.pk}/image/card/").status_code == 404
    assert signed_in.get(f"/gear/{make_item('No photo').pk}/image/thumb/").status_code == 404


def test_a_thumbnail_of_a_missing_photo_file_is_not_found(signed_in, hiker):
    post(signed_in, hiker, new_image=png())
    item = hiker.gear_items.get()
    Path(item.image.path).unlink()

    assert signed_in.get(f"/gear/{item.pk}/image/thumb/").status_code == 404
