"""Download all my data, and import it back: here or into another Doger."""

import datetime
import gc
import re
import io
import json
import os
import tracemalloc
import zipfile
from decimal import Decimal

import pytest
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.utils import timezone
from PIL import Image

from accounts import archive
from gear.images import process_upload
from gear.models import GearItem, Label
from gear.tests.test_images import DAMAGED_PNG
from packing import contents
from packing.models import Trek

pytestmark = pytest.mark.django_db
D = datetime.date


def webp(colour="red"):
    buf = io.BytesIO()
    Image.new("RGB", (40, 30), colour).save(buf, "WEBP")
    return buf.getvalue()


@pytest.fixture
def everything(hiker, make_item, media):
    hiker.categories.create(name="Climbing", position=20)
    tent = make_item("X-Mid 1", brand="Durston", weight_grams=794, price=Decimal("260.00"),
                     purchase_date=D(2024, 5, 1), product_url="https://durstongear.com/x-mid", notes="Seam sealed")
    tent.image.save("image.webp", SimpleUploadedFile("t.webp", webp()))
    tent.labels.set([Label.objects.create(owner=hiker, name="winter")])
    jacket = make_item("Houdini", "Clothing", weight_grams=102, quantity_owned=2)
    harness = make_item("Harness", "Climbing", status=GearItem.Status.WISHLIST, weight_grams=300, replaces=jacket)
    summer = hiker.pack_lists.create(name="Summer", description="Light and fast", target_base_weight_grams=4500)
    summer.entries.create(gear_item=tent)
    summer.entries.create(gear_item=jacket, worn=True, quantity=2)
    done = Trek.objects.create(owner=hiker, name="Eychauda", start_date=D(2026, 7, 12), end_date=D(2026, 7, 14),
                               distance_km=Decimal("31.5"), notes="Bring cash", status=Trek.Status.DONE,
                               done_at=timezone.now(), source_pack_list=summer)
    done.entries.create(gear_item=tent, packed=True, frozen_weight_grams=800)
    done.entries.create(gear_item=jacket, unused=True, frozen_weight_grams=102)
    planned = Trek.objects.create(owner=hiker, name="Ecrins", start_date=D(2027, 7, 1), end_date=D(2027, 7, 3))
    planned.entries.create(gear_item=harness)
    return hiker


def as_file(content, name="doger.zip"):
    return SimpleUploadedFile(name, content, "application/zip")


def exported(user):
    with archive.export(user) as f:
        return f.read()


def zip_with(data, extra=()):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as zf:
        zf.writestr(archive.DATA, data if isinstance(data, (str, bytes)) else json.dumps(data))
        for name, content in extra:
            zf.writestr(name, content)
    return out.getvalue()


def snapshot(user):
    """What a User has, without ids or dates the import is free to change."""
    return {
        "categories": sorted(user.categories.values_list("name", flat=True)),
        "gear": sorted(
            (i.name, i.brand, i.status, i.category.name, i.weight_grams, i.quantity_owned, i.price,
             i.purchase_date, i.product_url, i.notes, bool(i.image), tuple(i.labels.values_list("name", flat=True)),
             i.replaces.name if i.replaces else None)
            for i in user.gear_items.all()
        ),
        "pack_lists": sorted(
            (p.name, p.description, p.target_base_weight_grams, tuple((e.gear_item.name, e.quantity, e.worn, e.consumable) for e in p.entries.all()))
            for p in user.pack_lists.all()
        ),
        "treks": sorted(
            (t.name, t.start_date, t.end_date, t.distance_km, t.notes, t.status, t.done_at is not None,
             t.source_pack_list.name if t.source_pack_list else None,
             tuple((e.gear_item.name, e.quantity, e.packed, e.unused, e.frozen_weight_grams) for e in t.entries.all()))
            for t in user.treks.all()
        ),
    }


def test_everything_moves_to_another_user_photos_included(everything, other):
    result = archive.import_(other, as_file(exported(everything)))

    assert (result.gear_items, result.pack_lists, result.treks, result.kept) == (3, 1, 2, 0)
    assert snapshot(other) == snapshot(everything)
    with Image.open(other.gear_items.get(name="X-Mid 1").image.path) as img:
        assert img.size == (40, 30)
    assert other.treks.get(name="Eychauda").created_at == everything.treks.get(name="Eychauda").created_at


