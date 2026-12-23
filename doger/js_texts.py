"""The texts static/doger/doger.js shows, in the language of the page.

The Content-Security-Policy allows no inline scripts, so base.html holds them as JSON data, which doger.js reads.
There, t("Copied") looks a text up by its English wording; a test checks that each one is listed here.
"""

from django.utils.translation import gettext as _


def texts():
    return {
        "Add a Label": _("Add a Label"),
        "Add a Label…": _("Add a Label…"),
        "Remove {name}": _("Remove {name}"),
        "Fetching…": _("Fetching…"),
        "Fetch again": _("Fetch again"),
        "Could not read that page.": _("Could not read that page."),
        "Could not reach Doger. Try again.": _("Could not reach Doger. Try again."),
        "Product image": _("Product image"),
        "Photo": _("Photo"),
        "Auto-filled": _("Auto-filled"),
        "From {site}: {fields}. Check the highlighted fields before saving.":
            _("From {site}: {fields}. Check the highlighted fields before saving."),
        "Nothing useful found on {site}.": _("Nothing useful found on {site}."),
        "{number} of {total}": _("{number} of {total}"),
        "Copied": _("Copied"),
        "Copy this link:": _("Copy this link:"),
        "Linked: {linked} · New Gear Items: {created} · Skipped: {skipped} · New Categories: up to {categories}":
            _("Linked: {linked} · New Gear Items: {created} · Skipped: {skipped} · New Categories: up to {categories}"),
    }


def context(request):
    return {"js_texts": texts}
