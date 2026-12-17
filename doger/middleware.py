import logging

from django.conf import settings
from django.db import OperationalError
from django.http import HttpResponse
from django.urls import reverse
from django.utils import translation
from django.utils.translation import gettext as _

from .params import int_param

logger = logging.getLogger(__name__)


class DatabaseBusyMiddleware:
    """Answers "Doger is busy" (503) when a view waited too long for SQLite's write lock, not a 500.

    SQLite lets one transaction write at a time; another write waits up to the busy timeout, then fails
    with "database is locked". That is a temporary state, so the User is asked to try again. Only errors
    raised by views are caught: Django has already turned those of other middleware into a 500.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_exception(self, request, exception):
        if not (isinstance(exception, OperationalError) and "database is locked" in str(exception)):
            return None
        logger.warning("Database busy, answered 503: %s %s", request.method, request.path)
        response = HttpResponse(_("Doger is busy, try again in a moment."), status=503,
                                content_type="text/plain; charset=utf-8")
        response["Retry-After"] = "5"
        return response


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
            # Before LocaleMiddleware, so the browser's language is not in use yet.
            with translation.override(translation.get_language_from_request(request)):
                text = _("This upload is too large: Doger accepts up to %(size)s MB here.") % {"size": limit // 1_000_000}
            return HttpResponse(text, status=413, content_type="text/plain; charset=utf-8")
        return self.get_response(request)
