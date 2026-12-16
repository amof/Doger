"""Ticket 20: download a Pack List or Trek as a LighterPack CSV."""

from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.utils.http import content_disposition_header
from django.views.decorators.http import require_GET

from doger import version

from . import lighterpack as lp
from .models import PackList, Trek


def _csv_response(owner, obj):
    entries = obj.entries.select_related("gear_item__category")
    body = lp.write(entries, owner.categories.all())
    response = HttpResponse(body.encode("utf-8"), content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = content_disposition_header(as_attachment=True, filename=f"{obj.name}.csv")
    # The CSV must stay exactly LighterPack's columns, so the Doger version travels in a header instead.
    response["X-Doger-Version"] = version.label()
    return response


@require_GET
def export_pack_list(request, pk):
    return _csv_response(request.user, get_object_or_404(PackList, pk=pk, owner=request.user))


@require_GET
def export_trek(request, pk):
    return _csv_response(request.user, get_object_or_404(Trek, pk=pk, owner=request.user))
