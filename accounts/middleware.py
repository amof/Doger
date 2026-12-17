from urllib.parse import quote, urlsplit

from django.conf import settings
from django.contrib.auth import logout
from django.contrib.auth import middleware as auth_middleware
from django.contrib.auth.views import redirect_to_login
from django.http import HttpResponse
from django.shortcuts import redirect, resolve_url
from django.urls import reverse
from django.utils import translation
from django.utils.http import url_has_allowed_host_and_scheme

from . import oidc

# Signing in and out goes on as it is.
_SIGN_IN_AND_OUT = ("accounts:login", "accounts:oidc_start", "accounts:callback", "accounts:logout",
                    "accounts:signed_out")


def use_language_of(request, user):
    """The language the User chose on their Profile; without one, or once Doger no longer has it, the browser's."""
    chosen = user.language if user.is_authenticated else ""
    translation.activate(chosen if chosen in dict(settings.LANGUAGES) else translation.get_language_from_request(request))
    request.LANGUAGE_CODE = translation.get_language()


class LanguageMiddleware:
    """After Django's LocaleMiddleware, which applies the browser's language."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        use_language_of(request, request.user)
        return self.get_response(request)


class AuthentikRecheckMiddleware:
    """Ends a session signed in through authentik once oidc.RECHECK_AFTER has passed, and goes through
    authentik back to the same page: at once while the User may still sign in there, refused otherwise.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if (not request.user.is_authenticated or request.path in {reverse(n) for n in _SIGN_IN_AND_OUT}
                or not oidc.needs_recheck(request)):
            return self.get_response(request)
        back = page_to_come_back_to(request)
        logout(request)
        return whole_page_redirect(request, f"{reverse('accounts:oidc_start')}?next={quote(back, safe='/')}")


class LoginRequiredMiddleware(auth_middleware.LoginRequiredMiddleware):
    """Django's, except that an htmx request loads the sign-in page whole, then comes back to its page:
    following the redirect itself, htmx swapped the sign-in page into the part of the page it was changing.
    """

    def handle_no_permission(self, request, view_func):
        if not request.headers.get("HX-Request"):
            return super().handle_no_permission(request, view_func)
        login = redirect_to_login(page_to_come_back_to(request), resolve_url(self.get_login_url(view_func)),
                                  self.get_redirect_field_name(view_func))
        return whole_page_redirect(request, login.url)


def page_to_come_back_to(request):
    """This page, or for htmx and form posts the page they were sent from."""
    if request.method == "GET" and not request.headers.get("HX-Request"):
        return request.get_full_path()
    url = request.headers.get("HX-Current-URL") or request.headers.get("Referer") or ""
    if not url_has_allowed_host_and_scheme(url, allowed_hosts={request.get_host()}):
        return "/"
    parts = urlsplit(url)
    return (parts.path or "/") + (f"?{parts.query}" if parts.query else "")


def whole_page_redirect(request, url):
    """A redirect; to htmx, one it follows by loading the whole page rather than swapping it into a part."""
    if not request.headers.get("HX-Request"):
        return redirect(url)
    response = HttpResponse()
    response["HX-Redirect"] = url
    return response
