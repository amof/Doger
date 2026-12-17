from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _


def default_units():
    return settings.DEFAULT_UNITS


def default_currency():
    return settings.DEFAULT_CURRENCY


class User(AbstractUser):
    """A person who signs in to Doger through authentik.

    The OIDC issuer + subject pair identifies the person, so a changed email or
    username in authentik still lands on the same User. A break-glass admin made
    from the command line has no OIDC identity.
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
