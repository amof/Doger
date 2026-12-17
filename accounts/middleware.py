from urllib.parse import quote, urlsplit

from django.contrib.auth import logout
from django.http import HttpResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme

from . import oidc

# Signing in and out goes on as it is.
_SIGN_IN_AND_OUT = ("accounts:login", "accounts:oidc_start", "accounts:callback", "accounts:logout",
                    "accounts:signed_out")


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
        back = self._page(request)
        logout(request)
        target = f"{reverse('accounts:oidc_start')}?next={quote(back, safe='/')}"
        if request.headers.get("HX-Request"):  # reload the whole page rather than swap a part of it
            response = HttpResponse()
            response["HX-Redirect"] = target
            return response
        return redirect(target)

    @staticmethod
    def _page(request):
        """The page to come back to: this one, or for htmx and form posts the page they were sent from."""
        if request.method == "GET" and not request.headers.get("HX-Request"):
            return request.get_full_path()
        url = request.headers.get("HX-Current-URL") or request.headers.get("Referer") or ""
        if not url_has_allowed_host_and_scheme(url, allowed_hosts={request.get_host()}):
            return "/"
        parts = urlsplit(url)
        return (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
