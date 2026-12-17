"""Tickets 17 and 20: import a LighterPack list as a new Pack List, export one as a LighterPack CSV."""

import os
from decimal import Decimal

from django import forms
from django.contrib import messages
from django.core.validators import URLValidator
from django.db import transaction
from django.db.models import Max
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import content_disposition_header
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET

from doger import version
from doger.fetch import FetchError, fetch
from doger.params import int_param
from gear.models import Category, GearItem, category_key

from .. import lighterpack as lp
from ..forms import SourceForm
from ..models import PackList, PackListEntry, Trek

SESSION_KEY = "lighterpack_import"
CSV_MAX_BYTES = 2_000_000


def import_source(request):
    form = SourceForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        try:
            if form.cleaned_data.get("csv_file"):
                upload = form.cleaned_data["csv_file"]
                if upload.size > CSV_MAX_BYTES:
                    raise lp.ImportError_(_("This file is too large for a LighterPack list."))
                body, name = upload.read(), os.path.splitext(upload.name)[0]
            else:
                got = fetch(lp.csv_url(form.cleaned_data["link"]), max_bytes=CSV_MAX_BYTES, accept="text/csv,*/*")
                body, name = got.body, os.path.splitext(got.filename)[0] if got.filename else ""
            rows = lp.parse(body)
        except (lp.ImportError_, FetchError) as exc:
            form.add_error(None, str(exc))
        else:
            request.session[SESSION_KEY] = {"name": (name or _("LighterPack list"))[:120], "rows": lp.as_session(rows)}
            return redirect("packing:import_review")
    return render(request, "packing/import_source.html", {"nav": "lists", "form": form})


def _review_context(request, data):
    user = request.user
    categories = list(user.categories.all())
    by_name = {}
    for c in categories:
        by_name.setdefault(category_key(c.name), c)
    rows = data["rows"]
    lp_categories = []
    for r in rows:
        if r["category"] not in [c["name"] for c in lp_categories]:
            lp_categories.append({"name": r["category"], "count": 0, "match": by_name.get(category_key(r["category"]))})
        next(c for c in lp_categories if c["name"] == r["category"])["count"] += 1
    items = list(user.gear_items.exclude(status=GearItem.Status.RETIRED))
    review = []
    for i, (row, (exact, similar)) in enumerate(zip(rows, lp.match(rows, items), strict=True)):
        review.append({
            "i": i, "row": row, "exact": exact, "similar": similar,
            "default": f"link:{exact.pk}" if exact else "new",
            "weight_differs": bool(exact and abs(exact.weight_grams - row["grams"]) > 2),
        })
    return {"nav": "lists", "name": data["name"], "lp_categories": lp_categories, "categories": categories,
            "rows": review, "units": user.units}


def _resolve_category(user, lp_name, choice, created):
    choice = int_param(choice)
    if choice:
        found = user.categories.filter(pk=choice).first()
        if found:
            return found
    existing = next((c for c in user.categories.all() if category_key(c.name) == category_key(lp_name)), None)
    if existing:
        return existing
    position = (user.categories.aggregate(m=Max("position"))["m"] or 0) + 1
    category = Category.objects.create(owner=user, name=lp_name, position=position)
    created.append(str(category))
    return category


def import_review(request):
    data = request.session.get(SESSION_KEY)
    if not data:
        return redirect("packing:import")
    context = _review_context(request, data)
    if request.method == "POST":
        user = request.user
        allowed = {item.pk: item for item in user.gear_items.exclude(status=GearItem.Status.RETIRED)}
        url_ok = URLValidator(schemes=["http", "https"])
        with transaction.atomic():
            created_categories, mapping = [], {}
            for n, c in enumerate(context["lp_categories"]):
                mapping[c["name"]] = (request.POST.get(f"cat_{n}", ""), c["name"])
            pack_list = PackList.objects.create(owner=user, name=(request.POST.get("list_name") or data["name"])[:120])
            linked = new = skipped = 0
            resolved = {}
            for entry in context["rows"]:
                row, action = entry["row"], request.POST.get(f"row_{entry['i']}", entry["default"])
                if action == "skip":
                    skipped += 1
                    continue
                item = None
                if action.startswith("link:"):
                    item = allowed.get(int_param(action[5:]))
                if item:
                    linked += 1
                else:
                    if row["category"] not in resolved:
                        choice, name = mapping[row["category"]]
                        resolved[row["category"]] = _resolve_category(user, name, choice, created_categories)
                    try:
                        url_ok(row["url"])
                        product_url = row["url"]
                    except forms.ValidationError:
                        product_url = ""
                    item = GearItem.objects.create(
                        owner=user, category=resolved[row["category"]], name=row["name"], model=row["desc"],
                        weight_grams=row["grams"], quantity_owned=row["qty"], product_url=product_url,
                        price=Decimal(row["price"]) if row["price"] else None,
                    )
                    new += 1
                PackListEntry.objects.create(pack_list=pack_list, gear_item=item, quantity=row["qty"],
                                             worn=row["worn"], consumable=row["consumable"])
        del request.session[SESSION_KEY]
        counts = {"name": pack_list.name, "linked": linked, "new": new, "skipped": skipped}
        if created_categories:
            summary = _("Imported %(name)s: %(linked)s linked, %(new)s new Gear Items, %(skipped)s skipped, "
                        "new Categories: %(categories)s.") % {**counts, "categories": ", ".join(created_categories)}
        else:
            summary = _("Imported %(name)s: %(linked)s linked, %(new)s new Gear Items, %(skipped)s skipped.") % counts
        messages.success(request, summary)
        return redirect("packing:edit", pk=pack_list.pk)
    return render(request, "packing/import_review.html", context)


# ---------- export (ticket 20) ----------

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