def test_the_download_takes_little_memory_however_many_photos(signed_in, hiker, media, make_item):
    # It held the whole file, and a User may have 500 MB of photos.
    for n in range(12):
        make_item(f"Item {n}").image.save("image.webp", ContentFile(os.urandom(1_000_000)))
    signed_in.get("/auth/me/")  # the first request loads much of Django
    gc.collect()
    tracemalloc.start()
    try:
        response = signed_in.get("/auth/me/export/")
        size = sum(len(chunk) for chunk in response)
        _now, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()

    assert size > 12_000_000 and response["Content-Length"] == str(size)
    assert peak < 5_000_000


def test_importing_into_the_same_user_changes_nothing(everything):
    before = snapshot(everything)

    result = archive.import_(everything, as_file(exported(everything)))

    assert (result.gear_items, result.pack_lists, result.treks, result.kept) == (0, 0, 0, 6)
    assert snapshot(everything) == before
    assert "already there were left as they were" in str(result)


def test_the_model_an_older_doger_exported_is_kept_in_the_notes(hiker, media):
    gear = [{"id": 1, "name": "X-Mid 1", "model": "2023", "notes": "Seam sealed"}, {"id": 2, "name": "Tarp", "model": "Solo"},
            {"id": 3, "name": "Stake", "model": None, "notes": "Alu"}]

    archive.import_(hiker, as_file(zip_with({**GOOD, "gear_items": gear})))

    assert dict(hiker.gear_items.values_list("name", "notes")) == {"X-Mid 1": "2023\nSeam sealed", "Tarp": "Solo", "Stake": "Alu"}


def test_replaces_points_to_the_imported_gear_item(everything, other):
    archive.import_(other, as_file(exported(everything)))

    assert other.gear_items.get(name="Harness").replaces == other.gear_items.get(name="Houdini")


def test_a_gear_item_already_there_keeps_what_it_replaces(everything, other, make_item):
    make_item("Harness", "Misc", owner=other)

    archive.import_(other, as_file(exported(everything)))

    assert other.gear_items.get(name="Harness").replaces is None


def test_replaces_pointing_outside_the_archive_is_left_empty(hiker, media):
    data = {"format": archive.FORMAT, "version": 1, "gear_items": [
        {"id": 1, "name": "Quilt", "category": "Sleep System", "weight_grams": 500, "replaces": 99},
        {"id": 2, "name": "Tarp", "category": "Shelter", "weight_grams": 300, "replaces": "x"},
    ]}

    archive.import_(hiker, as_file(zip_with(data)))

    assert list(hiker.gear_items.values_list("replaces", flat=True)) == [None, None]


def test_share_links_are_not_carried_over(everything, other):
    everything.pack_lists.get().share()

    archive.import_(other, as_file(exported(everything)))

    assert other.pack_lists.get().share_token in (None, "")


def test_download_and_import_from_the_profile(signed_in, everything, other, client):
    response = signed_in.get("/auth/me/export/")
    assert response["Content-Type"] == "application/zip"
    assert 'attachment; filename="doger-' in response["Content-Disposition"]
    assert "Download all my data" in signed_in.get("/auth/me/").content.decode()

    client.force_login(other)
    page = client.post("/auth/me/import/", {"archive": as_file(b"".join(response))}, follow=True).content.decode()

    assert "Imported 3 Gear Items, 1 Pack List and 2 Treks." in page
    assert other.gear_items.count() == 3


def test_only_your_own_data_is_downloaded(signed_in, everything, other, make_item):
    make_item("Their tent", owner=other)

    data = json.loads(zipfile.ZipFile(io.BytesIO(b"".join(signed_in.get("/auth/me/export/")))).read(archive.DATA))

    assert "Their tent" not in [i["name"] for i in data["gear_items"]]


GOOD = {"format": archive.FORMAT, "version": 1, "gear_items": [
    {"id": 1, "name": "Tent", "category": "Shelter", "weight_grams": 800}]}


