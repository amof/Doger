"""How much the photos of one User may take: anyone may register when the Local Admin allows it."""

import contextlib

from django.core.exceptions import ValidationError
from django.core.files.storage import default_storage
from django.utils.formats import number_format
from django.utils.translation import gettext as _

from instance.models import InstanceSettings

from .images import TMP_DIR, card_name, list_folder, thumb_name

MB = 1_000_000


class StorageFull(ValidationError):
    pass


def _size(name):
    with contextlib.suppress(FileNotFoundError):  # deleted meanwhile, or never made
        return default_storage.size(name)
    return 0


def used(user):
    """The bytes of their photos, smaller versions included, and of those "Fetch details" found and that wait."""
    folders = (f"gear/{user.pk}", f"{TMP_DIR}/{user.pk}")
    return sum(_size(f"{folder}/{name}") for folder in folders for name in list_folder(folder)[1])


def limit(user):
    """In bytes; None for the Local Admin, who has none. That of any User for someone signed out."""
    if user.is_authenticated and user.is_local_admin:
        return None
    return InstanceSettings.load().storage_limit_mb * MB


def photo_size(name):
    """What deleting this photo gives back."""
    return sum(_size(n) for n in (name, thumb_name(name), card_name(name))) if name else 0


def check_room(user, adding, replacing="", already_used=None):
    """Raise StorageFull when this many more bytes are too many.

    replacing: the photo that goes away; already_used: in bytes, for who adds many photos and keeps count.
    """
    allowed = limit(user)
    if allowed is None:
        return
    if already_used is None:
        already_used = used(user)
    if already_used - photo_size(replacing) + adding > allowed:
        raise StorageFull(_("Your photos take %(used)s MB of the %(limit)s MB you have: there is no room for this. "
                            "Remove some photos first.")
                          % {"used": number_format(already_used / MB, 1), "limit": number_format(allowed // MB)})
