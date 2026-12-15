import logging

from authlib.integrations.base_client import OAuthError
from django.conf import settings
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_not_required
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_GET, require_POST
from requests import RequestException

from . import oidc

logger = logging.getLogger(__name__)

NEXT_KEY = "doger_next"


def _safe_next(request, url):
    if url and url_has_allowed_host_and_scheme(url, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return url
    return reverse("gear:inventory")


def _failed(request, reason):
    return render(request, "accounts/sign_in_failed.html", {"reason": reason}, status=400)


@login_not_required
@require_GET
def sign_in(request):
    """Send the browser to authentik."""
    request.session[NEXT_KEY] = _safe_next(request, request.GET.get("next"))
    redirect_uri = settings.BASE_URL + reverse("accounts:callback")
    try:
        return oidc.client().authorize_redirect(request, redirect_uri)
    except RequestException:
        logger.exception("Could not reach the OIDC provider")
        return render(request, "accounts/sign_in_failed.html",
                      {"reason": "authentik could not be reached. Try again in a moment."}, status=502)


@login_not_required
@require_GET
def callback(request):
    """authentik sends the browser back here after sign-in."""
    if "error" in request.GET:
        return _failed(request, request.GET.get("error_description") or request.GET["error"])
    try:
        token = oidc.client().authorize_access_token(request)
        claims = token.get("userinfo") or {}
        user = oidc.provision_user(claims)
    except (OAuthError, ValueError) as exc:
        logger.warning("Sign-in failed: %s", exc)
        return _failed(request, "The answer from authentik could not be verified.")
    except RequestException:
        logger.exception("Could not reach the OIDC provider")
        return _failed(request, "authentik could not be reached. Try again in a moment.")

    if not user.is_active:
        return render(request, "accounts/sign_in_failed.html",
                      {"reason": "This account is disabled in Doger."}, status=403)

    next_url = request.session.pop(NEXT_KEY, None)
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    return redirect(_safe_next(request, next_url))


@require_POST
def sign_out(request):
    logout(request)
    return redirect("accounts:signed_out")


@login_not_required
@require_GET
def signed_out(request):
    return render(request, "accounts/signed_out.html")
