from django.contrib.auth import get_user_model, login
from django.contrib.auth.decorators import login_not_required
from django.contrib.auth.hashers import make_password
from django.db import transaction
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache

from . import setup_code
from .forms import SetupForm
from .models import InstanceSettings


@login_not_required
@never_cache
def setup(request):
    """First-run page: create the local admin and choose the time zone."""
    instance = request.instance
    if not instance.setup_code_hash:
        setup_code.announce(instance.new_setup_code())

    form = SetupForm(request.POST or None, instance=instance,
                     initial={"time_zone": instance.time_zone})
    if request.method == "POST" and form.is_valid():
        # Hashing takes a good part of a second: not while holding SQLite's write lock.
        password = make_password(form.cleaned_data["password1"])
        User = get_user_model()
        with transaction.atomic():
            # The form was checked outside the transaction: a double-click's first submit may have set Doger
            # up since. Check again now that this transaction is the only one writing.
            current = InstanceSettings.objects.select_for_update().get(pk=instance.pk)
            if current.is_set_up or not current.check_setup_code(form.cleaned_data["setup_code"]):
                return redirect("gear:inventory")
            admin = User.objects.create(
                username=User.normalize_username(form.cleaned_data["username"]), password=password,
                display_name="Admin", is_staff=True, is_superuser=True,
            )
            current.time_zone = form.cleaned_data["time_zone"]
            current.setup_completed_at = timezone.now()
            current.setup_code_hash = ""
            current.save()
        login(request, admin, backend="django.contrib.auth.backends.ModelBackend")
        return redirect("gear:inventory")
    return render(request, "instance/setup.html", {"form": form})
