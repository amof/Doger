from django.conf import settings
from django.http import Http404
from django.shortcuts import redirect
from django.urls import reverse
from django.utils import timezone

from .models import InstanceSettings

# The container healthcheck, reachable before setup too; that exact path only.
ALWAYS_OPEN = {"/healthz"}


class InstanceMiddleware:
    """Sends everyone to the setup page until Doger is set up, and applies its time zone."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path in ALWAYS_OPEN:
            return self.get_response(request)
        instance = InstanceSettings.load()
        request.instance = instance
        setup_url = reverse("instance:setup")
        path = request.path

        if not instance.is_set_up:
            if not (path == setup_url or path.startswith("/" + settings.STATIC_URL.lstrip("/"))):
                return redirect(setup_url)
        elif path == setup_url:
            raise Http404("Doger is already set up.")

        timezone.activate(instance.zone)
        try:
            return self.get_response(request)
        finally:
            timezone.deactivate()
