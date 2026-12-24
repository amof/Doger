"""A User's whole Doger in one file: export it to keep a copy or move to another Doger, import it back.

The file is a ZIP holding doger.json (Categories, Gear Items with their Labels, Pack Lists, Treks and their
Entries) and the Gear Items' photos under images/. Importing adds what the User does not have yet and leaves
everything else as it is, so importing the same file twice changes nothing:

- a Category or Label with the same name is reused;
- a Gear Item with the same name and brand is kept as it is, and the file's Entries point to it;
- a Pack List with the same name, or a Trek with the same name and start date, is left out.

"The same" is said of what the User had before: two of a name in the file are both added.

An imported file is untrusted: sizes are capped before reading, every value is checked as a form would, and
photos go through the same checks as an upload. Share Links are not carried over.
"""

import datetime
import json
import tempfile
import zipfile
import zlib
from dataclasses import dataclass

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _
from django.utils.translation import ngettext

from doger import version
from doger.names import folded
from gear.categories import Categories
from gear.images import process_upload
from gear.storage import StorageFull, check_room, limit as storage_limit, used as storage_used
from gear.models import GearItem, Label, fallback_category_name, normalise_label
from packing.contents import fill, same_contents
from packing.models import MAX_QUANTITY, PackList, PackListEntry, Trek, TrekEntry

FORMAT = "doger-archive"
VERSION = 1
DATA = "doger.json"
MAX_DATA_BYTES = 20_000_000


def max_bytes(user):
    """How large an archive this User may import: all the photos they may have, and the data. None: no limit."""
    photos = storage_limit(user)
    return None if photos is None else photos + MAX_DATA_BYTES


class ArchiveError(Exception):
    """The file cannot be imported; the message says why, in words for the User."""


# ---------- export ----------

def _iso(value):
    return value.isoformat() if value is not None else None


def _entry(e, trek):
    data = {"gear_item": e.gear_item_id, "quantity": e.quantity, "worn": e.worn, "consumable": e.consumable}
    if trek:
        data.update(packed=e.packed, unused=e.unused, frozen_weight_grams=e.frozen_weight_grams)
    return data


def export(user):
    """A ZIP file with everything the User has in Doger, open at its start; it is deleted when closed.

    On disk, not in memory: photos make it hundreds of megabytes, for a server that may have one or two gigabytes.
    """
    out = tempfile.TemporaryFile()  # noqa: SIM115 - whoever sends it closes it
    try:
        _write(user, out)
        out.seek(0)
    except BaseException:
        out.close()
        raise
    return out


def _write(user, out):
    items = list(user.gear_items.select_related("category").prefetch_related("labels").order_by("pk"))
    data = {
        "format": FORMAT, "version": VERSION, "exported_at": timezone.now().isoformat(),
        "doger_version": version.label(),
        "preferences": {"units": user.units, "currency": user.currency, "language": user.language},
        "categories": [{"name": c.name, "position": c.position} for c in user.categories.order_by("position", "pk")],
        "gear_items": [],
        "pack_lists": [
            {"name": p.name, "description": p.description, "created_at": _iso(p.created_at),
             "target_base_weight_grams": p.target_base_weight_grams,
             "entries": [_entry(e, trek=False) for e in p.entries.all()]}
            for p in user.pack_lists.prefetch_related("entries").order_by("pk")
        ],
        "treks": [
            {"name": t.name, "start_date": _iso(t.start_date), "end_date": _iso(t.end_date),
             "distance_km": str(t.distance_km) if t.distance_km is not None else None, "notes": t.notes,
             "status": t.status, "done_at": _iso(t.done_at), "created_at": _iso(t.created_at),
             "source_pack_list": t.source_pack_list.name if t.source_pack_list else None,
             "entries": [_entry(e, trek=True) for e in t.entries.all()]}
            for t in user.treks.select_related("source_pack_list").prefetch_related("entries").order_by("pk")
        ],
    }
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for item in items:
            image = None
            if item.image:
                try:
                    with item.image.open("rb") as f:
                        content = f.read()
                except OSError:  # the file went missing on disk: export the rest
                    content = None
                if content:
                    image = f"images/{item.pk}.webp"
                    zf.writestr(image, content, compress_type=zipfile.ZIP_STORED)  # WebP is compressed already
            data["gear_items"].append({
                "id": item.pk, "name": item.name, "status": item.status, "brand": item.brand,
                "category": item.category.name, "weight_grams": item.weight_grams,
                "quantity_owned": item.quantity_owned, "price": str(item.price) if item.price is not None else None,
                "purchase_date": _iso(item.purchase_date), "product_url": item.product_url, "notes": item.notes,
                "labels": sorted(label.name for label in item.labels.all()), "image": image,
                "created_at": _iso(item.created_at), "replaces": item.replaces_id,
            })
        zf.writestr(DATA, json.dumps(data, ensure_ascii=False, indent=1))


