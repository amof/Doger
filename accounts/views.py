import logging

from authlib.integrations.base_client import OAuthError
from django.conf import settings
from django import forms
from django.contrib import messages
from django.contrib.auth import get_user_model, login, logout
from django.contrib.auth.decorators import login_not_required
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_GET, require_POST
from requests import RequestException

from gear.statistics import profile_statistics

from . import archive, oidc
from .throttle import SignInForm

logger = logging.getLogger(__name__)

NEXT_KEY = "doger_next"


def _safe_next(request, url):
    if url and url_has_allowed_host_and_scheme(url, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return url
    return reverse("gear:inventory")


def _failed(request, reason):
    return render(request, "accounts/sign_in_failed.html", {"reason": reason}, status=400)


@login_not_required
def sign_in(request):
    """The sign-in page: authentik for everyone, a password form for the local admin."""
    if request.user.is_authenticated:
        return redirect(_safe_next(request, request.GET.get("next")))
    form = SignInForm(request, data=request.POST or None)
    if request.method == "POST":
        if form.is_valid():
            login(request, form.get_user())
            return redirect(_safe_next(request, request.POST.get("next")))
    return render(request, "accounts/sign_in.html", {
        "form": form,
        "next": _safe_next(request, request.GET.get("next") or request.POST.get("next")),
        "oidc_enabled": settings.OIDC_ENABLED,
        "show_password_form": request.method == "POST" or not settings.OIDC_ENABLED,
    })


@login_not_required
@require_GET
def oidc_start(request):
    """Send the browser to authentik."""
    if not settings.OIDC_ENABLED:
        return redirect("accounts:login")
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
    if not settings.OIDC_ENABLED:
        return redirect("accounts:login")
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
    oidc.remember_sign_in(request, token)
    return redirect(_safe_next(request, next_url))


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


class PreferencesForm(forms.ModelForm):
    class Meta:
        model = get_user_model()
        fields = ["units", "currency"]
        labels = {"units": "Show weights in", "currency": "Currency of your prices"}


class ImportForm(forms.Form):
    archive = forms.FileField(label="Archive file", widget=forms.ClearableFileInput(attrs={"accept": ".zip,application/zip"}))


def profile(request):
    """Ticket 21: the User's Profile — their statistics and how Doger shows them weights and prices."""
    form = PreferencesForm(request.POST or None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Preferences saved.")
        return redirect("accounts:profile")
    return render(request, "accounts/profile.html", {
        "form": form, "nav": "profile", "stats": profile_statistics(request.user), "import_form": ImportForm(),
    })


@require_GET
def export_data(request):
    """Everything the User has in Doger, in one file they can keep or import elsewhere."""
    response = HttpResponse(archive.export(request.user), content_type="application/zip")
    response["Content-Disposition"] = f'attachment; filename="{archive.filename()}"'
    response["Cache-Control"] = "private, no-store"
    return response


@require_POST
def import_data(request):
    form = ImportForm(request.POST, request.FILES)
    if not form.is_valid():
        messages.error(request, "Choose an archive file to import.")
        return redirect("accounts:profile")
    try:
        result = archive.import_(request.user, form.cleaned_data["archive"])
    except archive.ArchiveError as exc:
        messages.error(request, f"Nothing was imported. {exc}")
    else:
        messages.success(request, str(result))
    return redirect("accounts:profile")


@require_POST
def delete_account(request):
    """The User deletes their account and everything in it: Gear Items and photos, Pack Lists, Treks, Labels."""
    user = request.user
    if user.is_superuser:
        messages.error(request, "An admin account cannot be deleted here: another admin deletes it from the admin pages.")
    elif request.POST.get("username") != user.username:
        messages.error(request, f"Type your username, {user.username}, to delete your account.")
    else:
        logout(request)
        user.delete()
        return redirect("accounts:account_deleted")
    return redirect("accounts:profile")


@login_not_required
@require_GET
def account_deleted(request):
    return render(request, "accounts/account_deleted.html")
