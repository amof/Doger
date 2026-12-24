"""Ticket 09: "Fetch details" on the Gear Item form."""

import re
import time
import uuid

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.exceptions import ValidationError
from django.http import FileResponse, Http404, JsonResponse
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from doger import units as u
from doger.fetch import TOTAL_TIMEOUT, FetchError, fetch

from ..autofill import decode, extract
from ..images import forget_old_tmp_images, process_upload, tmp_image_name
from ..storage import StorageFull, check_room

PAGE_MAX_BYTES = 3_000_000
IMAGE_MAX_BYTES = 10_000_000
TOKEN = re.compile(r"^[0-9a-f]{32}$")


def _fetch_image(user, image_url, deadline):
    """Download, check and store the product image; return its token, or None. Raises StorageFull."""
    try:
        got = fetch(image_url, max_bytes=IMAGE_MAX_BYTES, deadline=deadline, accept="image/*")
        if not got.content_type.startswith("image/"):
            return None
        content = process_upload(ContentFile(got.body, name="image"))
    except (FetchError, ValidationError):
        return None
    check_room(user, content.size)
    token = uuid.uuid4().hex
    default_storage.save(tmp_image_name(user, token), content)
    return token


@require_POST
def autofill(request):
    url = request.POST.get("url", "").strip()
    if not url:
        return JsonResponse({"error": _("Paste the address of a product page first.")}, status=400)
    # One time limit for the page and its image together, not one each.
    deadline = time.monotonic() + TOTAL_TIMEOUT
    try:
        page = fetch(url, max_bytes=PAGE_MAX_BYTES, deadline=deadline, accept="text/html,application/xhtml+xml")
    except FetchError as exc:
        return JsonResponse({"error": str(exc)}, status=422)
    if "html" not in page.content_type:
        return JsonResponse({"error": _("That address is not a web page.")}, status=422)

    found = extract(decode(page.body, page.charset), page.url)
    user = request.user
    forget_old_tmp_images()  # of every User: some never come back to their form
    notes, token = [], None
    if found["image_url"]:
        try:
            token = _fetch_image(user, found["image_url"], deadline)
            if not token:
                notes.append(_("The product image could not be downloaded."))
        except StorageFull as exc:
            notes.extend(exc.messages)
    price = found["price"]
    if price is not None and found["currency"] and found["currency"].upper() != user.currency:
        notes.append(_("The page shows a price in %(currency)s, not %(yours)s; price left empty.")
                     % {"currency": found["currency"].upper(), "yours": user.currency})
        price = None

    data = {
        "source": found["source"],
        "fields": {
            "name": found["name"][:150],
            "brand": found["brand"][:100],
            "weight": str(u.to_display(found["weight_grams"], user.units)) if found["weight_grams"] else "",
            "price": f"{price:.2f}" if price is not None else "",
            "product_url": page.url[:500],
        },
        "image_token": token or "",
        "notes": notes,
    }
    data["fields"] = {k: v for k, v in data["fields"].items() if v}
    return JsonResponse(data)


def autofill_image(request, token):
    """Preview of a fetched image before the Gear Item is saved; only for the User who fetched it."""
    if not TOKEN.match(token):
        raise Http404()
    name = tmp_image_name(request.user, token)
    if not default_storage.exists(name):
        raise Http404()
    response = FileResponse(default_storage.open(name, "rb"), content_type="image/webp")
    response["Cache-Control"] = "private, no-store"
    return response
