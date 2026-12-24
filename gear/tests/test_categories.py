"""Ticket 06: managing Categories."""

import pytest

from gear.categories import Categories
from gear.models import Category

pytestmark = pytest.mark.django_db


def names(user):
    return list(user.categories.values_list("name", flat=True))


def test_categories_page_lists_them_with_gear_counts(signed_in, make_item):
    make_item("X-Mid 1")
    make_item("Stake")

    response = signed_in.get("/categories/")

    counts = {c.name: c.item_count for c in response.context["categories"]}
    assert counts["Shelter"] == 2 and counts["Misc"] == 0


def test_adding_a_category_puts_it_last(signed_in, hiker):
    signed_in.post("/categories/", {"name": "  Packraft  "})

    assert names(hiker)[-1] == "Packraft"


def test_names_are_unique_ignoring_case(signed_in, hiker):
    response = signed_in.post("/categories/", {"name": "shelter"})

    assert "name" in response.context["form"].errors
    assert names(hiker).count("Shelter") == 1


def test_renaming(signed_in, hiker):
    shelter = hiker.categories.get(name="Shelter")

    signed_in.post(f"/categories/{shelter.pk}/rename/", {"name": "Tents & tarps"})

    shelter.refresh_from_db()
    assert shelter.name == "Tents & tarps"


def test_renaming_to_an_existing_name_is_refused(signed_in, hiker):
    shelter = hiker.categories.get(name="Shelter")

    signed_in.post(f"/categories/{shelter.pk}/rename/", {"name": "PACK"})

    shelter.refresh_from_db()
    assert shelter.name == "Shelter"


def test_changing_only_the_case_of_a_name_is_allowed(signed_in, hiker):
    misc = hiker.categories.get(name="Misc")

    signed_in.post(f"/categories/{misc.pk}/rename/", {"name": "MISC"})

    misc.refresh_from_db()
    assert misc.name == "MISC"


def test_reordering_moves_a_category_and_the_gear_page_follows(signed_in, hiker, make_item):
    sleep = hiker.categories.get(name="Sleep System")
    make_item("Tent")
    make_item("Quilt", "Sleep System")

    signed_in.post(f"/categories/{sleep.pk}/move/", {"direction": "up"})

    assert names(hiker)[:2] == ["Sleep System", "Shelter"]
    groups = signed_in.get("/").context["groups"]
    assert [g.category.name for g in groups] == ["Sleep System", "Shelter"]


def test_the_page_shows_them_in_their_order(signed_in, hiker):
    # The count of Gear Items made Django forget it: the page kept the order they were made in.
    sleep = hiker.categories.get(name="Sleep System")

    signed_in.post(f"/categories/{sleep.pk}/move/", {"direction": "up"})

    shown = signed_in.get("/categories/").context["categories"]
    assert [c.name for c in shown] == names(hiker) and shown[0] == sleep


def test_dragging_saves_the_order_of_the_page(signed_in, hiker, other):
    first, second, third, *rest = hiker.categories.all()
    theirs = list(other.categories.values_list("pk", "position"))
    # One made since in another tab is not named, and comes last; another User's, or what is no id, is left alone.
    order = [third.pk, "x", first.pk, other.categories.last().pk, *(c.pk for c in rest)]

    assert signed_in.post("/categories/order/", {"order": order}).status_code == 204

    assert list(hiker.categories.all()) == [third, first, *rest, second]
    assert list(other.categories.values_list("pk", "position")) == theirs


def test_each_says_what_its_owned_gear_weighs(signed_in, make_item):
    make_item("Tent", weight_grams=900)
    make_item("Peg", weight_grams=10, quantity_owned=8)
    make_item("Wish", weight_grams=400, status="wishlist")
    make_item("Old", weight_grams=2000, status="retired")

    shown = signed_in.get("/categories/").context["categories"]

    assert [(c.item_count, c.owned_grams) for c in shown[:2]] == [(4, 980), (0, 0)]


def test_moving_past_the_ends_does_nothing(signed_in, hiker):
    first = hiker.categories.first()
    before = names(hiker)

    signed_in.post(f"/categories/{first.pk}/move/", {"direction": "up"})

    assert names(hiker) == before