@pytest.mark.parametrize("content, message", [
    (b"not a zip", "not a Doger archive"),
    (zip_with({"format": "something else"}), "not a Doger archive"),
    (zip_with({**GOOD, "version": 99}), "newer Doger"),
    (zip_with("{not json"), "damaged"),
    # Too deep for the parser on some platforms, parsed but refused on others: damaged either way.
    (zip_with('{"format": "doger-archive", "version": 1, "gear_items": ' + "[" * 100_000 + "]" * 100_000 + "}"),
     "damaged"),
    (zip_with({**GOOD, "gear_items": "nope"}), "damaged (gear_items)"),
    (zip_with({**GOOD, "gear_items": [{"id": 1, "name": "Tent", "weight_grams": "heavy"}]}), "Gear Item “Tent”: weight_grams"),
    (zip_with({**GOOD, "pack_lists": [{"name": "Summer", "target_base_weight_grams": -5}]}),
     "Pack List “Summer”: target_base_weight_grams"),
    (zip_with({**GOOD, "gear_items": [{"id": 1, "name": "Tent", "weight_grams": -5}]}), "Gear Item “Tent”: weight_grams"),
    (zip_with({**GOOD, "gear_items": [{"id": 1, "name": "Tent", "status": "stolen"}]}), "Gear Item “Tent”: status"),
    (zip_with({**GOOD, "gear_items": [{"id": 1, "name": "Tent", "price": "1e99"}]}), "Gear Item “Tent”: price"),
    (zip_with({**GOOD, "gear_items": [{"id": 1, "name": ""}]}), "name"),
    (zip_with({**GOOD, "gear_items": [{"id": "x", "name": "Tent"}]}), "damaged (id)"),
    (zip_with({**GOOD, "gear_items": [{"id": 1, "name": "Tent", "image": "images/1.webp"}]}), "photo is missing"),
    (zip_with({**GOOD, "gear_items": [{"id": 1, "name": "Tent", "image": "images/1.webp"}]},
              [("images/1.webp", b"<svg onload=alert(1)>")]), "not an image"),
    (zip_with({**GOOD, "gear_items": [{"id": 1, "name": "Tent", "image": "images/1.webp"}]},
              [("images/1.webp", DAMAGED_PNG)]), "not an image"),
    (zip_with({**GOOD, "pack_lists": [{"name": "Summer", "entries": [{"gear_item": 2}]}]}), "Gear Item the archive does not have"),
    (zip_with({**GOOD, "pack_lists": [{"name": "Summer", "entries": [{"gear_item": 1, "worn": True, "consumable": True}]}]}),
     "Pack List “Summer”"),
    (zip_with({**GOOD, "treks": [{"name": "Trip", "start_date": "2026-07-14", "end_date": "2026-07-12"}]}), "Trek “Trip”"),
    (zip_with({**GOOD, "treks": [{"name": "Trip", "start_date": "someday", "end_date": "2026-07-12"}]}), "start_date"),
    # Values of the wrong type, which once got past the checks and answered 500.
    *[(zip_with({**GOOD, "pack_lists": [{"name": "Summer", "entries": [{"gear_item": ref}]}]}),
       "Pack List “Summer”: the archive's data is damaged (gear_item)") for ref in ([1], {"id": 1}, True, 1.0)],
    *[(zip_with({**GOOD, "gear_items": [{"id": 1, "name": "Tent", "purchase_date": date}]}),
       "damaged (purchase_date is not a date)") for date in (20240501, [2024], {"y": 2024}, True)],
    *[(zip_with({**GOOD, "treks": [{"name": "Trip", "start_date": "2026-07-12", "end_date": "2026-07-14", key: date}]}),
       f"damaged ({key} is not a date)") for key in ("start_date", "end_date") for date in (20260712, [2026])],
])
def test_a_damaged_or_hostile_archive_imports_nothing(hiker, media, content, message):
    with pytest.raises(archive.ArchiveError, match=re.escape(message)):
        archive.import_(hiker, as_file(content))

    assert not hiker.gear_items.exists() and not hiker.pack_lists.exists() and not hiker.treks.exists()


def test_photos_saved_before_an_error_are_removed(hiker, media):
    data = {**GOOD, "gear_items": [{"id": 1, "name": "Tent", "image": "images/1.webp"}],
            "pack_lists": [{"name": "Summer", "entries": [{"gear_item": 9}]}]}

    with pytest.raises(archive.ArchiveError):
        archive.import_(hiker, as_file(zip_with(data, [("images/1.webp", webp())])))

    assert not [p for p in media.rglob("*") if p.is_file()]


@pytest.mark.django_db(transaction=True)
def test_photos_are_processed_before_the_transaction(hiker, media, monkeypatch):
    # With SQLite a transaction holds the only write lock from its first line: decoding photos inside it
    # made other Users' writes wait, then fail with "database is locked".
    def outside_a_transaction(uploaded):
        assert not connection.in_atomic_block, "a photo was processed inside the import's transaction"
        return process_upload(uploaded)

    monkeypatch.setattr(archive, "process_upload", outside_a_transaction)
    data = {**GOOD, "gear_items": [{"id": 1, "name": "Tent", "image": "images/1.webp"}]}

    archive.import_(hiker, as_file(zip_with(data, [("images/1.webp", webp())])))

    assert hiker.gear_items.get(name="Tent").image


