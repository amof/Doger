"""The Users page, for the Local Admin: who uses Doger, and who may join. Nothing of what they have in it."""

from functools import wraps

from django.conf import settings
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST

from ..forms import JoiningForm
from ..models import Invitation, PasswordReset, User


def local_admin_only(view):
    @wraps(view)
    def guarded(request, *args, **kwargs):
        if not request.user.is_superuser:
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return never_cache(guarded)


def _page(request, form=None, new_link=None):
    return render(request, "accounts/users.html", {
        "nav": "profile",
        "users": User.objects.order_by("-is_superuser", "username"),
        "invitations": [i for i in Invitation.objects.all() if not i.expired],
        "form": form or JoiningForm(instance=request.instance),
        "new_link": new_link,
    })


def _someone(pk):
    """A User the page may change: not the Local Admin, who keeps Doger reachable."""
    return get_object_or_404(User, pk=pk, is_superuser=False)


def _link(name, token):
    return settings.BASE_URL + reverse(name, args=[token])


@local_admin_only
@require_GET
def users(request):
    return _page(request)


@local_admin_only
@require_POST
def save_joining(request):
    form = JoiningForm(request.POST, instance=request.instance)
    if not form.is_valid():
        return _page(request, form)
    form.instance.save(update_fields=form.fields)  # not the count of registrations, which may have changed since
    messages.success(request, _("Saved."))
    return redirect("accounts:users")


@local_admin_only
@require_POST
def invite(request):
    """Shows the link in this answer, without a redirect: Doger keeps only its hash, so there is no other time."""
    return _page(request, new_link={"url": _link("accounts:invitation", Invitation.issue())})


@local_admin_only
@require_POST
def revoke_invitation(request, pk):
    Invitation.objects.filter(pk=pk).delete()
    messages.success(request, _("Invitation revoked."))
    return redirect("accounts:users")


@local_admin_only
@require_POST
def make_reset_link(request, pk):
    user = _someone(pk)
    if not user.has_password or not user.is_active:
        return redirect("accounts:users")
    return _page(request, new_link={"url": _link("accounts:reset_password", PasswordReset.issue(user)), "user": user})


@local_admin_only
@require_POST
def set_active(request, pk):
    """Disabled: signed out at once, no way in, and their Share Links stop. Nothing of theirs is lost."""
    user = _someone(pk)
    user.is_active = request.POST.get("active") == "yes"
    user.save(update_fields=["is_active"])
    messages.success(request, (_("%(user)s can sign in again.") if user.is_active else _("%(user)s is disabled."))
                     % {"user": user})
    return redirect("accounts:users")


@local_admin_only
def delete_user(request, pk):
    user = _someone(pk)
    wrong = False
    if request.method == "POST":
        if request.POST.get("username") == user.username:
            name = str(user)
            user.delete()
            messages.success(request, _("%(user)s is deleted.") % {"user": name})
            return redirect("accounts:users")
        wrong = True
    return render(request, "accounts/user_confirm_delete.html", {"someone": user, "wrong": wrong, "nav": "profile"})
