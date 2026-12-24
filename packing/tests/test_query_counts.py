"""Pages whose length grows with the account must not make more queries as it grows."""

import datetime
from collections import Counter

import pytest
from django.db import connection
from django.db.models.signals import post_init
from django.test.utils import CaptureQueriesContext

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
