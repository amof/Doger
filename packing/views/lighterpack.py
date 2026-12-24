"""Tickets 17 and 20: import a LighterPack list as a new Pack List, export one as a LighterPack CSV."""

import os

from django.contrib import messages
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import content_disposition_header
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET

from doger import version
from doger.fetch import FetchError, fetch
from doger.params import int_param

from .. import lighterpack as lp
from ..forms import SourceForm
from ..models import PackList, Trek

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


def _choices(post, review):
    """What the User decided on the review page, as import_list() takes it."""
    actions = {}
    for place in range(len(review.rows)):
        text = post.get(f"row_{place}")
        if text is not None:
            actions[place] = int_param(text[5:]) if text.startswith("link:") else text
    return actions, {c.name: int_param(post.get(f"cat_{n}")) for n, c in enumerate(review.categories)}


def import_review(request):
    data = request.session.get(SESSION_KEY)
    if not data:
        return redirect("packing:import")
    review = lp.review(request.user, lp.from_session(data["rows"]))
    if request.method != "POST":
        return render(request, "packing/import_review.html", {
            "nav": "lists", "name": data["name"], "review": review, "categories": request.user.categories.all(),
            "units": request.user.units})
    done = lp.import_list(review, request.POST.get("list_name") or data["name"], *_choices(request.POST, review))
    del request.session[SESSION_KEY]
    counts = {"name": done.pack_list.name, "linked": done.linked, "new": done.new, "skipped": done.skipped}
    if done.categories:
        summary = _("Imported %(name)s: %(linked)s linked, %(new)s new Gear Items, %(skipped)s skipped, "
                    "new Categories: %(categories)s.") % {**counts, "categories": ", ".join(map(str, done.categories))}
    else:
        summary = _("Imported %(name)s: %(linked)s linked, %(new)s new Gear Items, %(skipped)s skipped.") % counts
    messages.success(request, summary)
    return redirect("packing:edit", pk=done.pack_list.pk)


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
