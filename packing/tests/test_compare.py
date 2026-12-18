"""Comparing two Pack Lists: what makes one lighter than the other."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from packing.comparison import compare

pytestmark = pytest.mark.django_db


@pytest.fixture
def make_list(hiker):
    def make(name, *entries, owner=None):
        """entries: Gear Items, or (Gear Item, the Entry's fields)."""
        pack_list = (owner or hiker).pack_lists.create(name=name)
        for e in entries:
            item, fields = e if isinstance(e, tuple) else (e, {})
            pack_list.entries.create(gear_item=item, **fields)
        return pack_list
    return make


def compared(left, right):
    return compare(*(list(p.entries.select_related("gear_item__category")) for p in (left, right)))


def names(lines):
    return [line.item.name for line in lines]


# ---------- what differs ----------

def test_gear_in_one_list_only_is_on_its_side_under_its_category(make_list, make_item):
    tent, tarp = make_item("Tent", weight_grams=1200), make_item("Tarp", weight_grams=600)

    c = compared(make_list("Autumn", tent), make_list("Summer", tarp))

    [group] = c.groups
    assert group.category.name == "Shelter"
    assert (names(group.only_left), names(group.only_right), group.both) == (["Tent"], ["Tarp"], [])
    assert (group.left, group.right, group.gap.lighter) == (1200, 600, 600)


def test_the_same_gear_taken_the_same_way_is_no_difference(make_list, make_item):
    tent = make_item("Tent", weight_grams=1200)

    c = compared(make_list("A", tent), make_list("B", tent))

    assert c.groups == []
    assert [(category.name, names(lines)) for category, lines in c.same] == [("Shelter", ["Tent"])]
    assert c.same_count == 1


def test_another_quantity_is_a_difference(make_list, make_item):
    socks = make_item("Socks", "Clothing", weight_grams=50)
    worn = (socks, {"worn": True})

    c = compared(make_list("A", worn, (socks, {"quantity": 2})), make_list("B", worn, socks))

    [line] = c.groups[0].both
    assert [(t.key, t.quantity) for t in line.left.ways] == [("packed", 2), ("worn", 1)]
    assert [(t.key, t.quantity) for t in line.right.ways] == [("packed", 1), ("worn", 1)]
    assert line.gap.lighter == 50


def test_entries_split_or_in_another_order_are_no_difference(make_list, make_item):
    socks = make_item("Socks", "Clothing", weight_grams=50)
    worn = (socks, {"worn": True})

    c = compared(make_list("A", worn, socks, socks), make_list("B", (socks, {"quantity": 2}), worn))

    assert c.groups == []


def test_worn_in_one_and_packed_in_the_other_moves_base_weight(make_list, make_item):
    jacket = make_item("Jacket", "Clothing", weight_grams=400)

    c = compared(make_list("Autumn", (jacket, {"worn": True})), make_list("Summer", jacket))

    [line] = c.groups[0].both
    assert line.gap.heavier == 400
    assert {t["key"]: (t["left"], t["right"]) for t in c.totals} == {
        "base": (0, 400), "worn": (400, 0), "cons": (0, 0), "total": (400, 400)}


def test_the_categories_add_up_to_the_difference_in_base_weight(make_list, make_item):
    tent, tarp = make_item("Tent", weight_grams=1200), make_item("Tarp", weight_grams=600)
    stove, gas = make_item("Stove", "Kitchen", weight_grams=90), make_item("Gas", "Kitchen", weight_grams=230)
    jacket = make_item("Jacket", "Clothing", weight_grams=400)

    c = compared(make_list("A", tent, (jacket, {"worn": True})),
                 make_list("B", tarp, stove, (gas, {"consumable": True}), jacket))

    assert sum(g.gap.grams for g in c.groups) == c.gap.grams == -600 + 90 + 400


def test_the_category_that_differs_most_comes_first_whichever_way(make_list, make_item):
    stove = make_item("Stove", "Kitchen", weight_grams=90)
    tent = make_item("Tent", weight_grams=1200)
    jacket = make_item("Jacket", "Clothing", weight_grams=400)
    gloves = make_item("Gloves", "Clothing", weight_grams=30)

    c = compared(make_list("A", stove, tent), make_list("B", gloves, jacket))

    assert [g.category.name for g in c.groups] == ["Shelter", "Clothing", "Kitchen"]
    assert names(c.groups[1].only_right) == ["Jacket", "Gloves"]


# ---------- the page ----------

def test_the_page_tells_the_difference_from_the_list_on_the_left(signed_in, make_list, make_item):
    autumn = make_list("Autumn", make_item("Tent", weight_grams=1200))
    summer = make_list("Summer", make_item("Tarp", weight_grams=600))

    there = signed_in.get(f"/lists/compare/?from={autumn.pk}&to={summer.pk}")
    back = signed_in.get(f"/lists/compare/?from={summer.pk}&to={autumn.pk}")

    assert there.context["comparison"].gap.lighter == 600
    assert back.context["comparison"].gap.heavier == 600
    assert f"?from={summer.pk}&amp;to={autumn.pk}" in there.content.decode()


def test_with_two_lists_the_other_one_is_chosen(signed_in, make_list):
    a, b = make_list("A"), make_list("B")

    assert signed_in.get(f"/lists/compare/?from={a.pk}").context["right"] == b


@pytest.mark.parametrize("to", ["", "&to=", "&to=abc", "&to=SAME"])
def test_with_more_lists_the_page_asks_which_one(signed_in, make_list, to):
    a, _b, _c = make_list("A"), make_list("B"), make_list("C")

    page = signed_in.get(f"/lists/compare/?from={a.pk}{to.replace('SAME', str(a.pk))}")

    assert page.status_code == 200
    assert page.context["comparison"] is None


def test_the_lists_of_others_cannot_be_compared(signed_in, make_list, other):
    mine, theirs = make_list("Mine"), make_list("Theirs", owner=other)

    assert signed_in.get(f"/lists/compare/?from={mine.pk}&to={theirs.pk}").status_code == 404
    assert signed_in.get(f"/lists/compare/?from={theirs.pk}&to={mine.pk}").status_code == 404
    assert signed_in.get("/lists/compare/").status_code == 404


def test_the_button_shows_once_there_is_another_list(signed_in, make_list):
    a = make_list("A")
    link = f"/lists/compare/?from={a.pk}"

    assert link not in signed_in.get(f"/lists/{a.pk}/").content.decode()
    make_list("B")
    assert link in signed_in.get(f"/lists/{a.pk}/").content.decode()


def test_wishlist_and_retired_gear_count_and_say_so(signed_in, make_list, make_item):
    a = make_list("A", make_item("Old tent", weight_grams=2000, status="retired"))
    b = make_list("B", make_item("New tent", weight_grams=900, status="wishlist"))

    page = signed_in.get(f"/lists/compare/?from={a.pk}&to={b.pk}")

    assert page.context["comparison"].gap.lighter == 1100
    assert "Retired" in page.content.decode() and "Wishlist" in page.content.decode()


def test_the_page_makes_as_many_queries_for_2_gear_items_as_for_7(signed_in, make_list, make_item):
    def queries(left, right):
        with CaptureQueriesContext(connection) as captured:
            assert signed_in.get(f"/lists/compare/?from={left.pk}&to={right.pk}").status_code == 200
        return len(captured)

    few = make_list("A", make_item("1")), make_list("B", make_item("2"))
    many = [make_list(n, *(make_item(f"{n}{i}", c) for i, c in enumerate(["Shelter", "Kitchen", "Clothing"] * 2)))
            for n in "CD"]

    assert queries(*few) == queries(*many)
