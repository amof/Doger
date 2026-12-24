import logging

from django.conf import settings
from django.db import OperationalError
from django.http import HttpResponse
from django.utils.translation import gettext as _

from accounts import archive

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

    It has to stand before CsrfViewMiddleware, which reads the body to find its token. Both do so just before the
    view, when the User is known: an archive may be as large as their photos.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        return self.get_response(request)

    def process_view(self, request, view_func, view_args, view_kwargs):
        length = int_param(request.META.get("CONTENT_LENGTH"))
        if length is None or length <= settings.MAX_REQUEST_BYTES:
            return None
        limit = settings.MAX_REQUEST_BYTES
        if request.resolver_match.view_name == "accounts:import_data":
            limit = archive.max_bytes(request.user)
        if limit is None or length <= limit:
            return None
        return HttpResponse(_("This upload is too large: Doger accepts up to %(size)s MB here.") % {"size": limit // 1_000_000},
                            status=413, content_type="text/plain; charset=utf-8")
