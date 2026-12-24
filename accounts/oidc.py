"""Sign-in through authentik with OpenID Connect."""

import time
from urllib.parse import urlencode

from authlib.integrations.django_client import OAuth, OAuthError
from django.conf import settings
from django.db import transaction
from django.urls import reverse
from requests import RequestException

from . import usernames
from .models import User

# Doger asks authentik again this long after a sign-in through it, however active the session since:
# someone disabled or removed in authentik loses access to Doger within that time.
RECHECK_AFTER = 12 * 3600
# Seconds to wait for authentik. Without a limit each request to one that hangs would keep its server thread, and
# there are only a few of them (Dockerfile): nobody could use Doger, with a password either.
TIMEOUT = 10
# Session keys: when the User last signed in through authentik, and the ID token it gave (to sign out there).
SIGNED_IN_AT = "doger_authentik_signed_in_at"
ID_TOKEN = "doger_authentik_id_token"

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
            issuer=settings.OIDC_ISSUER or None,
            client_kwargs={"scope": settings.OIDC_SCOPES, "code_challenge_method": "S256", "default_timeout": TIMEOUT},
        )
    return _oauth.authentik


def expects_answer(request):
    """Whether this browser was sent to authentik with the state of this answer: anyone can write the others in a link."""
    return client().framework.get_state_data(request.session, request.GET.get("state")) is not None


def _unique_username(wanted):
    base = User.normalize_username(wanted or "").strip()[:140] or "user"
    candidate, n = base, 1
    while usernames.taken(candidate):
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
    _follow(user, claims)
    user.save()
    return user


def _follow(user, claims):
    """Take the email and the names authentik has."""
    user.email = claims.get("email") or ""
    user.first_name = (claims.get("given_name") or "")[:150]
    user.last_name = (claims.get("family_name") or "")[:150]
    user.display_name = (claims.get("name") or claims.get("preferred_username") or user.username)[:150]


class IdentityTaken(Exception):
    """This identity in authentik already signs in as another User, its owner."""

    def __init__(self, owner):
        super().__init__(owner.pk)
        self.owner = owner


class SessionOver(Exception):
    """The User was disabled or deleted, or their password changed, while authentik answered."""


@transaction.atomic
def link(user, claims):
    """Let this Local User sign in with this identity of authentik too."""
    issuer, subject = claims.get("iss", ""), claims.get("sub", "")
    if not issuer or not subject:
        raise ValueError("ID token has no issuer or subject")
    # Again, now that this transaction is the only one writing: user was read before authentik was asked.
    current = User.objects.filter(pk=user.pk, is_active=True, password=user.password).first()
    if current is None:
        raise SessionOver
    if owner := User.objects.filter(oidc_issuer=issuer, oidc_subject=subject).exclude(pk=user.pk).first():
        raise IdentityTaken(owner)
    current.oidc_issuer, current.oidc_subject = issuer, subject
    _follow(current, claims)
    current.save(update_fields=["oidc_issuer", "oidc_subject", "email", "first_name", "last_name", "display_name"])


def unlink(user):
    """Only their password lets this User in from now on."""
    user.oidc_issuer = user.oidc_subject = ""
    user.save(update_fields=["oidc_issuer", "oidc_subject"])


def remember_sign_in(request, token):
    """After login(): when authentik vouched for the User, and its ID token."""
    request.session[SIGNED_IN_AT] = int(time.time())
    request.session[ID_TOKEN] = token.get("id_token") or ""


def needs_recheck(request):
    """Whether authentik must be asked again about this signed-in User: only when it let them in."""
    if not request.user.oidc_subject:
        return False
    signed_in_at = request.session.get(SIGNED_IN_AT)
    if signed_in_at is None:  # signed in with a password, or a session older than this check
        return not request.user.has_password
    return time.time() - signed_in_at > RECHECK_AFTER


def end_session_url(id_token):
    """authentik's address that ends its own sign-in too, or "" when it offers none, or cannot be reached or trusted."""
    if not id_token:
        return ""
    try:
        endpoint = client().load_server_metadata().get("end_session_endpoint")
    except (OAuthError, RequestException, ValueError):
        return ""
    if not endpoint:
        return ""
    query = urlencode({"id_token_hint": id_token, "client_id": settings.OIDC_CLIENT_ID,
                       "post_logout_redirect_uri": settings.BASE_URL + reverse("accounts:signed_out")})
    return f"{endpoint}{'&' if '?' in endpoint else '?'}{query}"
