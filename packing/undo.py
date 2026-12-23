"""Ticket 26: delete at once and offer Undo, instead of asking first.

A deletion is remembered in the User's session for a short while: enough to put the Pack List, Trek or Entry
back exactly as it was (same id, so the same address and the same Share Link) when the User presses Undo.
"""

import datetime
import json
import secrets
from dataclasses import dataclass

from django.contrib import messages
from django.db import transaction
from django.utils import timezone

from .models import PackList, PackListEntry, Trek, TrekEntry
from .outings import follow_all

SESSION_KEY = "doger_undo"
# The snackbar offers Undo for 8 seconds; the server allows some slack for a slow phone.
WINDOW = datetime.timedelta(seconds=30)
SNACKBAR_EVENT = "doger:snackbar"


def _iso(value):
    return value.isoformat() if value is not None else None


def _date(value):
    return datetime.date.fromisoformat(value) if value else None


def _datetime(value):
    return datetime.datetime.fromisoformat(value) if value else None


# ---------- snapshots ----------

def _entry_fields(e, trek):
    fields = {"pk": e.pk, "gear_item": e.gear_item_id, "quantity": e.quantity, "worn": e.worn, "consumable": e.consumable}
    if trek:
        fields.update(packed=e.packed, unused=e.unused, frozen_weight_grams=e.frozen_weight_grams)
    return fields


def snapshot_pack_list(pack_list):
    return {
        "kind": "pack_list", "pk": pack_list.pk, "name": pack_list.name, "description": pack_list.description,
        "target_base_weight_grams": pack_list.target_base_weight_grams,
        "share_token": pack_list.share_token, "created_at": _iso(pack_list.created_at),
        "updated_at": _iso(pack_list.updated_at),
        "entries": [_entry_fields(e, trek=False) for e in pack_list.entries.all()],
        "treks": list(pack_list.treks.values_list("pk", flat=True)),
    }


def snapshot_trek(trek):
    return {
        "kind": "trek", "pk": trek.pk, "name": trek.name, "start_date": _iso(trek.start_date),
        "end_date": _iso(trek.end_date), "distance_km": str(trek.distance_km) if trek.distance_km is not None else None,
        "notes": trek.notes, "status": trek.status, "done_at": _iso(trek.done_at),
        "source_pack_list": trek.source_pack_list_id, "share_token": trek.share_token,
        "created_at": _iso(trek.created_at),
        "entries": [_entry_fields(e, trek=True) for e in trek.entries.all()],
    }


def snapshot_entry(container, entry):
    trek = isinstance(container, Trek)
    return {"kind": "trek_entry" if trek else "list_entry", "container": container.pk, **_entry_fields(entry, trek)}


# ---------- restoring ----------

def _restore_entries(user, model, owner_field, container, entries):
    gear = set(user.gear_items.filter(pk__in=[e["gear_item"] for e in entries]).values_list("pk", flat=True))
    taken = set(model.objects.filter(pk__in=[e["pk"] for e in entries]).values_list("pk", flat=True))
    model.objects.bulk_create(
        model(**{owner_field: container}, **{k: v for k, v in e.items() if k != "gear_item"}, gear_item_id=e["gear_item"])
        for e in entries if e["gear_item"] in gear and e["pk"] not in taken  # a Gear Item deleted meanwhile is skipped
    )


def _free_token(model, token):
    return token if token and not model.objects.filter(share_token=token).exists() else None


def restore_pack_list(user, data):
    if PackList.objects.filter(pk=data["pk"]).exists():
        return None
    pack_list = PackList.objects.create(pk=data["pk"], owner=user, name=data["name"], description=data["description"],
                                        target_base_weight_grams=data.get("target_base_weight_grams"),
                                        share_token=_free_token(PackList, data["share_token"]))
    PackList.objects.filter(pk=pack_list.pk).update(created_at=_datetime(data["created_at"]),
                                                    updated_at=_datetime(data["updated_at"]))
    _restore_entries(user, PackListEntry, "pack_list", pack_list, data["entries"])
    user.treks.filter(pk__in=data["treks"], source_pack_list__isnull=True).update(source_pack_list=pack_list)
    return pack_list


def restore_trek(user, data):
    if Trek.objects.filter(pk=data["pk"]).exists():
        return None
    source = user.pack_lists.filter(pk=data["source_pack_list"]).first()
    trek = Trek.objects.create(
        pk=data["pk"], owner=user, name=data["name"], start_date=_date(data["start_date"]),
        end_date=_date(data["end_date"]), distance_km=data["distance_km"], notes=data["notes"], status=data["status"],
        done_at=_datetime(data["done_at"]), source_pack_list=source, share_token=_free_token(Trek, data["share_token"]),
    )
    Trek.objects.filter(pk=trek.pk).update(created_at=_datetime(data["created_at"]))
    _restore_entries(user, TrekEntry, "trek", trek, data["entries"])
    return trek


