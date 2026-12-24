"""Ticket 08: Gear Item images, checked, resized and stored by Doger under /data."""

import contextlib
import io
import time
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.utils.translation import gettext as _
from PIL import Image, ImageOps

MAX_SIDE = 1000  # pixels, longest side after resizing
# Refuse decompression bombs. Pillow itself only warns up to twice this, so process_upload checks it too.
MAX_PIXELS = Image.MAX_IMAGE_PIXELS = 40_000_000
# Photos and shop images; other formats Pillow can read are refused, to keep its attack surface small.
FORMATS = ("JPEG", "PNG", "WEBP", "GIF", "AVIF")


# An image fetched by "Fetch details" waits under tmp/<user id>/ until its Gear Item form is saved.
TMP_DIR = "tmp"
TMP_MAX_AGE = 24 * 3600  # seconds; an older one belongs to a form left unsaved


def image_path(item, filename):
    return f"gear/{item.owner_id}/{uuid.uuid4().hex}.webp"


# Lists show photos in a 36 px square: this many pixels keep it sharp on screens of 3 pixels per point.
THUMB_SIDE = 112
# The cards of the Gear page show the whole photo, about 200 px wide.
CARD_SIDE = 480


def thumb_name(name):
    """Where the thumbnail of the photo stored as name is kept: next to it."""
    return f"{name.removesuffix('.webp')}.thumb.webp"


def card_name(name):
    return f"{name.removesuffix('.webp')}.card.webp"


def open_thumbnail(image):
    """The small square version of a Gear Item's photo (its FieldFile), cropped to the middle, as lists show it."""
    return _open_smaller(image, thumb_name(image.name), lambda img: ImageOps.fit(img, (THUMB_SIDE, THUMB_SIDE)))


def open_card(image):
    """A Gear Item's whole photo, small enough for a page of cards."""
    return _open_smaller(image, card_name(image.name), lambda img: ImageOps.contain(img, (CARD_SIDE, CARD_SIDE))
                         if max(img.size) > CARD_SIDE else img.copy())


def _open_smaller(image, name, shrink):
    """A smaller version of a photo, made from it on first use and kept next to it.

    Raises FileNotFoundError when the photo's file is missing.
    """
    storage = image.storage
    if not storage.exists(name):
        with storage.open(image.name, "rb") as f, Image.open(f) as img:
            small = shrink(img)
            out = io.BytesIO()
            small.save(out, "WEBP", quality=80)
        saved = storage.save(name, ContentFile(out.getvalue()))
        if saved != name:  # another request made it meanwhile, and the storage kept both
            storage.delete(saved)
    return storage.open(name, "rb")


def delete_photo(storage, name):
    """Delete a stored photo and its smaller versions, if it has any."""
    for stored in (name, thumb_name(name), card_name(name)):
        storage.delete(stored)


def tmp_image_name(user, token):
    return f"{TMP_DIR}/{user.pk}/{token}.webp"


def list_folder(folder):
    try:
        return default_storage.listdir(folder)
    except FileNotFoundError:
        return [], []


def forget_old_tmp_images(max_age=TMP_MAX_AGE):
    """Delete the fetched images of every User that are older than max_age.

    The folders stay: removing one could race with its User fetching an image into it.
    """
    for user_folder in list_folder(TMP_DIR)[0]:
        folder = f"{TMP_DIR}/{user_folder}"
        for name in list_folder(folder)[1]:
            path = f"{folder}/{name}"
            try:
                if time.time() - default_storage.get_modified_time(path).timestamp() > max_age:
                    default_storage.delete(path)
            except FileNotFoundError:  # deleted meanwhile, by its form or another clean-up
                pass


def forget_tmp_images_of(user_pk):
    """Delete all the fetched images of a User, and their folder."""
    folder = f"{TMP_DIR}/{user_pk}"
    for name in list_folder(folder)[1]:
        default_storage.delete(f"{folder}/{name}")
    with contextlib.suppress(OSError):  # a file arrived meanwhile: the next clean-up removes it
        default_storage.delete(folder)


def process_upload(uploaded):
    """Check the file really is an image, then return it resized as WebP content."""
    if uploaded.size > settings.GEAR_IMAGE_MAX_BYTES:
        raise ValidationError(_("Images can be at most %(size)s MB.") % {"size": settings.GEAR_IMAGE_MAX_BYTES // 1_000_000})
    try:
        uploaded.seek(0)
        with Image.open(uploaded, formats=FORMATS) as probe:
            if probe.width * probe.height > MAX_PIXELS:
                raise ValidationError(_("This image has too many pixels; use a smaller one."))
            probe.verify()
        uploaded.seek(0)
        with Image.open(uploaded, formats=FORMATS) as img:
            img = ImageOps.exif_transpose(img)
            img.thumbnail((MAX_SIDE, MAX_SIDE))
            if img.mode not in ("RGB", "RGBA"):
                img = img.convert("RGBA" if "A" in img.getbands() or img.mode == "P" else "RGB")
            out = io.BytesIO()
            img.save(out, "WEBP", quality=85, method=4)
    except ValidationError:
        raise
    except Exception as exc:
        # The file is untrusted, and Pillow's decoders fail on damaged files in many ways: OSError,
        # SyntaxError, ValueError ("Truncated IHDR chunk"), struct.error... Any of them means the same.
        raise ValidationError(_("This file is not an image Doger can read (use JPEG, PNG or WebP).")) from exc
    return ContentFile(out.getvalue(), name="image.webp")
