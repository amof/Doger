from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models import Q


class User(AbstractUser):
    """A person who signs in to Doger through authentik (ADR 0002).

    The OIDC issuer + subject pair identifies the person, so a changed email or
    username in authentik still lands on the same User. A break-glass admin made
    from the command line has no OIDC identity.
    """

    display_name = models.CharField(max_length=150, blank=True)
    oidc_issuer = models.CharField(max_length=255, blank=True)
    oidc_subject = models.CharField(max_length=255, blank=True)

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
