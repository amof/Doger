import hashlib
import hmac
import secrets
import time
import zoneinfo

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

# Unambiguous characters: no 0/O, 1/I/L.
_CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


def _hash(code):
    return hashlib.sha256(code.replace("-", "").strip().upper().encode()).hexdigest()


class InstanceSettings(models.Model):
    """Settings of this Doger installation, set on the setup page and the Users page. A single row."""

    # Doger sees only the address of the reverse proxy, so this is for everyone together.
    REGISTRATIONS_PER_HOUR = 20

    time_zone = models.CharField(max_length=64, default="UTC")
    setup_completed_at = models.DateTimeField(null=True, blank=True)
    setup_code_hash = models.CharField(max_length=64, blank=True, editable=False)
    # Whether anyone who reaches Doger can become a Local User, without an Invitation.
    registration_open = models.BooleanField(default=False)
    # When the latest ones registered, in seconds since 1970: those of the last hour, and maybe older ones.
    registration_times = models.JSONField(default=list, blank=True, editable=False)
    # How much the photos of each User may take. The Local Admin has no limit.
    storage_limit_mb = models.PositiveIntegerField(
        default=500, validators=[MinValueValidator(1), MaxValueValidator(1_000_000)])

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

    def count_registration(self):
        """Count one more registration; False when it is one too many, or registration is closed."""
        now = time.time()
        last_hour = [at for at in self.registration_times if now - at < 3600]
        if not self.registration_open or len(last_hour) >= self.REGISTRATIONS_PER_HOUR:
            return False
        self.registration_times = [*last_hour, now]
        self.save(update_fields=["registration_times"])
        return True

    def new_setup_code(self):
        """Create, store (hashed) and return a fresh one-time setup code."""
        raw = "".join(secrets.choice(_CODE_ALPHABET) for _ in range(8))
        self.setup_code_hash = _hash(raw)
        self.save(update_fields=["setup_code_hash"])
        return f"{raw[:4]}-{raw[4:]}"

    def check_setup_code(self, code):
        return bool(self.setup_code_hash) and hmac.compare_digest(self.setup_code_hash, _hash(code or ""))
