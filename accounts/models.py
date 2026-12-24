import hashlib
import secrets
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _


def default_units():
    return settings.DEFAULT_UNITS


def default_currency():
    return settings.DEFAULT_CURRENCY


class User(AbstractUser):
    """A person who signs in to Doger with a password (a Local User), through authentik, or either way.

    The OIDC issuer + subject pair identifies the person in authentik, so a changed email or username there
    still lands on the same User. It is empty for a Local User who has not linked authentik.
    """

    display_name = models.CharField(max_length=150, blank=True)
    oidc_issuer = models.CharField(max_length=255, blank=True)
    oidc_subject = models.CharField(max_length=255, blank=True)

    UNITS = [("metric", _("Metric (g, kg)")), ("imperial", _("Imperial (oz, lb)"))]
    CURRENCIES = [(c, c) for c in ("EUR", "USD", "GBP", "CHF", "CAD", "AUD", "SEK", "NOK")]
    units = models.CharField(max_length=8, choices=UNITS, default=default_units)
    currency = models.CharField(max_length=3, choices=CURRENCIES, default=default_currency)
    # One of settings.LANGUAGES; empty means the browser's. No choices here, so a new language needs no migration.
    language = models.CharField(max_length=12, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["oidc_issuer", "oidc_subject"],
                condition=~Q(oidc_subject=""),
                name="unique_oidc_identity",
            )
        ]

    def __str__(self):
        return self.display_name or self.username

    @property
    def has_password(self):
        """Whether this is a Local User. Those who came through authentik have an unusable password."""
        return bool(self.password) and self.has_usable_password()

    @property
    def is_local_admin(self):
        """Whether they manage this Doger: the Users page is theirs, and they have no storage limit."""
        return self.is_superuser

    @property
    def may_reset_password(self):
        """With a link. Not the Local Admin, who has the command line; nor who only signs in through authentik,
        for whom it would be a way in that outlives their removal there."""
        return self.is_active and self.has_password and not self.is_local_admin


def _hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


class OneTimeLink(models.Model):
    """A link that works once, until it expires. Only the hash of its token is kept, so it is shown once."""

    token_hash = models.CharField(max_length=64, unique=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()

    lifetime = None  # a timedelta

    class Meta:
        abstract = True

    @classmethod
    def issue(cls, **fields):
        """Make a link, and return its token: there is no other way to get it."""
        cls.objects.filter(expires_at__lte=timezone.now()).delete()
        token = secrets.token_urlsafe(32)
        cls.objects.create(token_hash=_hash(token), expires_at=timezone.now() + cls.lifetime, **fields)
        return token

    @classmethod
    def find(cls, token):
        return cls.objects.filter(token_hash=_hash(token), expires_at__gt=timezone.now()).first()

    @property
    def expired(self):
        return self.expires_at <= timezone.now()

    def use(self):
        """Whether it could still be used; it cannot any more."""
        return type(self).objects.filter(pk=self.pk, expires_at__gt=timezone.now()).delete()[0] > 0


class Invitation(OneTimeLink):
    """Lets whoever opens it become a Local User."""

    lifetime = timedelta(days=7)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"Invitation until {self.expires_at:%Y-%m-%d %H:%M}"


class PasswordReset(OneTimeLink):
    """Lets a Local User who forgot their password choose a new one."""

    lifetime = timedelta(hours=24)

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="password_reset")

    def __str__(self):
        return f"Password reset of {self.user.username}"

    @classmethod
    def issue(cls, user):
        cls.objects.filter(user=user).delete()  # the one made before stops working
        return super().issue(user=user)
