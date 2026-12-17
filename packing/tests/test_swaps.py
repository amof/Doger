"""Ticket 31: Swaps on the statistics page of a Pack List."""

import re
from decimal import Decimal

import pytest

from packing.statistics import pack_list_statistics

pytestmark = pytest.mark.django_db


@pytest.fixture
def tent(pack_list, make_item):
    item = make_item("Old tent", weight_grams=1200)
    pack_list.entries.create(gear_item=item)
    return item


def swaps(pack_list):
    return [(s.entry.gear_item.name, s.item.name, s.saved, s.cost, s.free) for s in pack_list_statistics(pack_list).swaps]


def test_a_lighter_wishlist_gear_item_is_a_swap_with_its_cost(pack_list, tent, make_item):
    make_item("Plex Solo", weight_grams=400, status="wishlist", price=Decimal("300"), replaces=tent)

    assert swaps(pack_list) == [("Old tent", "Plex Solo", 800, Decimal("300"), False)]
    assert pack_list_statistics(pack_list).swaps[0].cost_per_100g == Decimal("37.50")


def test_a_lighter_owned_gear_item_is_a_free_swap(pack_list, tent, make_item):
    make_item("Tarp", weight_grams=300, price=Decimal("90"), replaces=tent)

    assert swaps(pack_list) == [("Old tent", "Tarp", 900, None, True)]


def test_the_saving_counts_every_unit_taken(pack_list, make_item):
    stake = make_item("Steel stake", weight_grams=20)
    pack_list.entries.create(gear_item=stake, quantity=6)
    make_item("Ti stake", weight_grams=8, replaces=stake)

    assert swaps(pack_list)[0][2] == 72


def test_heavier_retired_or_already_listed_replacements_are_not_swaps(pack_list, tent, make_item):
    make_item("Heavy tent", weight_grams=1500, replaces=tent)
    make_item("Same tent", weight_grams=1200, replaces=tent)
    make_item("Sold tent", weight_grams=500, status="retired", replaces=tent)
    listed = make_item("Listed tent", weight_grams=600, replaces=tent)
    pack_list.entries.create(gear_item=listed)

    stats = pack_list_statistics(pack_list)

    assert stats.swaps == []
    assert [(old.name, new.name) for old, new in stats.problems.both_in_list] == [("Old tent", "Listed tent")]


def test_swaps_come_heaviest_saving_first_and_a_missing_price_is_a_problem(signed_in, pack_list, tent, make_item):
    pot = make_item("Steel pot", "Kitchen", weight_grams=300)
    pack_list.entries.create(gear_item=pot)
    make_item("Ti pot", "Kitchen", weight_grams=100, status="wishlist", replaces=pot)
    make_item("Plex Solo", weight_grams=400, status="wishlist", price=Decimal("300"), replaces=tent)

    stats = pack_list_statistics(pack_list)

    assert [s.item.name for s in stats.swaps] == ["Plex Solo", "Ti pot"]
    assert [i.name for i in stats.problems.swap_without_price] == ["Ti pot"]
    page = signed_in.get(f"/lists/{pack_list.pk}/stats/").content.decode()
    assert page.index("Swaps") < page.index("Heaviest Entries")
    assert "no price" in page


def test_the_swap_button_replaces_the_entry_and_undo_puts_it_back(signed_in, pack_list, make_item):
    old = make_item("Old jacket", "Clothing", weight_grams=400)
    entry = pack_list.entries.create(gear_item=old, quantity=2, worn=True)
    new = make_item("Houdini", "Clothing", weight_grams=100, replaces=old)

    response = signed_in.post(f"/lists/{pack_list.pk}/stats/swap/{entry.pk}/", {"gear_item": new.pk}, follow=True)

    entry.refresh_from_db()
    assert (entry.gear_item, entry.quantity, entry.worn) == (new, 2, True)
    page = response.content.decode()
    assert response.redirect_chain[-1][0] == f"/lists/{pack_list.pk}/stats/"
    assert "Swapped Old jacket for Houdini." in page

    undo = re.search(r'class="snackbar-undo" method="post" action="([^"]+)"', page).group(1)
    back = signed_in.post(undo, {"next": f"/lists/{pack_list.pk}/stats/"})

    entry.refresh_from_db()
    assert entry.gear_item == old
    assert back.url == f"/lists/{pack_list.pk}/stats/"


def test_only_a_gear_item_that_replaces_the_entry_can_be_swapped_in(signed_in, other, pack_list, tent, make_item, client):
    unrelated = make_item("Unrelated", weight_grams=100)
    sold = make_item("Sold tent", weight_grams=500, status="retired", replaces=tent)
    entry = pack_list.entries.get()

    assert signed_in.post(f"/lists/{pack_list.pk}/stats/swap/{entry.pk}/", {"gear_item": unrelated.pk}).status_code == 404
    assert signed_in.post(f"/lists/{pack_list.pk}/stats/swap/{entry.pk}/", {"gear_item": sold.pk}).status_code == 404
    assert signed_in.post(f"/lists/{pack_list.pk}/stats/swap/{entry.pk}/", {"gear_item": "x"}).status_code == 404
    client.force_login(other)
    good = make_item("Tarp", weight_grams=300, replaces=tent)
    assert client.post(f"/lists/{pack_list.pk}/stats/swap/{entry.pk}/", {"gear_item": good.pk}).status_code == 404
    entry.refresh_from_db()
    assert entry.gear_item == tent


@pytest.mark.parametrize("grams", [1800, 1200])
def test_a_replacement_that_is_not_lighter_cannot_be_swapped_in(signed_in, pack_list, tent, make_item, grams):
    # The page offers only lighter ones; a hand-made request once swapped in a heavier one.
    heavier = make_item("Heavy tent", weight_grams=grams, replaces=tent)
    entry = pack_list.entries.get()

    response = signed_in.post(f"/lists/{pack_list.pk}/stats/swap/{entry.pk}/", {"gear_item": heavier.pk})

    assert response.status_code == 404
    entry.refresh_from_db()
    assert entry.gear_item == tent


def test_the_editor_button_counts_swaps_and_problems(signed_in, pack_list, tent, make_item):
    make_item("Tarp", weight_grams=300, replaces=tent)
    pack_list.entries.create(gear_item=make_item("Unweighed", "Misc", weight_grams=0))

    page = signed_in.get(f"/lists/{pack_list.pk}/").content.decode()

    assert re.search(r'<span class="stat-count"[^>]*>2</span>', page)
