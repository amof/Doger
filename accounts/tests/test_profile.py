"""Ticket 21: the Profile — statistics and preferences."""

import datetime
from decimal import Decimal

import pytest

from doger import version
from gear.statistics import profile_statistics
from gear.tests.conftest import hiker, make_item, other, signed_in  # noqa: F401
from packing.models import Trek

pytestmark = pytest.mark.django_db
D = datetime.date


def trek(owner, start, end, km=None, status=Trek.Status.DONE, items=()):
    t = Trek.objects.create(owner=owner, name=f"Trek {start}", start_date=start, end_date=end,
                            distance_km=km, status=status)
    for item in items:
        t.entries.create(gear_item=item, frozen_weight_grams=item.weight_grams)
    return t


@pytest.fixture
def gear(make_item):
    return {
        "tent": make_item("X-Mid 1", weight_grams=794, price=Decimal("260")),
        "stakes": make_item("Stakes", weight_grams=10, quantity_owned=6, price=Decimal("3")),
        "quilt": make_item("Quilt", "Sleep System", weight_grams=660),
        "pack": make_item("Arc Haul", "Pack", weight_grams=595, price=Decimal("300"), status="wishlist"),
        "old": make_item("Old stove", "Kitchen", weight_grams=900, price=Decimal("50"), status="retired"),
    }


def test_inventory_counts_owned_gear_only_and_wishlist_value_apart(hiker, gear):
    inv = profile_statistics(hiker)["inventory"]

    assert inv == {"owned": 3, "weight_grams": 794 + 60 + 660, "value": Decimal("278"),
                   "wishlist": 1, "wishlist_value": Decimal("300")}


def test_activity_counts_done_treks_in_total_and_per_year(hiker, gear):
    trek(hiker, D(2025, 8, 1), D(2025, 8, 4), Decimal("40"))
    trek(hiker, D(2026, 7, 12), D(2026, 7, 14), Decimal("48.5"))
    trek(hiker, D(2026, 9, 1), D(2026, 9, 2))
    trek(hiker, D(2026, 10, 1), D(2026, 10, 5), status=Trek.Status.PLANNED)

    act = profile_statistics(hiker)["activity"]

    assert (act["treks"], act["nights"], act["km"]) == (3, 6, Decimal("88.5"))
    assert [(y.year, y.treks, y.nights, y.km) for y in act["years"]] == [
        (2026, 2, 3, Decimal("48.5")), (2025, 1, 3, Decimal("40"))]


def test_highlights_most_used_by_nights_heaviest_and_never_used(hiker, gear):
    trek(hiker, D(2025, 8, 1), D(2025, 8, 4), items=[gear["tent"], gear["old"]])
    trek(hiker, D(2026, 7, 12), D(2026, 7, 13), items=[gear["tent"], gear["quilt"]])
    trek(hiker, D(2026, 7, 20), D(2026, 7, 21), items=[gear["quilt"]])

    stats = profile_statistics(hiker)

    assert [(i.name, u.nights, u.treks) for i, u in stats["most_used"]] == [
        ("X-Mid 1", 4, 2), ("Old stove", 3, 1), ("Quilt", 2, 2)]
    assert [i.name for i in stats["heaviest"]] == ["X-Mid 1", "Quilt", "Stakes"]
    assert [i.name for i in stats["never_used"]] == ["Stakes"]


def test_only_the_users_own_data_counts(hiker, other, gear, make_item):
    make_item("Their tent", owner=other, weight_grams=1000, price=Decimal("999"))
    trek(other, D(2026, 1, 1), D(2026, 1, 9), Decimal("100"))

    stats = profile_statistics(hiker)

    assert (stats["inventory"]["owned"], stats["activity"]["treks"]) == (3, 0)


def test_the_profile_page_shows_statistics_preferences_and_version(signed_in, hiker, gear):
    page = signed_in.get("/auth/me/").content.decode()

    assert "<title>Profile · Doger</title>" in page
    assert "Owned Gear Items" in page and "X-Mid 1" in page and "Save preferences" in page
    assert "No Done Treks yet" in page


def test_an_empty_profile_still_shows(signed_in):
    page = signed_in.get("/auth/me/").content.decode()

    assert "No Owned Gear Items yet" in page and "Nothing used on a Done Trek yet" in page
    assert "Every Owned Gear Item has been on a Done Trek" not in page
    assert page.count(f"v{version.number()}") == 1  # in the footer only