def test_photos_of_gear_items_left_as_they_were_are_not_kept(hiker, media, make_item):
    make_item("Tent", "Shelter")
    data = {**GOOD, "gear_items": [
        {"id": 1, "name": "Tent", "image": "images/1.webp"},  # the User has it already
        {"id": 2, "name": "Quilt", "image": "images/2.webp"},
        {"id": 3, "name": "quilt", "image": "images/3.webp"},  # two of a name in the archive are two Gear Items
    ]}
    photos = [(f"images/{i}.webp", webp(colour)) for i, colour in ((1, "red"), (2, "green"), (3, "blue"))]

    result = archive.import_(hiker, as_file(zip_with(data, photos)))

    assert (result.gear_items, result.kept) == (2, 1)
    on_disk = sorted(p.relative_to(media).as_posix() for p in media.rglob("*") if p.is_file())
    assert on_disk == sorted(hiker.gear_items.get(name=name).image.name for name in ("Quilt", "quilt"))


def test_data_larger_than_allowed_is_refused_before_it_is_parsed(hiker, monkeypatch):
    monkeypatch.setattr(archive, "MAX_DATA_BYTES", 1000)

    with pytest.raises(archive.ArchiveError, match="too large"):
        archive.import_(hiker, as_file(zip_with({**GOOD, "padding": "x" * 5000})))


def test_errors_are_shown_on_the_profile(signed_in, hiker):
    page = signed_in.post("/auth/me/import/", {"archive": as_file(b"nope")}, follow=True).content.decode()

    assert "Nothing was imported. This is not a Doger archive" in page


def send(client, url, megabytes):
    """Announce an upload this large, and send nothing: the answer tells whether Doger would have read it."""
    return client.post(url, **{"CONTENT_LENGTH": str(megabytes * 1_000_000), "wsgi.input": io.BytesIO()})


def test_only_the_import_accepts_a_large_upload(signed_in):
    assert send(signed_in, "/gear/new/", 50).status_code == 413
    assert send(signed_in, "/auth/me/import/", 50).status_code == 302


def test_who_is_signed_out_sends_no_more_than_a_user(client):
    assert send(client, "/auth/login/", 50).status_code == 413
    assert send(client, "/auth/me/import/", 530).status_code == 413
    assert send(client, "/auth/me/import/", 50).url == "/auth/login/?next=/auth/me/import/"


def test_an_archive_with_all_the_photos_a_user_may_have_can_be_imported(signed_in, hiker, instance_is_set_up):
    # It stopped at 200 MB, however much their photos could take: what they downloaded could not come back.
    def answer(megabytes):
        return send(signed_in, "/auth/me/import/", megabytes)

    assert answer(510).status_code == 302
    assert "up to 520 MB" in answer(530).content.decode()

    instance_is_set_up.storage_limit_mb = 2000
    instance_is_set_up.save()
    assert answer(2010).status_code == 302

    hiker.is_superuser = True  # the Local Admin, whose photos have no limit
    hiker.save()
    assert answer(9000).status_code == 302


def test_names_differing_in_the_case_of_accented_letters_are_the_same(hiker, media, make_item):
    # SQLite folds the case of ASCII letters only: each of these was added a second time.
    hiker.categories.create(name="Équipement", position=50)
    make_item("Réchaud", "Équipement", brand="Évasion")
    hiker.pack_lists.create(name="Été")
    hiker.treks.create(name="Écrins", start_date=D(2026, 7, 1), end_date=D(2026, 7, 3))
    data = {**GOOD, "categories": [{"name": "équipement"}],
            "gear_items": [{"id": 1, "name": "réchaud", "brand": "évasion", "category": "équipement"},
                           {"id": 2, "name": "Tarp", "category": "ÉQUIPEMENT"}],
            "pack_lists": [{"name": "été", "entries": [{"gear_item": 1}]}],
            "treks": [{"name": "écrins", "start_date": "2026-07-01", "end_date": "2026-07-03"},
                      {"name": "Queyras", "start_date": "2026-08-01", "end_date": "2026-08-02", "source_pack_list": "ÉTÉ"}]}

    result = archive.import_(hiker, as_file(zip_with(data)))

    assert (result.gear_items, result.pack_lists, result.treks, result.kept) == (1, 0, 1, 3)
    assert hiker.categories.filter(name__in=["équipement", "ÉQUIPEMENT"]).count() == 0
    assert hiker.gear_items.get(name="Tarp").category.name == "Équipement"
    assert hiker.treks.get(name="Queyras").source_pack_list.name == "Été"


