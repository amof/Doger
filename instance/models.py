import hashlib
import hmac
import secrets
import zoneinfo

from django.conf import settings
from django.db import models

# Unambiguous characters: no 0/O, 1/I/L.
_CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


def _hash(code):
    return hashlib.sha256(code.replace("-", "").strip().upper().encode()).hexdigest()


class InstanceSettings(models.Model):
    """Settings of this Doger installation, set on the setup page (ADR 0005). A single row."""

    time_zone = models.CharField(max_length=64, default="UTC")
    setup_completed_at = models.DateTimeField(null=True, blank=True)
    setup_code_hash = models.CharField(max_length=64, blank=True, editable=False)

    class Meta:
        verbose_name = verbose_name_plural = "instance settings"

    def __str__(self):
        return "Instance settings"

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1, defaults={"time_zone": settings.TIME_ZONE})
        return obj

    @property
    def is_set_up(self):
        return self.setup_completed_at is not None

    @property
    def zone(self):
        try:
            return zoneinfo.ZoneInfo(self.time_zone)
        except (zoneinfo.ZoneInfoNotFoundError, ValueError):
            return zoneinfo.ZoneInfo("UTC")

    def new_setup_code(self):
        """Create, store (hashed) and return a fresh one-time setup code."""
        raw = "".join(secrets.choice(_CODE_ALPHABET) for _ in range(8))
        self.setup_code_hash = _hash(raw)
        self.save(update_fields=["setup_code_hash"])
        return f"{raw[:4]}-{raw[4:]}"

    def check_setup_code(self, code):
        return bool(self.setup_code_hash) and hmac.compare_digest(self.setup_code_hash, _hash(code or ""))
