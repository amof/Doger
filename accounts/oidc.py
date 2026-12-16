"""Sign-in through authentik with OpenID Connect."""

from authlib.integrations.django_client import OAuth
from django.conf import settings
from django.db import transaction

from .models import User

_oauth = None


def client():
    """The OIDC client, configured from settings on first use."""
    global _oauth
    if _oauth is None:
        _oauth = OAuth()
        _oauth.register(
            "authentik",
            client_id=settings.OIDC_CLIENT_ID,
            client_secret=settings.OIDC_CLIENT_SECRET,
            server_metadata_url=settings.OIDC_DISCOVERY_URL,
            client_kwargs={"scope": settings.OIDC_SCOPES, "code_challenge_method": "S256"},
        )
    return _oauth.authentik


def _unique_username(wanted):
    base = (wanted or "user").strip()[:140] or "user"
    candidate, n = base, 1
    while User.objects.filter(username__iexact=candidate).exists():
        n += 1
        candidate = f"{base}-{n}"
    return candidate


@transaction.atomic
def provision_user(claims):
    """Return the User for these ID token claims, creating it on first sign-in.

    Profile fields (email, names) follow authentik on every sign-in; the
    username is chosen once and then kept.
    """
    issuer, subject = claims.get("iss", ""), claims.get("sub", "")
    if not issuer or not subject:
        raise ValueError("ID token has no issuer or subject")

    # A claim the provider sends as null counts as empty.
    email = claims.get("email") or ""
    user = User.objects.filter(oidc_issuer=issuer, oidc_subject=subject).first()
    if user is None:
        user = User(
            username=_unique_username(claims.get("preferred_username") or email.split("@")[0] or subject),
            oidc_issuer=issuer,
            oidc_subject=subject,
        )
        user.set_unusable_password()

    user.email = email
    user.first_name = (claims.get("given_name") or "")[:150]
    user.last_name = (claims.get("family_name") or "")[:150]
    user.display_name = (claims.get("name") or claims.get("preferred_username") or user.username)[:150]
    user.save()
    return user
