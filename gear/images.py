"""Ticket 08: Gear Item images, checked, resized and stored by Doger under /data."""

import io
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from PIL import Image, ImageOps

MAX_SIDE = 1000  # pixels, longest side after resizing
# Refuse decompression bombs. Pillow itself only warns up to twice this, so process_upload checks it too.
MAX_PIXELS = Image.MAX_IMAGE_PIXELS = 40_000_000
# Photos and shop images; other formats Pillow can read are refused, to keep its attack surface small.
FORMATS = ("JPEG", "PNG", "WEBP", "GIF", "AVIF")


def image_path(item, filename):
    return f"gear/{item.owner_id}/{uuid.uuid4().hex}.webp"


def process_upload(uploaded):
    """Check the file really is an image, then return it resized as WebP content."""
    if uploaded.size > settings.GEAR_IMAGE_MAX_BYTES:
        raise ValidationError(f"Images can be at most {settings.GEAR_IMAGE_MAX_BYTES // 1_000_000} MB.")
    try:
        uploaded.seek(0)
        with Image.open(uploaded, formats=FORMATS) as probe:
            if probe.width * probe.height > MAX_PIXELS:
                raise ValidationError("This image has too many pixels; use a smaller one.")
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
        raise ValidationError("This file is not an image Doger can read (use JPEG, PNG or WebP).") from exc
    return ContentFile(out.getvalue(), name="image.webp")
