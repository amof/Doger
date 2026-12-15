from django.contrib.auth import get_user_model, login
from django.contrib.auth.decorators import login_not_required
from django.db import transaction
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache

from . import setup_code
from .forms import SetupForm


@login_not_required
@never_cache
def setup(request):
    """First-run page: create the local admin and choose the time zone (ADR 0005)."""
    instance = request.instance
    if not instance.setup_code_hash:
        setup_code.announce(instance.new_setup_code())

    form = SetupForm(request.POST or None, instance=instance,
                     initial={"time_zone": instance.time_zone})
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            admin = get_user_model().objects.create_superuser(
                username=form.cleaned_data["username"], email="", password=form.cleaned_data["password1"],
                display_name="Admin",
            )
            instance.time_zone = form.cleaned_data["time_zone"]
            instance.setup_completed_at = timezone.now()
            instance.setup_code_hash = ""
            instance.save()
        login(request, admin, backend="django.contrib.auth.backends.ModelBackend")
        return redirect("gear:inventory")
    return render(request, "instance/setup.html", {"form": form})