def restore_entry(user, data):
    trek = data["kind"] == "trek_entry"
    # A Trek marked Done meanwhile is history: its Entries and their frozen weights stay as they are.
    containers = user.treks.filter(status=Trek.Status.PLANNED) if trek else user.pack_lists
    container = containers.filter(pk=data["container"]).first()
    if container is None:
        return None
    fields = {k: v for k, v in data.items() if k not in ("kind", "container", "at", "user")}
    _restore_entries(user, TrekEntry if trek else PackListEntry, "trek" if trek else "pack_list", container, [fields])
    if not trek:  # bulk_create() sends no signal
        follow_all(source_pack_list=container)
    return container


def snapshot_swap(pack_list, entry):
    """Ticket 31: before an Entry's Gear Item is swapped for a lighter one."""
    return {"kind": "swap_entry", "container": pack_list.pk, "pk": entry.pk, "gear_item": entry.gear_item_id}


def _list_entry(user, data):
    return PackListEntry.objects.filter(pk=data["pk"], pack_list_id=data["container"], pack_list__owner=user).first()


def restore_swap(user, data):
    entry = _list_entry(user, data)
    if entry is None or not user.gear_items.filter(pk=data["gear_item"]).exists():
        return None
    entry.gear_item_id = data["gear_item"]
    entry.save(update_fields=["gear_item"])
    return entry.pack_list


def snapshot_gear(items, entries=()):
    """Before a change to many Gear Items; entries as packing.swaps.swap_everywhere() returns them."""
    return {"kind": "gear", "entries": list(entries), "items": [
        {"pk": i.pk, "category": i.category_id, "status": i.status, "labels": [lb.name for lb in i.labels.all()]}
        for i in items]}


def restore_gear(user, data):
    """Back to their Category, status and Labels; what was deleted meanwhile is skipped."""
    items = {i.pk: i for i in user.gear_items.filter(pk__in=[row["pk"] for row in data["items"]])}
    categories = set(user.categories.values_list("pk", flat=True))
    for row in data["items"]:
        item = items.get(row["pk"])
        if item is None:
            continue
        item.status = row["status"]
        if row["category"] in categories:
            item.category_id = row["category"]
        item.save(update_fields=["status", "category", "updated_at"])
        item.labels.set([user.labels.get_or_create(name=name)[0] for name in row["labels"]])
    user.labels.filter(gear_items=None).delete()
    for row in data["entries"]:
        entry = _list_entry(user, row)
        if entry is None:
            restore_entry(user, row)
        elif user.gear_items.filter(pk=row["gear_item"]).exists():
            entry.gear_item_id = row["gear_item"]
            entry.save(update_fields=["gear_item"])
    return user if items else None


RESTORE = {"gear": restore_gear, "pack_list": restore_pack_list, "trek": restore_trek, "list_entry": restore_entry, "trek_entry": restore_entry,
           "swap_entry": restore_swap}


# ---------- the session ----------

@dataclass
class Restored:
    obj: object  # the Pack List or Trek that came back, or the one an Entry came back to; the User, for "gear"
    kind: str  # "deleted" | "entry" | "gear"

    @property
    def name(self):
        return self.obj.name


def remember(request, data):
    """Keep a deletion for Undo; returns its token."""
    now = timezone.now()
    kept = {t: d for t, d in request.session.get(SESSION_KEY, {}).items()
            if now - _datetime(d["at"]) <= WINDOW}
    token = secrets.token_urlsafe(9)
    kept[token] = {**data, "at": now.isoformat(), "user": request.user.pk}
    request.session[SESSION_KEY] = kept
    return token


def undo(request, token):
    """Put a deletion back; returns what came back, or None when it is too late or not this User's."""
    kept = request.session.get(SESSION_KEY, {})
    data = kept.pop(token, None)
    request.session[SESSION_KEY] = kept
    if not data or data["user"] != request.user.pk or timezone.now() - _datetime(data["at"]) > WINDOW:
        return None
    with transaction.atomic():
        obj = RESTORE[data["kind"]](request.user, data)
    if obj is None:
        return None
    kind = data["kind"]
    return Restored(obj, kind if kind == "gear" else "entry" if kind.endswith("entry") else "deleted")


# ---------- telling the User ----------

def undo_url(token):
    from django.urls import reverse
    return reverse("packing:undo", args=[token])


def snackbar(request, text, token=None):
    """A snackbar after a redirect, with Undo when a token is given."""
    messages.success(request, text, extra_tags=f"undo={undo_url(token)}" if token else "")


def hx_snackbar(response, text, token=None, also=None):
    """A snackbar for an htmx response, which swaps only part of the page; also: other events to send with it."""
    event = {"text": text, "undo": undo_url(token) if token else ""}
    response["HX-Trigger"] = json.dumps({SNACKBAR_EVENT: event, **(also or {})})
    return response