def filename(today=None):
    return f"doger-{(today or timezone.localdate()).isoformat()}.zip"


# ---------- import ----------

@dataclass
class Imported:
    gear_items: int = 0
    pack_lists: int = 0
    treks: int = 0
    kept: int = 0  # already there, left as they were

    def __str__(self):
        text = _("Imported %(gear_items)s, %(pack_lists)s and %(treks)s.") % {
            "gear_items": ngettext("%(count)s Gear Item", "%(count)s Gear Items", self.gear_items) % {"count": self.gear_items},
            "pack_lists": ngettext("%(count)s Pack List", "%(count)s Pack Lists", self.pack_lists) % {"count": self.pack_lists},
            "treks": ngettext("%(count)s Trek", "%(count)s Treks", self.treks) % {"count": self.treks},
        }
        if self.kept:
            text += " " + _("%(count)s already there were left as they were.") % {"count": self.kept}
        return text


def _read(upload):
    try:
        zf = zipfile.ZipFile(upload)
        info = zf.getinfo(DATA)
        if info.file_size > MAX_DATA_BYTES:
            raise ArchiveError(_("This archive's data is too large."))
        with zf.open(info) as f:
            raw = f.read(MAX_DATA_BYTES + 1)
    except (zipfile.BadZipFile, KeyError, RuntimeError, NotImplementedError, EOFError, OSError, zlib.error) as exc:
        raise ArchiveError(_("This is not a Doger archive: use a file made by “Download all my data”.")) from exc
    if len(raw) > MAX_DATA_BYTES:
        raise ArchiveError(_("This archive's data is too large."))
    try:
        data = json.loads(raw)
    except (ValueError, RecursionError) as exc:
        raise ArchiveError(_("This archive's data is damaged.")) from exc
    if not isinstance(data, dict) or data.get("format") != FORMAT:
        raise ArchiveError(_("This is not a Doger archive: use a file made by “Download all my data”."))
    if not isinstance(data.get("version"), int) or data["version"] > VERSION:
        raise ArchiveError(_("This archive was made by a newer Doger; update this one first."))
    return zf, data


def _damaged(detail, what=""):
    """The detail, for whoever looks into the file, stays in the archive's own terms."""
    if what:
        return _("%(what)s: the archive's data is damaged (%(detail)s).") % {"what": what, "detail": detail}
    return _("This archive's data is damaged (%(detail)s).") % {"detail": detail}


def _list(data, key):
    value = data.get(key, [])
    if not isinstance(value, list) or not all(isinstance(v, dict) for v in value):
        raise ArchiveError(_damaged(key))
    return value


def _text(row, key, default=""):
    value = row.get(key, default)
    if value is None:
        return default
    if not isinstance(value, str):
        raise ArchiveError(_damaged(f"{key} is not text"))
    return value.strip()


def _date(row, key):
    """A date stays text for the model's own check: Django's date parser fails on anything else."""
    value = row.get(key)
    if value is not None and not isinstance(value, str):
        raise ArchiveError(_damaged(f"{key} is not a date"))
    return value


def _check(obj, what, exclude=()):
    """Run the model's own checks, as a form would."""
    try:
        obj.full_clean(exclude=list(exclude), validate_unique=False)
    except ValidationError as exc:
        problems = "; ".join(f"{field}: {' '.join(msgs)}" for field, msgs in exc.message_dict.items())
        raise ArchiveError(f"{what}: {problems}") from exc
    return obj


def _checked(obj, what, exclude=()):
    _check(obj, what, exclude).save()
    return obj


def _moment(text):
    try:
        moment = datetime.datetime.fromisoformat(text) if isinstance(text, str) else None
    except ValueError:
        return None
    if moment is not None and timezone.is_naive(moment):
        moment = timezone.make_aware(moment)
    return moment


def _quantity(value):
    if isinstance(value, bool) or not isinstance(value, int):
        raise ArchiveError(_damaged("a quantity is not a whole number"))
    return min(max(value, 1), MAX_QUANTITY)


