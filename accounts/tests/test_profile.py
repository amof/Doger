"""Ticket 21: the Profile — statistics and preferences."""

import datetime
import re
from decimal import Decimal

import pytest

from doger import version
from accounts.statistics import profile_statistics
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
    assert "Usage is counted on Done Treks only" in page
    assert page.index("Save preferences") < page.index("Owned Gear Items")  # what one comes for, before the numbers


def test_the_theme_is_chosen_on_the_profile_only(signed_in):
    themes = re.compile(r'data-theme-value="(.*?)"')

    assert themes.findall(signed_in.get("/auth/me/").content.decode()) == ["light", "dark", "system"]
    assert themes.findall(signed_in.get("/").content.decode()) == []


def test_an_empty_profile_still_shows(signed_in):
    page = signed_in.get("/auth/me/").content.decode()

    assert "No Owned Gear Items yet" in page and "Usage is counted on Done Treks only" in page
    assert "Every Owned Gear Item has been on a Done Trek" not in page
    assert page.count(f"v{version.number()}") == 2  # in the footer, and for phones, which hide it, at the end


def test_never_used_waits_for_a_first_done_trek(signed_in, hiker, gear):
    trek(hiker, D(2026, 7, 12), D(2026, 7, 13), status=Trek.Status.PLANNED, items=[gear["tent"]])

    assert profile_statistics(hiker)["never_used"] == []
    page = signed_in.get("/auth/me/").content.decode()
    assert "Usage is counted on Done Treks only" in page and 'id="never-used-title"' not in page


def test_activity_shows_the_next_planned_trek(signed_in, hiker, gear):
    trek(hiker, D(2020, 1, 1), D(2020, 1, 2), status=Trek.Status.PLANNED)
    trek(hiker, D(2099, 8, 1), D(2099, 8, 3), status=Trek.Status.PLANNED)
    later = trek(hiker, D(2099, 9, 1), D(2099, 9, 3), status=Trek.Status.PLANNED)

    stats = profile_statistics(hiker)["activity"]
    page = signed_in.get("/auth/me/").content.decode()

    assert stats["planned"] == 3 and stats["upcoming"].name == "Trek 2099-08-01" and stats["upcoming"] != later
    assert "Next: <a" in page and "Trek 2099-08-01</a>, 1 Aug" in page


def test_never_used_shows_the_five_heaviest_and_folds_the_rest(signed_in, hiker, make_item):
    for grams in range(10, 80, 10):
        make_item(f"Item {grams} g", weight_grams=grams)
    trek(hiker, D(2026, 7, 12), D(2026, 7, 13), items=[make_item("Taken")])

    html = signed_in.get("/auth/me/").content.decode()

    assert [i.name for i in profile_statistics(hiker)["never_used"]][:2] == ["Item 70 g", "Item 60 g"]
    shown, folded = html.split("Never used", 1)[1].split("<details", 1)
    assert "Item 30 g" in shown and "Item 20 g" not in shown
    assert "Show the other 2" in folded and "Item 10 g" in folded and "Taken" not in html.split("Never used", 1)[1]
