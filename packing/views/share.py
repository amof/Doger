"""Ticket 12: Share Links, read-only public pages without signing in."""

from django.contrib.auth.decorators import login_not_required
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_POST

from doger import units as u
from gear.images import open_thumbnail

from ..models import PackList, Trek
from ..weights import group_by_category, summarize
from .lists import _render_editor


@require_POST
def toggle_share(request, pk):
    pack_list = get_object_or_404(PackList, pk=pk, owner=request.user)
    if request.POST.get("share") == "on":
        pack_list.share()
    else:
        pack_list.unshare()
    return _render_editor(request, pack_list, part="_share_box")


def _shared(token):
    """What the link shows, while its User is not disabled."""
    return get_object_or_404(PackList.objects.select_related("owner"), share_token=token, owner__is_active=True)


def _visitor_units(request):
    units = request.GET.get("units")
    return units if units in (u.METRIC, u.IMPERIAL) else u.METRIC


def _shared_photo(item, thumb):
    try:
        photo = open_thumbnail(item.image) if thumb else item.image.open("rb")
    except FileNotFoundError as exc:
        raise Http404() from exc
    # Kept by the visitor's browser only: a shared cache could go on serving it after the link is turned off.
    response = FileResponse(photo, content_type="image/webp")
    response["Cache-Control"] = "private, max-age=3600"
    return _no_index(response)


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
def shared_image(request, token, item_pk, thumb=False):
    """Photos of Gear Items that are in the shared list, and only those."""
    pack_list = _shared(token)
    entry = pack_list.entries.select_related("gear_item").filter(gear_item_id=item_pk).first()
    if not entry or not entry.gear_item.image:
        raise Http404()
    return _shared_photo(entry.gear_item, thumb)


# --- Ticket 16: Share Link for a Trek ---------------------------------------------------------

@require_POST
def toggle_trek_share(request, pk):
    trek = get_object_or_404(Trek, pk=pk, owner=request.user)
    if request.POST.get("share") == "on":
        trek.share()
    else:
        trek.unshare()
    if request.headers.get("HX-Request"):
        return render(request, "packing/_share_box.html", {"trek": trek, "pack_list": None})
    return redirect("packing:trek", pk=pk)


def _shared_trek(token):
    return get_object_or_404(Trek.objects.select_related("owner"), share_token=token, owner__is_active=True)


@login_not_required
@require_GET
def shared_trek(request, token):
    trek = _shared_trek(token)
    entries = list(trek.entries.select_related("gear_item__category"))
    response = render(request, "packing/shared_trek.html", {
        "trek": trek,
        "groups": group_by_category(entries, trek.owner.categories.all()),
        "summary": summarize(entries),
        "units": _visitor_units(request),
    })
    return _no_index(response)


@login_not_required
@require_GET
def shared_trek_image(request, token, item_pk, thumb=False):
    trek = _shared_trek(token)
    entry = trek.entries.select_related("gear_item").filter(gear_item_id=item_pk).first()
    if not entry or not entry.gear_item.image:
        raise Http404()
    return _shared_photo(entry.gear_item, thumb)
