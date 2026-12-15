"""Ticket 12: Share Links, read-only public pages without signing in."""

from django.contrib.auth.decorators import login_not_required
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, render
from django.views.decorators.http import require_GET, require_POST

from gear import units as u

from .models import PackList
from .views import _render_editor
from .weights import group_by_category, summarize


@require_POST
def toggle_share(request, pk):
    pack_list = get_object_or_404(PackList, pk=pk, owner=request.user)
    if request.POST.get("share") == "on":
        pack_list.share()
    else:
        pack_list.unshare()
    return _render_editor(request, pack_list)


def _shared(token):
    return get_object_or_404(PackList.objects.select_related("owner"), share_token=token)


def _visitor_units(request):
    units = request.GET.get("units")
    return units if units in (u.METRIC, u.IMPERIAL) else u.METRIC


def _no_index(response):
    response["X-Robots-Tag"] = "noindex, nofollow"
    response["Referrer-Policy"] = "no-referrer"
    return response


@login_not_required
@require_GET
def shared_pack_list(request, token):
    pack_list = _shared(token)
    entries = list(pack_list.entries.select_related("gear_item__category"))
    response = render(request, "packing/shared.html", {
        "pack_list": pack_list,
        "groups": group_by_category(entries, pack_list.owner.categories.all()),
        "summary": summarize(entries),
        "units": _visitor_units(request),
    })
    return _no_index(response)


@login_not_required
@require_GET
def shared_image(request, token, item_pk):
    """Photos of Gear Items that are in the shared list, and only those."""
    pack_list = _shared(token)
    entry = pack_list.entries.select_related("gear_item").filter(gear_item_id=item_pk).first()
    if not entry or not entry.gear_item.image:
        raise Http404()
    response = FileResponse(entry.gear_item.image.open("rb"), content_type="image/webp")
    response["Cache-Control"] = "public, max-age=86400"
    return _no_index(response)
