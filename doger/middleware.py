from django.conf import settings
from django.http import HttpResponse
from django.urls import reverse

from .params import int_param


class RequestSizeLimitMiddleware:
    """Refuses a request body larger than any Doger form needs, before reading any of it.

    Django keeps a file upload in memory or in a temporary file whatever its size, and the forms check
    the size only afterwards; this stops an upload of gigabytes from filling the disk on the way.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        limit = settings.ARCHIVE_MAX_BYTES if request.path == reverse("accounts:import_data") else settings.MAX_REQUEST_BYTES
        length = int_param(request.META.get("CONTENT_LENGTH"))
        if length is not None and length > limit:
            return HttpResponse(
                f"This upload is too large: Doger accepts up to {limit // 1_000_000} MB here.",
                status=413, content_type="text/plain; charset=utf-8",
            )
        return self.get_response(request)