def _image(zf, name, what):
    if name is None:
        return None
    if not isinstance(name, str):
        raise ArchiveError(_("%(what)s: the photo is damaged.") % {"what": what})
    try:
        info = zf.getinfo(name)
        if info.file_size > settings.GEAR_IMAGE_MAX_BYTES:
            raise ArchiveError(_("%(what)s: the photo is too large.") % {"what": what})
        with zf.open(info) as f:
            raw = f.read(settings.GEAR_IMAGE_MAX_BYTES + 1)
    except (KeyError, zipfile.BadZipFile, RuntimeError, NotImplementedError, EOFError, OSError, zlib.error) as exc:
        raise ArchiveError(_("%(what)s: the photo is missing or damaged.") % {"what": what}) from exc
    try:
        return process_upload(ContentFile(raw, name="image"))
    except ValidationError as exc:
        raise ArchiveError(f"{what}: {' '.join(exc.messages)}") from exc


def import_(user, upload):
    """Add what the archive has and the User does not; returns the counts. Nothing changes on an error.

    Photos are checked, resized and saved before the transaction, which then only writes rows: with SQLite
    a transaction holds the only write lock from its first line, and other Users' writes wait for it.
    """
    zf, data = _read(upload)
    storage = GearItem.image.field.storage
    photos, used = {}, set()  # the position of a Gear Item in the archive → its photo, saved already
    try:
        with zf:
            _save_photos(user, zf, data, photos)
        with transaction.atomic():
            result = _import(user, data, photos, used)
    except BaseException:
        used.clear()  # the database rolled back: every photo file must go
        raise
    finally:
        for name in set(photos.values()) - used:  # and those of Gear Items left as they were
            storage.delete(name)
    return result


def _gear_rows(data):
    for row in _list(data, "gear_items"):
        name, brand = _text(row, "name"), _text(row, "brand")
        yield row, name, brand, _("Gear Item “%(name)s”") % {"name": name[:60]}


def _gear_key(name, brand):
    return folded(name), folded(brand)


def _by_name(objects, key):
    """The User's objects by key: names are compared in Python, not by SQLite (see doger.names.folded)."""
    found = {}
    for obj in objects:
        found.setdefault(key(obj), obj)
    return found


def _save_photos(user, zf, data, photos):
    """Store the photos of the Gear Items the import will likely add; _import uses those it adds."""
    field = GearItem.image.field
    existing = _by_name(user.gear_items.order_by("name"), lambda i: _gear_key(i.name, i.brand))
    taken = storage_used(user)
    for position, (row, name, brand, what) in enumerate(_gear_rows(data)):
        if name and _gear_key(name, brand) in existing:
            continue
        if image := _image(zf, row.get("image"), what):
            try:
                check_room(user, image.size, already_used=taken)
            except StorageFull as exc:
                raise ArchiveError(" ".join(exc.messages)) from exc
            taken += image.size
            path = field.generate_filename(GearItem(owner=user), image.name)
            photos[position] = field.storage.save(path, image, max_length=field.max_length)


