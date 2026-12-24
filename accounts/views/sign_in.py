"""Signing in and out: with a password, or through authentik, which the Profile can also link."""

import logging
import secrets

from authlib.integrations.base_client import OAuthError
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_not_required
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_POST
from requests import RequestException

from .. import oidc
from ..throttle import SignInForm

logger = logging.getLogger(__name__)

NEXT_KEY = "doger_next"
# While a Local User links authentik from their Profile: their primary key.
LINK_KEY = "doger_link_authentik_to"
# How the state of such a request to authentik starts. It comes back with the answer, and authlib checks it, so an
# answer to a link is never taken for one to a sign-in, nor the reverse, whatever other tabs do meanwhile.
LINK_STATE = "link."


def _safe_next(request, url):
    if url and url_has_allowed_host_and_scheme(url, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return url
    return reverse("gear:home")


def _failed(request, reason, linking=False):
    if linking and request.user.is_authenticated:
        messages.error(request, _("authentik was not linked. %(reason)s") % {"reason": reason})
        return redirect("accounts:profile")
    return render(request, "accounts/sign_in_failed.html", {"reason": reason}, status=400)


@login_not_required
def sign_in(request):
    """The sign-in page: authentik when it is set up, and a password for Local Users."""
    if request.user.is_authenticated:
        return redirect(_safe_next(request, request.GET.get("next")))
    form = SignInForm(request, data=request.POST or None)
    if settings.OIDC_ENABLED:
        # Most press its button: on phones the keyboard would open over it.
        form.fields["username"].widget.attrs.pop("autofocus", None)
    if request.method == "POST" and form.is_valid():
        login(request, form.get_user())
        return redirect(_safe_next(request, request.POST.get("next")))
    return render(request, "accounts/sign_in.html", {
        "form": form,
        "next": _safe_next(request, request.GET.get("next") or request.POST.get("next")),
        "oidc_enabled": settings.OIDC_ENABLED,
        "registration_open": request.instance.registration_open,
    })


@login_not_required
@require_GET
def oidc_start(request):
    """Send the browser to authentik."""
    if not settings.OIDC_ENABLED:
        return redirect("accounts:login")
    request.session[NEXT_KEY] = _safe_next(request, request.GET.get("next"))
    return _go_to_authentik(request)


@require_GET
def link_authentik(request):
    """A Local User links authentik. A plain link on the Profile, not a form: the Content-Security-Policy keeps
    the browser from following a form to another site.
    """
    if (not settings.OIDC_ENABLED or not request.user.has_password or request.user.oidc_subject
            or request.headers.get("Sec-Fetch-Site") == "cross-site"):
        return redirect("accounts:profile")
    request.session[LINK_KEY] = request.user.pk
    return _go_to_authentik(request, state=LINK_STATE + secrets.token_urlsafe(32))


def _go_to_authentik(request, **params):
    redirect_uri = settings.BASE_URL + reverse("accounts:callback")
    try:
        return oidc.client().authorize_redirect(request, redirect_uri, **params)
    except OAuthError as exc:  # such as an issuer that is not the one expected: see DOGER_OIDC_ISSUER
        logger.error("Sign-in could not start: %s", exc)
        return _failed(request, _("The answer from authentik could not be verified."))
    except RequestException:
        logger.exception("Could not reach the OIDC provider")
        return render(request, "accounts/sign_in_failed.html",
                      {"reason": _("authentik could not be reached. Try again in a moment.")}, status=502)


@login_not_required
@require_GET
def callback(request):
    """authentik sends the browser back here, after a sign-in or to link it to a Local User."""
    if not settings.OIDC_ENABLED:
        return redirect("accounts:login")
    linking = request.GET.get("state", "").startswith(LINK_STATE)
    if "error" in request.GET:
        if not oidc.expects_answer(request):
            logger.warning("An error from authentik for no sign-in of this browser: %r", request.GET["error"])
            return _failed(request, _("The answer from authentik could not be verified."), linking)
        return _failed(request, request.GET.get("error_description") or request.GET["error"], linking)
    try:
        token = oidc.client().authorize_access_token(request)
        claims = token.get("userinfo") or {}
        if linking:
            return _finish_linking(request, claims)
        user = oidc.provision_user(claims)
    except (OAuthError, ValueError) as exc:
        logger.warning("Sign-in failed: %s", exc)
        return _failed(request, _("The answer from authentik could not be verified."), linking)
    except RequestException:
        logger.exception("Could not reach the OIDC provider")
        return _failed(request, _("authentik could not be reached. Try again in a moment."), linking)

    if not user.is_active:
        return render(request, "accounts/sign_in_failed.html",
                      {"reason": _("This account is disabled in Doger.")}, status=403)

    next_url = request.session.pop(NEXT_KEY, None)
    login(request, user)
    oidc.remember_sign_in(request, token)
    return redirect(_safe_next(request, next_url))


def _identity_taken(owner):
    """What to do about the User who has this identity already."""
    if owner.has_password:
        return _("This authentik account is already linked to another account in Doger. Sign in with it, disconnect "
                 "authentik on its Profile, then link authentik here again.")
    if owner.is_local_admin:  # who cannot delete their account from the Profile
        return _("This authentik account already has its own account in Doger, an admin account. Another admin has to "
                 "delete it from the admin pages before you can link authentik here.")
    return _("This authentik account already has its own account in Doger. Sign in with it, download its data if it "
             "has any, delete that account from its Profile, then link authentik here again.")


def _finish_linking(request, claims):
    if not request.user.is_authenticated or request.user.pk != request.session.get(LINK_KEY):  # signed out meanwhile
        return redirect("accounts:login")
    try:
        oidc.link(request.user, claims)
    except oidc.SessionOver:
        return redirect("accounts:login")
    except oidc.IdentityTaken as exc:
        messages.error(request, _identity_taken(exc.owner))
    else:
        messages.success(request, _("You can now sign in through authentik too."))
    return redirect("accounts:profile")


@require_POST
def unlink_authentik(request):
    if request.user.has_password:  # else nothing would let them in any more
        oidc.unlink(request.user)
        messages.success(request, _("authentik is disconnected."))
    return redirect("accounts:profile")


# Where signed_out finds authentik's sign-out address, kept across logout() for that one page.
END_SESSION_KEY = "doger_authentik_end_session"


@require_POST
def sign_out(request):
    """Ends the Doger session; the signed-out page then offers to end the authentik sign-in too.

    Not done at once: depending on its version and settings, authentik's sign-out can stop on its own page.
    """
    end_session = oidc.end_session_url(request.session.get(oidc.ID_TOKEN, ""))
    logout(request)
    if end_session:
        request.session[END_SESSION_KEY] = end_session
    return redirect("accounts:signed_out")


@login_not_required
@require_GET
def signed_out(request):
    return render(request, "accounts/signed_out.html", {"end_session": request.session.pop(END_SESSION_KEY, "")})
