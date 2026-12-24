"""The User's own page: preferences, password, data, statistics."""

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import logout, update_session_auth_hash
from django.contrib.auth.decorators import login_not_required
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET, require_POST

from gear import storage

from .. import archive
from ..forms import ImportForm, PasswordChangeForm, PreferencesForm
from ..middleware import use_language_of
from ..statistics import profile_statistics


def profile(request):
    """Ticket 21: the User's Profile — their statistics and how Doger shows them weights, prices and texts."""
    form = PreferencesForm(request.POST or None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        use_language_of(request, form.save())  # the message below already speaks the new language
        messages.success(request, _("Preferences saved."))
        return redirect("accounts:profile")
    return render(request, "accounts/profile.html", {
        "form": form, "nav": "profile", "stats": profile_statistics(request.user), "import_form": ImportForm(),
        "oidc_enabled": settings.OIDC_ENABLED,
        "photos_mb": storage.used(request.user) / storage.MB,
        "photos_limit_mb": (storage.limit(request.user) or 0) // storage.MB,
    })


def change_password(request):
    """Only for a Local User: a password of their own would outlive the access of someone removed in authentik."""
    if not request.user.has_password:
        return redirect("accounts:profile")
    form = PasswordChangeForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        request.user.set_password(form.cleaned_data["password1"])
        request.user.save(update_fields=["password"])
        update_session_auth_hash(request, request.user)  # this session goes on, the others end
        messages.success(request, _("Password changed. Your other devices are signed out."))
        return redirect("accounts:profile")
    return render(request, "accounts/password.html", {"form": form, "nav": "profile"})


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
        messages.error(request, _("Choose an archive file to import."))
        return redirect("accounts:profile")
    try:
        result = archive.import_(request.user, form.cleaned_data["archive"])
    except archive.ArchiveError as exc:
        messages.error(request, _("Nothing was imported. %(reason)s") % {"reason": exc})
    else:
        messages.success(request, str(result))
    return redirect("accounts:profile")


@require_POST
def delete_account(request):
    """The User deletes their account and everything in it: Gear Items and photos, Pack Lists, Treks, Labels."""
    user = request.user
    if user.is_local_admin:
        messages.error(request, _("An admin account cannot be deleted here: another admin deletes it from the "
                                  "admin pages."))
    elif request.POST.get("username") != user.username:
        messages.error(request, _("Type your username, %(username)s, to delete your account.")
                       % {"username": user.username})
    else:
        logout(request)
        user.delete()
        return redirect("accounts:account_deleted")
    return redirect("accounts:profile")


@login_not_required
@require_GET
def account_deleted(request):
    return render(request, "accounts/account_deleted.html", {"oidc_enabled": settings.OIDC_ENABLED})
