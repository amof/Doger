"""Ticket 28: a Gear Item may replace another one, which makes a Swap."""

import re

import pytest

from gear.models import GearItem

pytestmark = pytest.mark.django_db


def form_data(item, **changes):
    data = {"name": item.name, "status": item.status, "category": item.category_id,
            "weight": item.weight_grams, "quantity_owned": item.quantity_owned}
    data.update(changes)
    return data


def test_a_gear_item_can_replace_another_one_of_any_category(signed_in, make_item):
    bag = make_item("Sleeping bag", "Sleep System", weight_grams=1100)
    quilt = make_item("Quilt", "Clothing", status="wishlist", weight_grams=600)

    response = signed_in.post(f"/gear/{quilt.pk}/edit/", form_data(quilt, replaces=bag.pk))

    assert response.status_code == 302
    quilt.refresh_from_db()
    assert quilt.replaces == bag


def test_several_gear_items_may_replace_the_same_one(make_item):
    bag = make_item("Sleeping bag", "Sleep System")
    a = make_item("Quilt A", "Sleep System", replaces=bag)
    b = make_item("Quilt B", "Sleep System", replaces=bag)

    assert set(bag.replaced_by.all()) == {a, b}


def test_the_choices_leave_out_the_item_itself_retired_and_other_users_gear(signed_in, make_item, other):
    item = make_item("Quilt", "Sleep System")
    make_item("Sleeping bag", "Sleep System")
    make_item("Old bag", "Sleep System", status="retired")
    make_item("Someone else's bag", "Sleep System", owner=other)

    page = signed_in.get(f"/gear/{item.pk}/edit/").content.decode()
    select = re.search(r'<select name="replaces".*?</select>', page, re.S).group(0)

    assert "Sleeping bag" in select
    assert 'optgroup label="Sleep System"' in select
    assert "Quilt" not in select
    assert "Old bag" not in select
    assert "Someone else" not in select


def test_another_users_gear_item_cannot_be_chosen(signed_in, make_item, other):
    theirs = make_item("Their tent", owner=other)
    mine = make_item("My tent")

    response = signed_in.post(f"/gear/{mine.pk}/edit/", form_data(mine, replaces=theirs.pk))

    assert response.status_code == 200
    mine.refresh_from_db()
    assert mine.replaces is None


def test_a_retired_gear_item_already_chosen_stays_selectable(signed_in, make_item):
    old = make_item("Old tent", status="retired")
    new = make_item("New tent", replaces=old)

    response = signed_in.post(f"/gear/{new.pk}/edit/", form_data(new, replaces=old.pk, name="New tent 2"))

    assert response.status_code == 302
    new.refresh_from_db()
    assert (new.name, new.replaces) == ("New tent 2", old)


def test_deleting_the_replaced_gear_item_clears_the_link(signed_in, make_item):
    old = make_item("Old tent")
    new = make_item("New tent", replaces=old)

    signed_in.post(f"/gear/{old.pk}/delete/")

    new.refresh_from_db()
    assert new.replaces is None


def test_the_link_survives_a_change_of_status(signed_in, make_item):
    old = make_item("Old tent")
    new = make_item("New tent", status="wishlist", replaces=old)

    signed_in.post(f"/gear/{new.pk}/edit/", form_data(new, status="owned", replaces=old.pk))
    signed_in.post(f"/gear/{old.pk}/edit/", form_data(old, status="retired"))

    new.refresh_from_db()
    assert (new.status, new.replaces) == (GearItem.Status.OWNED, old)


def test_the_inventory_shows_what_a_gear_item_replaces(signed_in, make_item):
    old = make_item("Old tent")
    make_item("New tent", status="wishlist", replaces=old)

    page = signed_in.get("/?status=wishlist").content.decode()

    assert "Replaces Old tent" in page
