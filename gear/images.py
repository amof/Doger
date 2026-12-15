"""Ticket 08: Gear Item images, checked, resized and stored by Doger under /data."""

import io
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from PIL import Image, ImageOps, UnidentifiedImageError

MAX_SIDE = 1000  # pixels, longest side after resizing
Image.MAX_IMAGE_PIXELS = 40_000_000  # refuse decompression bombs


def image_path(item, filename):
    return f"gear/{item.owner_id}/{uuid.uuid4().hex}.webp"


def process_upload(uploaded):
    """Check the file really is an image, then return it resized as WebP content."""
    if uploaded.size > settings.GEAR_IMAGE_MAX_BYTES:
        raise ValidationError(f"Images can be at most {settings.GEAR_IMAGE_MAX_BYTES // 1_000_000} MB.")
    try:
        uploaded.seek(0)
        with Image.open(uploaded) as probe:
            probe.verify()
        uploaded.seek(0)
        with Image.open(uploaded) as img:
            img = ImageOps.exif_transpose(img)
            img.thumbnail((MAX_SIDE, MAX_SIDE))
            if img.mode not in ("RGB", "RGBA"):
                img = img.convert("RGBA" if "A" in img.getbands() or img.mode == "P" else "RGB")
            out = io.BytesIO()
            img.save(out, "WEBP", quality=85, method=4)
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError, SyntaxError) as exc:
        raise ValidationError("This file is not an image Doger can read (use JPEG, PNG or WebP).") from exc
    return ContentFile(out.getvalue(), name="image.webp")
