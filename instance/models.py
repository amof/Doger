import hashlib
import hmac
import secrets
import zoneinfo
from datetime import timedelta

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone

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
    registrations_since = models.DateTimeField(null=True, blank=True, editable=False)
    registrations_count = models.PositiveIntegerField(default=0, editable=False)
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
        now = timezone.now()
        if not self.registration_open:
            return False
        if self.registrations_since is None or now - self.registrations_since >= timedelta(hours=1):
            self.registrations_since, self.registrations_count = now, 0
        if self.registrations_count >= self.REGISTRATIONS_PER_HOUR:
            return False
        self.registrations_count += 1
        self.save(update_fields=["registrations_since", "registrations_count"])
        return True

    def new_setup_code(self):
        """Create, store (hashed) and return a fresh one-time setup code."""
        raw = "".join(secrets.choice(_CODE_ALPHABET) for _ in range(8))
        self.setup_code_hash = _hash(raw)
        self.save(update_fields=["setup_code_hash"])
        return f"{raw[:4]}-{raw[4:]}"

    def check_setup_code(self, code):
        return bool(self.setup_code_hash) and hmac.compare_digest(self.setup_code_hash, _hash(code or ""))
