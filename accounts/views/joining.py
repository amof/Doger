"""Pages for someone who has no way in yet: an Invitation, registration, a forgotten password."""

from django.contrib.auth import login
from django.contrib.auth.decorators import login_not_required
from django.contrib.auth.hashers import make_password
from django.db import transaction
from django.http import Http404
from django.shortcuts import redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache

from .. import throttle
from ..forms import NewPasswordForm, NewUserForm
from ..joining import CannotJoin, InvitationGone, join
from ..models import Invitation, PasswordReset


def _sign_in(request, user):
    login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    return redirect("gear:home")


def _link_gone(request, text):
    return render(request, "accounts/link_gone.html", {"text": text}, status=404)


def _signed_in_already(request):
    return render(request, "accounts/link_gone.html", {
        "text": _("You are signed in as %(user)s. Sign out first, then open the link again.") % {"user": request.user}})


def _join(request, invitation=None):
    form = NewUserForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            user = join(form.cleaned_data["username"], form.cleaned_data["password1"], invitation)
        except InvitationGone:
            return _invitation_gone(request)
        except CannotJoin as exc:
            form.add_error(None, str(exc))
        else:
            return _sign_in(request, user)
    return render(request, "accounts/join.html", {"form": form, "invited": invitation is not None})


def _invitation_gone(request):
    return _link_gone(request, _("This invitation was used already, or is too old. Ask for a new one."))


@login_not_required
@never_cache
def invitation(request, token):
    """Opening it does not use it up: apps that preview links open them too."""
    if request.user.is_authenticated:
        return _signed_in_already(request)
    found = Invitation.find(token)
    return _join(request, found) if found else _invitation_gone(request)


@login_not_required
@never_cache
def register(request):
    if not request.instance.registration_open:
        raise Http404("Registration is closed.")
    if request.user.is_authenticated:
        return redirect("gear:home")
    return _join(request)


@login_not_required
@never_cache
def reset_password(request, token):
    if request.user.is_authenticated:
        return _signed_in_already(request)
    gone = _("This link was used already, or is too old. Ask for a new one.")
    reset = PasswordReset.find(token)
    # Someone who only signs in through authentik must not get a password this way either.
    if not reset or not reset.user.is_active or not reset.user.has_password:
        return _link_gone(request, gone)
    user = reset.user
    form = NewPasswordForm(request.POST or None, user=user)
    if request.method == "POST" and form.is_valid():
        password = make_password(form.cleaned_data["password1"])  # slow: not while holding SQLite's write lock
        with transaction.atomic():
            if not reset.use():
                return _link_gone(request, gone)
            user.password = password
            user.save(update_fields=["password"])  # ends the sessions they had
        throttle.succeeded(user.username)
        return _sign_in(request, user)
    return render(request, "accounts/reset_password.html", {"form": form, "username": user.username})
