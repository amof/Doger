"""Ticket 32: what the Done Treks copied from a Pack List carried, on its statistics page."""

import datetime
import re

import pytest

from packing.models import Trek
from packing.statistics import pack_list_statistics

pytestmark = pytest.mark.django_db


@pytest.fixture
def trek(hiker):
    count = iter(range(100))

    def make(source, *items, status=Trek.Status.DONE):
        start = datetime.date(2026, 6, 1) + datetime.timedelta(days=7 * next(count))
        t = Trek.objects.create(owner=hiker, name="Trek", start_date=start, end_date=start + datetime.timedelta(days=2),
                                status=status, source_pack_list=source)
        for item in items:
            t.entries.create(gear_item=item)
        return t
    return make


@pytest.fixture
def gear(pack_list, make_item):
    g = {name: make_item(name, category, weight_grams=w) for name, category, w in [
        ("Tent", "Shelter", 800), ("Stove", "Kitchen", 300), ("Pot", "Kitchen", 120), ("Camera", "Electronics", 400)]}
    for name in ("Tent", "Stove", "Pot"):
        pack_list.entries.create(gear_item=g[name])
    return g


def findings(pack_list):
    return pack_list_statistics(pack_list).treks


def test_nothing_until_two_done_treks_come_from_the_list(signed_in, pack_list, gear, trek):
    trek(pack_list, gear["Tent"])
    trek(pack_list, gear["Tent"], status=Trek.Status.PLANNED)

    assert (findings(pack_list).treks, findings(pack_list).enough) == (1, False)
    assert "Mark 2 Treks from this list as Done to see this" in signed_in.get(f"/lists/{pack_list.pk}/stats/").content.decode()


def test_rarely_carried_and_often_added(signed_in, hiker, pack_list, gear, trek, make_item):
    sold = make_item("Old camera", "Electronics", status="retired")
    trek(pack_list, gear["Tent"], gear["Stove"], gear["Pot"], gear["Camera"], sold)
    trek(pack_list, gear["Tent"], gear["Pot"], gear["Camera"], sold)
    trek(pack_list, gear["Tent"], gear["Pot"], sold)
    trek(pack_list, gear["Tent"], gear["Pot"], gear["Pot"])  # two Entries of one Gear Item count once
    trek(pack_list, gear["Stove"], status=Trek.Status.PLANNED)
    trek(hiker.pack_lists.create(name="Other"), gear["Stove"], gear["Stove"])

    f = findings(pack_list)

    assert (f.treks, f.enough) == (4, True)
    assert [(e.gear_item.name, n) for e, n in f.rarely] == [("Stove", 1)]
    assert [(i.name, n) for i, n in f.often_added] == [("Camera", 2)]
    assert [(i.name, n) for i, n in f.rows] == [("Stove", 1), ("Pot", 4), ("Tent", 4)]
    page = signed_in.get(f"/lists/{pack_list.pk}/stats/").content.decode()
    assert "1 of 4" in page and "2 of 4" in page
    assert page.index("What Treks did") < page.index("Heaviest Entries")


def test_remove_a_rarely_carried_entry_and_undo(signed_in, pack_list, gear):
    entry = pack_list.entries.get(gear_item=gear["Stove"])

    response = signed_in.post(f"/lists/{pack_list.pk}/stats/remove/{entry.pk}/", follow=True)

    assert not pack_list.entries.filter(pk=entry.pk).exists()
    page = response.content.decode()
    assert "Removed Stove." in page
    signed_in.post(re.search(r'class="snackbar-undo" method="post" action="([^"]+)"', page).group(1))
    assert pack_list.entries.filter(pk=entry.pk).exists()


def test_add_an_often_added_gear_item_and_undo(signed_in, pack_list, gear):
    response = signed_in.post(f"/lists/{pack_list.pk}/stats/add/", {"gear_item": gear["Camera"].pk}, follow=True)

    assert pack_list.entries.filter(gear_item=gear["Camera"]).count() == 1
    page = response.content.decode()
    assert "Added Camera." in page
    signed_in.post(re.search(r'class="snackbar-undo" method="post" action="([^"]+)"', page).group(1))
    assert not pack_list.entries.filter(gear_item=gear["Camera"]).exists()


def test_retired_or_someone_elses_gear_cannot_be_added(signed_in, pack_list, make_item, other):
    sold = make_item("Old camera", "Electronics", status="retired")
    theirs = make_item("Their camera", "Electronics", owner=other)

    assert signed_in.post(f"/lists/{pack_list.pk}/stats/add/", {"gear_item": sold.pk}).status_code == 400
    assert signed_in.post(f"/lists/{pack_list.pk}/stats/add/", {"gear_item": theirs.pk}).status_code == 404
    assert not pack_list.entries.exists()
