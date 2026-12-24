"""Slow down the guessing of Local Users' passwords.

After LIMIT wrong passwords for one username within WINDOW, that username cannot sign in with a password
until the window has passed, counted from the first wrong one. Counts live in the cache, so each gunicorn
worker keeps its own and a restart clears them. The client's address is not used: behind the reverse proxy
every request comes from the proxy.
"""

import hashlib

from django import forms
from django.contrib.admin.forms import AdminAuthenticationForm
from django.contrib.auth.forms import AuthenticationForm
from django.core.cache import cache
from django.utils.translation import gettext_lazy as _

from doger.names import folded

from . import usernames

LIMIT = 5
WINDOW = 15 * 60
MESSAGE = _("Too many wrong passwords for this account. Try again in 15 minutes.")


def _key(username):
    """One count whatever the capitals, except when two usernames differ by them alone: then one for each, or
    either User could clear the count of the other by signing in."""
    username = username.strip()
    if len(usernames.alike(username)) < 2:
        username = folded(username)
    return "doger-sign-in-failures:" + hashlib.sha256(username.encode()).hexdigest()


def locked(username):
    return cache.get(_key(username), 0) >= LIMIT


def failed(username):
    key = _key(username)
    cache.add(key, 0, WINDOW)
    try:
        cache.incr(key)
    except ValueError:  # expired between the two calls
        cache.set(key, 1, WINDOW)


def succeeded(username):
    cache.delete(_key(username))


class ThrottledMixin:
    """For an AuthenticationForm: refuse a locked username, count wrong passwords, forget them on success.

    The username may be typed with other capitals than its User has.
    """

    def clean(self):
        username = self.cleaned_data.get("username") or ""
        if username and locked(username):
            raise forms.ValidationError(MESSAGE, code="throttled")
        if username:
            self.cleaned_data["username"] = usernames.stored(username)
        try:
            cleaned = super().clean()
        except forms.ValidationError as error:
            if username and getattr(error, "code", None) == "invalid_login":
                failed(username)
            raise
        if username:
            succeeded(username)
        return cleaned


class SignInForm(ThrottledMixin, AuthenticationForm):
    pass


class AdminSignInForm(ThrottledMixin, AdminAuthenticationForm):
    pass