def _import(user, data, photos, used):
    result = Imported()
    categories = Categories(user)
    gear_items = _by_name(user.gear_items.order_by("name"), lambda i: _gear_key(i.name, i.brand))
    pack_lists = _by_name(user.pack_lists.all(), lambda p: folded(p.name))
    lists_before = set(pack_lists)  # those added below join pack_lists, for the Treks that name them
    treks = {(folded(t.name), t.start_date) for t in user.treks.all()}
    for row in _list(data, "categories"):
        name = _text(row, "name")
        if name:
            categories.find_or_add(name)

    gear = {}  # the archive's Gear Item ids → this User's Gear Items
    replaces = {}  # Gear Items added here → the archive id of the Gear Item they replace
    for position, (row, name, brand, what) in enumerate(_gear_rows(data)):
        if not isinstance(row.get("id"), int) or isinstance(row.get("id"), bool):
            raise ArchiveError(_damaged("id", what))
        existing = gear_items.get(_gear_key(name, brand)) if name else None
        if existing:
            gear[row["id"]] = existing
            result.kept += 1
            continue
        # Up to Doger 0.3 a Gear Item had a model apart, which is now the first line of its notes.
        notes = "\n".join(text for text in (_text(row, "model"), _text(row, "notes")) if text)
        item = GearItem(
            owner=user, name=name, brand=brand,
            status=_text(row, "status", GearItem.Status.OWNED),
            category=categories.find_or_add(_text(row, "category") or fallback_category_name()),
            weight_grams=row.get("weight_grams", 0), quantity_owned=row.get("quantity_owned", 1),
            price=row.get("price"), purchase_date=_date(row, "purchase_date"),
            product_url=_text(row, "product_url"), notes=notes,
        )
        if photo := photos.get(position):
            item.image = photo
            used.add(photo)
        item = _checked(item, what, exclude=["image"])
        labels = row.get("labels", [])
        if not isinstance(labels, list) or not all(isinstance(n, str) for n in labels):
            raise ArchiveError(_damaged("labels", what))
        names = dict.fromkeys(n for n in (normalise_label(t) for t in labels) if n)
        item.labels.set([Label.objects.get_or_create(owner=user, name=n)[0] for n in names])
        if created_at := _moment(row.get("created_at")):
            GearItem.objects.filter(pk=item.pk).update(created_at=created_at)
        gear[row["id"]] = item
        replaces[item] = row.get("replaces")
        result.gear_items += 1
    for item, ref in replaces.items():
        # Optional: a link to a Gear Item the archive does not have is left empty rather than refused.
        target = gear.get(ref) if isinstance(ref, int) and not isinstance(ref, bool) else None
        if target is not None and target != item:
            item.replaces = target
            item.save(update_fields=["replaces"])

    def entries(rows, what, model, **parent):
        if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
            raise ArchiveError(_damaged("entries", what))
        found = []
        for row in rows:
            ref = row.get("gear_item")
            if isinstance(ref, bool) or not isinstance(ref, int):
                raise ArchiveError(_damaged("gear_item", what))
            item = gear.get(ref)
            if item is None:
                raise ArchiveError(_("%(what)s: an Entry points to a Gear Item the archive does not have.") % {"what": what})
            fields = {"quantity": _quantity(row.get("quantity", 1)), "worn": row.get("worn", False),
                      "consumable": row.get("consumable", False)}
            if model is TrekEntry:
                fields.update(packed=row.get("packed", False), unused=row.get("unused", False),
                              frozen_weight_grams=row.get("frozen_weight_grams"))
            found.append(_check(model(gear_item=item, **parent, **fields), what))
        return found

    for row in _list(data, "pack_lists"):
        name = _text(row, "name")
        what = _("Pack List “%(name)s”") % {"name": name[:60]}
        if name and folded(name) in lists_before:
            result.kept += 1
            continue
        pack_list = _checked(PackList(owner=user, name=name, description=_text(row, "description"),
                                      target_base_weight_grams=row.get("target_base_weight_grams")), what)
        fill(pack_list, entries(row.get("entries", []), what, PackListEntry, pack_list=pack_list))
        pack_lists.setdefault(folded(name), pack_list)
        if created_at := _moment(row.get("created_at")):
            PackList.objects.filter(pk=pack_list.pk).update(created_at=created_at, updated_at=created_at)
        result.pack_lists += 1

    for row in _list(data, "treks"):
        name = _text(row, "name")
        what = _("Trek “%(name)s”") % {"name": name[:60]}
        trek = Trek(owner=user, name=name, start_date=_date(row, "start_date"), end_date=_date(row, "end_date"),
                    distance_km=row.get("distance_km"), notes=_text(row, "notes"),
                    status=_text(row, "status", Trek.Status.PLANNED), done_at=None)
        try:
            trek.clean_fields(exclude=["owner", "source_pack_list", "done_at", "created_at", "share_token"])
        except ValidationError:
            pass  # reported with every problem by _checked below
        else:
            if (folded(name), trek.start_date) in treks:
                result.kept += 1
                continue
        source = _text(row, "source_pack_list")
        trek.source_pack_list = pack_lists.get(folded(source)) if source else None
        trek.done_at = _moment(row.get("done_at")) if trek.status == Trek.Status.DONE else None
        trek = _checked(trek, what)
        fill(trek, entries(row.get("entries", []), what, TrekEntry, trek=trek))
        if trek.follows_list and not same_contents(trek):
            # A Planned Trek shows its Pack List as it is. This one held something else, in an older Doger or
            # with another list of that name: without a list it keeps it, and the User can put it in one.
            trek.source_pack_list = None
            trek.save(update_fields=["source_pack_list"])
        if created_at := _moment(row.get("created_at")):
            Trek.objects.filter(pk=trek.pk).update(created_at=created_at)
        result.treks += 1
    return result
