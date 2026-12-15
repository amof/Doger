from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models import Q


def default_units():
    return settings.DEFAULT_UNITS


def default_currency():
    return settings.DEFAULT_CURRENCY


class User(AbstractUser):
    """A person who signs in to Doger through authentik (ADR 0002).

    The OIDC issuer + subject pair identifies the person, so a changed email or
    username in authentik still lands on the same User. A break-glass admin made
    from the command line has no OIDC identity.
    """

    display_name = models.CharField(max_length=150, blank=True)
    oidc_issuer = models.CharField(max_length=255, blank=True)
    oidc_subject = models.CharField(max_length=255, blank=True)

    UNITS = [("metric", "Metric (g, kg)"), ("imperial", "Imperial (oz, lb)")]
    CURRENCIES = [(c, c) for c in ("EUR", "USD", "GBP", "CHF", "CAD", "AUD", "SEK", "NOK")]
    units = models.CharField(max_length=8, choices=UNITS, default=default_units)
    currency = models.CharField(max_length=3, choices=CURRENCIES, default=default_currency)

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
