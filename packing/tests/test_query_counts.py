"""Pages whose length grows with the account must not make more queries as it grows."""

import datetime
from collections import Counter

import pytest
from django.db import connection
from django.db.models.signals import post_init
from django.test.utils import CaptureQueriesContext

from packing import contents
from packing.models import Trek

pytestmark = pytest.mark.django_db


def queries(client, url):
    with CaptureQueriesContext(connection) as captured:
        assert client.get(url).status_code == 200
    return len(captured)


def add_pack_lists(hiker, make_item, count):
    tent = make_item(f"Tent {count}")
    for n in range(count):
        pack_list = hiker.pack_lists.create(name=f"List {count}-{n}")
        pack_list.entries.create(gear_item=tent)
        pack_list.entries.create(gear_item=tent, worn=True)


def test_the_pack_lists_page_makes_as_many_queries_for_2_lists_as_for_7(signed_in, hiker, make_item):
    # It made two per Pack List: one for its summary, one to count its Entries.
    add_pack_lists(hiker, make_item, 2)
    few = queries(signed_in, "/lists/")
    add_pack_lists(hiker, make_item, 5)

    assert queries(signed_in, "/lists/") == few


def add_treks(hiker, count):
    source = hiker.pack_lists.create(name=f"Source {count}")
    day = datetime.date(2026, 7, 1)
    for n in range(count):
        Trek.objects.create(owner=hiker, name=f"Trek {count}-{n}", start_date=day, end_date=day, source_pack_list=source,
                            status=Trek.Status.DONE if n % 2 else Trek.Status.PLANNED)


def test_the_treks_page_makes_as_many_queries_for_2_treks_as_for_7(signed_in, hiker):
    # It made one per Trek, to name the Pack List it came from.
    add_treks(hiker, 2)
    few = queries(signed_in, "/treks/")
    add_treks(hiker, 5)

    assert queries(signed_in, "/treks/") == few


def test_the_treks_page_of_a_list_makes_as_many_queries_for_2_treks_as_for_7(signed_in, hiker):
    add_treks(hiker, 2)
    add_treks(hiker, 7)

    counts = [queries(signed_in, f"/lists/{p.pk}/treks/") for p in hiker.pack_lists.order_by("pk")]

    assert counts[0] == counts[1]


def test_the_pack_lists_page_makes_as_many_queries_for_2_treks_as_for_7(signed_in, hiker):
    add_treks(hiker, 2)
    few = queries(signed_in, "/lists/")
    add_treks(hiker, 5)

    assert queries(signed_in, "/lists/") == few


def test_the_pack_lists_page_shows_base_weights(signed_in, hiker, make_item):
    tent = make_item("X-Mid 1", weight_grams=794)
    pack_list = hiker.pack_lists.create(name="Summer")
    pack_list.entries.create(gear_item=tent)
    pack_list.entries.create(gear_item=tent, worn=True)

    assert "794 g" in signed_in.get("/lists/").content.decode()


def rows_read(client, url):
    """How many objects of each kind a page makes from the database."""
    made = Counter()

    def count(sender, **kwargs):
        made[sender.__name__] += 1

    post_init.connect(count)
    try:
        assert client.get(url).status_code == 200
    finally:
        post_init.disconnect(count)
    return made


def test_the_pack_lists_page_leaves_the_entries_of_past_treks_alone(signed_in, hiker, pack_list, make_item, make_trek):
    # It read all of them to add up their weights: most of its time.
    tent = make_item("Tent")
    treks = [make_trek(f"Trek {n}", start=-10 - n, source=pack_list, gear=[tent] * 5) for n in range(6)]

    assert rows_read(signed_in, "/lists/")["TrekEntry"] == 0
    assert rows_read(signed_in, f"/treks/?gear={tent.pk}")["TrekEntry"] == 0
    assert rows_read(signed_in, f"/treks/?trek={treks[0].pk}")["TrekEntry"] == 10  # its own, and those of the one before


def test_the_editor_of_a_pack_list_reads_its_entries_once(signed_in, pack_list, make_item):
    pack_list.entries.create(gear_item=make_item("Tent"))

    with CaptureQueriesContext(connection) as captured:
        assert signed_in.get(f"/lists/{pack_list.pk}/").status_code == 200

    asked = [q["sql"] for q in captured if q["sql"].startswith("SELECT") and 'FROM "packing_packlistentry"' in q["sql"]]
    assert len(asked) == 1


def test_a_change_to_a_list_makes_as_many_queries_for_2_treks_as_for_7(signed_in, pack_list, make_item, make_trek):
    [entry] = contents.add(pack_list, [contents.Line(make_item("Tent"))])

    def change(quantity):
        with CaptureQueriesContext(connection) as captured:
            contents.change(entry, quantity=quantity)
        return len([q for q in captured if q["sql"].startswith("SELECT")])

    for n in range(2):
        make_trek(f"Few {n}", start=5 + n, source=pack_list)
    contents.change(entry, quantity=2)  # they hold the Tent from here on
    few = change(3)
    for n in range(5):
        make_trek(f"Many {n}", start=9 + n, source=pack_list)
    contents.change(entry, quantity=4)

    assert change(5) == few
    assert all(t.entries.get().quantity == 5 for t in pack_list.treks.all())


def test_marking_a_trek_done_freezes_all_its_weights_at_once(signed_in, make_item, make_trek):
    trek = make_trek(start=-3, status="planned", gear=[make_item(f"Item {n}", weight_grams=n) for n in range(8)])

    with CaptureQueriesContext(connection) as captured:
        signed_in.post(f"/treks/{trek.pk}/done/", {"end_date": trek.end_date})

    assert len([q for q in captured if q["sql"].startswith('UPDATE "packing_trekentry"')]) == 1
    assert [e.frozen_weight_grams for e in trek.entries.all()] == list(range(8))