def test_what_has_the_same_name_in_one_archive_is_all_moved(hiker, other, media, make_item):
    """Two dry bags of a brand, two lists or two outings of a day: the second one was taken for the first."""
    small, large = (make_item("Dry bag", "Pack", brand="Exped", weight_grams=grams) for grams in (30, 60))
    for item in (small, large):
        hiker.pack_lists.create(name="Summer").entries.create(gear_item=item)
        trek = hiker.treks.create(name="Loop", start_date=D(2026, 7, 1), end_date=D(2026, 7, 1), status="done")
        trek.entries.create(gear_item=item, frozen_weight_grams=item.weight_grams)
    content = exported(hiker)

    result = archive.import_(other, as_file(content))

    assert (result.gear_items, result.pack_lists, result.treks, result.kept) == (2, 2, 2, 0)
    for held in (other.pack_lists, other.treks):
        assert sorted(e.gear_item.weight_grams for x in held.all() for e in x.entries.all()) == [30, 60]
    again = archive.import_(other, as_file(content))
    assert (again.gear_items, again.pack_lists, again.treks, again.kept) == (0, 0, 0, 6)


# ---------- Planned Treks, which show their Pack List as it is ----------

@pytest.fixture
def ahead(everything):
    """A Trek of "Summer" that has not left yet, half packed."""
    start = timezone.localdate() + datetime.timedelta(days=30)
    trek = Trek.objects.create(owner=everything, name="Queyras", start_date=start, end_date=start,
                               source_pack_list=everything.pack_lists.get(name="Summer"))
    trek.entries.create(gear_item=everything.gear_items.get(name="X-Mid 1"), packed=True)
    trek.entries.create(gear_item=everything.gear_items.get(name="Houdini"), worn=True, quantity=2)
    return trek


def held(trek):
    return sorted((e.gear_item.name, e.quantity, e.worn, e.packed) for e in trek.entries.all())


def test_a_planned_trek_still_follows_its_list_after_a_move(everything, ahead, other):
    archive.import_(other, as_file(exported(everything)))

    trek = other.treks.get(name="Queyras")
    summer = other.pack_lists.get(name="Summer")
    assert trek.source_pack_list == summer
    assert held(trek) == held(ahead) == [("Houdini", 2, True, False), ("X-Mid 1", 1, False, True)]
    contents.remove(summer.entries.get(gear_item__name="Houdini"))
    assert held(trek) == [("X-Mid 1", 1, False, True)]


def test_a_planned_trek_changed_apart_in_an_older_doger_keeps_its_contents(everything, ahead, other):
    """Those were copies of their Pack List, free to change: following it would throw the changes away."""
    ahead.entries.filter(gear_item__name="Houdini").update(quantity=1)

    archive.import_(other, as_file(exported(everything)))

    trek = other.treks.get(name="Queyras")
    assert trek.source_pack_list is None
    assert held(trek) == [("Houdini", 1, True, False), ("X-Mid 1", 1, False, True)]


def test_a_planned_trek_keeps_its_contents_when_the_user_has_another_list_of_that_name(everything, ahead, other):
    theirs = other.pack_lists.create(name="summer")

    archive.import_(other, as_file(exported(everything)))

    trek = other.treks.get(name="Queyras")
    assert trek.source_pack_list is None and held(trek) == held(ahead)
    assert not theirs.entries.exists()
    assert other.treks.get(name="Eychauda").source_pack_list == theirs  # a Done Trek holds its own anyway


def test_gear_retired_since_does_not_take_a_planned_trek_out_of_its_list(everything, ahead, other):
    houdini = everything.gear_items.get(name="Houdini")
    houdini.status = GearItem.Status.RETIRED
    houdini.save()

    archive.import_(other, as_file(exported(everything)))

    trek = other.treks.get(name="Queyras")
    assert trek.source_pack_list is not None and held(trek) == [("X-Mid 1", 1, False, True)]


def test_an_archive_made_before_not_used_existed_is_imported(everything, other):
    data = json.loads(zipfile.ZipFile(archive.export(everything)).read(archive.DATA))
    data["gear_items"] = [{**g, "image": None} for g in data["gear_items"]]
    for trek in data["treks"]:
        for entry in trek["entries"]:
            del entry["unused"]

    archive.import_(other, as_file(zip_with(data)))

    assert [e.unused for e in other.treks.get(name="Eychauda").entries.all()] == [False, False]


def test_a_not_used_mark_of_the_wrong_type_is_refused(everything, other):
    data = json.loads(zipfile.ZipFile(archive.export(everything)).read(archive.DATA))
    data["gear_items"] = [{**g, "image": None} for g in data["gear_items"]]
    data["treks"][0]["entries"][0]["unused"] = "perhaps"

    with pytest.raises(archive.ArchiveError, match="Eychauda"):
        archive.import_(other, as_file(zip_with(data)))
    assert not other.treks.exists()