def test_deleting_an_empty_category(signed_in, hiker):
    misc = hiker.categories.get(name="Misc")

    signed_in.post(f"/categories/{misc.pk}/delete/")

    assert "Misc" not in names(hiker)


def test_deleting_a_category_with_gear_asks_where_to_move_it_misc_first(signed_in, hiker, make_item):
    make_item("Stove", "Kitchen")
    kitchen = hiker.categories.get(name="Kitchen")

    page = signed_in.get(f"/categories/{kitchen.pk}/delete/")

    assert page.context["default_target"].name == "Misc"
    assert Category.objects.filter(pk=kitchen.pk).exists()


def test_deleting_a_category_moves_its_gear_to_the_chosen_one(signed_in, hiker, make_item):
    stove = make_item("Stove", "Kitchen")
    kitchen = hiker.categories.get(name="Kitchen")
    food = hiker.categories.get(name="Food")

    signed_in.post(f"/categories/{kitchen.pk}/delete/", {"target": food.pk})

    stove.refresh_from_db()
    assert stove.category == food
    assert "Kitchen" not in names(hiker)


def test_cannot_move_gear_into_another_users_category(signed_in, hiker, other, make_item):
    stove = make_item("Stove", "Kitchen")
    kitchen = hiker.categories.get(name="Kitchen")

    response = signed_in.post(f"/categories/{kitchen.pk}/delete/", {"target": other.categories.first().pk})

    assert response.status_code == 404
    stove.refresh_from_db()
    assert stove.category == kitchen


def test_the_last_category_cannot_be_deleted(signed_in, hiker):
    keep = hiker.categories.first()
    hiker.categories.exclude(pk=keep.pk).delete()

    signed_in.post(f"/categories/{keep.pk}/delete/")

    assert Category.objects.filter(pk=keep.pk).exists()


def test_another_users_categories_are_off_limits(signed_in, other):
    theirs = other.categories.first()

    assert signed_in.post(f"/categories/{theirs.pk}/rename/", {"name": "x"}).status_code == 404
    assert signed_in.post(f"/categories/{theirs.pk}/move/", {"direction": "down"}).status_code == 404
    assert signed_in.post(f"/categories/{theirs.pk}/delete/").status_code == 404


def test_deleting_a_category_to_a_target_that_is_not_an_id_is_not_found(signed_in, hiker, make_item):
    make_item("Stove", "Kitchen")
    kitchen = hiker.categories.get(name="Kitchen")

    response = signed_in.post(f"/categories/{kitchen.pk}/delete/", {"target": "abc"})

    assert response.status_code == 404
    assert Category.objects.filter(pk=kitchen.pk).exists()


@pytest.mark.parametrize("name", ["équipement", "ÉQUIPEMENT"])
def test_names_are_unique_ignoring_case_beyond_ascii_letters(signed_in, hiker, name):
    # SQLite folds the case of ASCII letters only: "équipement" passed for a new name next to "Équipement".
    hiker.categories.create(name="Équipement", position=50)

    response = signed_in.post("/categories/", {"name": name})

    assert "name" in response.context["form"].errors
    assert not hiker.categories.filter(name=name).exists()


# ---------- for an import ----------

def test_a_category_is_found_whatever_its_capitals_or_language(hiker):
    equipment = hiker.categories.create(name="Équipement", position=50)
    own = Categories(hiker)

    assert own.find_or_add("équipement") == equipment
    assert own.find("Abri") == hiker.categories.get(name="Shelter")  # the default one, in French
    assert own.find("Climbing") is None and own.added == []


def test_a_category_that_is_missing_is_added_once_and_last(hiker):
    hiker.categories.create(name="Climbing", position=50)
    own = Categories(hiker)

    ice = own.find_or_add("Ice")

    assert own.find_or_add("ICE") == ice and own.added == [ice]
    assert list(hiker.categories.all())[-1] == ice


def test_the_first_category_of_someone_who_has_none(hiker):
    hiker.categories.all().delete()

    assert Categories(hiker).find_or_add("Ice").position == 0
