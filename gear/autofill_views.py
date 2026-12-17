"""Ticket 09: "Fetch details" on the Gear Item form."""

import re
import time
import uuid

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.exceptions import ValidationError
from django.http import FileResponse, Http404, JsonResponse
from django.views.decorators.http import require_POST

from . import units as u
from .autofill import extract
from .fetch import TOTAL_TIMEOUT, FetchError, fetch
from .images import process_upload

PAGE_MAX_BYTES = 3_000_000
IMAGE_MAX_BYTES = 10_000_000
TOKEN = re.compile(r"^[0-9a-f]{32}$")
TMP_MAX_AGE = 24 * 3600


def tmp_image_name(user, token):
    return f"tmp/{user.pk}/{token}.webp"


def _forget_old_tmp_images(user):
    folder = f"tmp/{user.pk}"
    try:
        _, files = default_storage.listdir(folder)
    except FileNotFoundError:
        return
    for name in files:
        path = f"{folder}/{name}"
        if time.time() - default_storage.get_modified_time(path).timestamp() > TMP_MAX_AGE:
            default_storage.delete(path)


def _fetch_image(user, image_url, deadline):
    """Download, check and store the product image; return its token, or None."""
    try:
        got = fetch(image_url, max_bytes=IMAGE_MAX_BYTES, deadline=deadline, accept="image/*")
        if not got.content_type.startswith("image/"):
            return None
        content = process_upload(ContentFile(got.body, name="image"))
    except (FetchError, ValidationError):
        return None
    token = uuid.uuid4().hex
    default_storage.save(tmp_image_name(user, token), content)
    return token


@require_POST
def autofill(request):
    url = request.POST.get("url", "").strip()
    if not url:
        return JsonResponse({"error": "Paste the address of a product page first."}, status=400)
    # One time limit for the page and its image together, not one each.
    deadline = time.monotonic() + TOTAL_TIMEOUT
    try:
        page = fetch(url, max_bytes=PAGE_MAX_BYTES, deadline=deadline, accept="text/html,application/xhtml+xml")
    except FetchError as exc:
        return JsonResponse({"error": str(exc)}, status=422)
    if "html" not in page.content_type:
        return JsonResponse({"error": "That address is not a web page."}, status=422)

    found = extract(page.body.decode("utf-8", errors="replace"), page.url)
    user = request.user
    _forget_old_tmp_images(user)
    token = _fetch_image(user, found["image_url"], deadline) if found["image_url"] else None

    notes = []
    price = found["price"]
    if price is not None and found["currency"] and found["currency"].upper() != user.currency:
        notes.append(f"The page shows a price in {found['currency'].upper()}, not {user.currency}; price left empty.")
        price = None
    if found["image_url"] and not token:
        notes.append("The product image could not be downloaded.")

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
