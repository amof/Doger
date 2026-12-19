"""Ticket 10: the Pack List editor."""

import pytest

from packing.models import PackList, PackListEntry
from packing.weights import summarize

pytestmark = pytest.mark.django_db
HX = {"HTTP_HX_REQUEST": "true"}


def test_creating_a_pack_list_opens_its_editor(signed_in, hiker):
    response = signed_in.post("/lists/", {"name": "Summer 3-day solo", "description": "No resupply"})

    pl = hiker.pack_lists.get()
    assert response.url == f"/lists/{pl.pk}/"
    assert signed_in.get("/lists/").status_code == 200


def test_adding_entries_including_the_same_gear_item_twice(signed_in, pack_list, make_item):
    socks = make_item("Socks", "Clothing", weight_grams=70)

    signed_in.post(f"/lists/{pack_list.pk}/entries/", {"gear_item": socks.pk}, **HX)
    signed_in.post(f"/lists/{pack_list.pk}/entries/", {"gear_item": socks.pk}, **HX)

    assert pack_list.entries.filter(gear_item=socks).count() == 2


def test_wishlist_gear_can_be_added_but_retired_gear_cannot(signed_in, pack_list, make_item):
    dream = make_item("Arc Haul", "Pack", status="wishlist")
    old = make_item("Jetboil", "Kitchen", status="retired")

    assert signed_in.post(f"/lists/{pack_list.pk}/entries/", {"gear_item": dream.pk}, **HX).status_code == 200
    assert signed_in.post(f"/lists/{pack_list.pk}/entries/", {"gear_item": old.pk}, **HX).status_code == 400
    assert [e.gear_item.name for e in pack_list.entries.all()] == ["Arc Haul"]


def test_worn_and_consumable_are_exclusive(signed_in, pack_list, make_item):
    entry = pack_list.entries.create(gear_item=make_item("Food", "Food"))
    url = f"/lists/{pack_list.pk}/entries/{entry.pk}/"

    signed_in.post(url, {"way": "worn"}, **HX)
    entry.refresh_from_db()
    assert (entry.worn, entry.consumable) == (True, False)

    signed_in.post(url, {"way": "consumable"}, **HX)
    entry.refresh_from_db()
    assert (entry.worn, entry.consumable) == (False, True)

    signed_in.post(url, {"way": "packed"}, **HX)
    entry.refresh_from_db()
    assert (entry.worn, entry.consumable) == (False, False)

    signed_in.post(url, {"way": "on my head"}, **HX)
    entry.refresh_from_db()
    assert (entry.worn, entry.consumable) == (False, False)


def test_quantity_is_at_least_one(signed_in, pack_list, make_item):
    entry = pack_list.entries.create(gear_item=make_item("Stake", weight_grams=13))
    url = f"/lists/{pack_list.pk}/entries/{entry.pk}/"

    signed_in.post(url, {"quantity": "6"}, **HX)
    entry.refresh_from_db()
    assert entry.quantity == 6
    signed_in.post(url, {"quantity": "0"}, **HX)
    entry.refresh_from_db()
    assert entry.quantity == 1


def test_removing_an_entry(signed_in, pack_list, make_item):
    entry = pack_list.entries.create(gear_item=make_item())

    signed_in.post(f"/lists/{pack_list.pk}/entries/{entry.pk}/remove/", **HX)

    assert not pack_list.entries.exists()


def test_adding_answers_with_the_entries_and_the_summary_only(signed_in, pack_list, make_item):
    item = make_item(weight_grams=794)

    response = signed_in.post(f"/lists/{pack_list.pk}/entries/", {"gear_item": item.pk}, **HX)

    html = response.content.decode()
    assert '<tbody id="entry-rows">' in html and "794 g" in html
    assert '<div id="editor-summary" style="display:grid;gap:16px" hx-swap-oob="true">' in html
    assert "<html" not in html and 'name="gear_item"' not in html  # the forms stay as they are


@pytest.fixture
def forty(pack_list, make_item):
    for n in range(40):
        pack_list.entries.create(gear_item=make_item(f"Item {n}", "Shelter" if n < 20 else "Clothing", weight_grams=100))
    return pack_list


def test_changing_an_entry_answers_with_its_row_category_and_summary_only(signed_in, forty):
    # Every click sent back the whole editor: about 90 KB for 40 Entries.
    entry = forty.entries.first()

    response = signed_in.post(f"/lists/{forty.pk}/entries/{entry.pk}/", {"quantity": "3"}, **HX)

    html = response.content.decode()
    assert html.count('id="entry-') == 1 and f'<tr id="entry-{entry.pk}"' in html and "3 × 100 g" in html
    assert f'id="cat-{entry.gear_item.category_id}" hx-swap-oob="true"' in html and "2.20 kg" in html
    assert 'id="editor-summary"' in html and 'name="gear_item"' not in html
    assert len(html) < 15_000


def test_removing_an_entry_updates_its_category_or_removes_it_once_empty(signed_in, pack_list, make_item):
    tent, stakes = (pack_list.entries.create(gear_item=make_item(n, "Shelter", weight_grams=g))
                    for n, g in (("Tent", 800), ("Stakes", 100)))
    quilt = pack_list.entries.create(gear_item=make_item("Quilt", "Sleep System", weight_grams=600))
    url = f"/lists/{pack_list.pk}/entries/"

    stakes_gone = signed_in.post(f"{url}{stakes.pk}/remove/", **HX).content.decode()
    quilt_gone = signed_in.post(f"{url}{quilt.pk}/remove/", **HX).content.decode()
    last_gone = signed_in.post(f"{url}{tent.pk}/remove/", **HX).content.decode()

    assert 'id="entry-' not in stakes_gone and f'id="cat-{tent.gear_item.category_id}" hx-swap-oob="true"' in stakes_gone
    assert f'<tr id="cat-{quilt.gear_item.category_id}" hx-swap-oob="delete">' in quilt_gone
    assert '<tbody id="entry-rows" hx-swap-oob="true">' in last_gone and "No Entries yet" in last_gone


def test_without_htmx_every_action_still_answers_with_the_whole_page(signed_in, pack_list, make_item):
    entry = pack_list.entries.create(gear_item=make_item(weight_grams=794))

    html = signed_in.post(f"/lists/{pack_list.pk}/entries/{entry.pk}/", {"way": "worn"}).content.decode()

    assert "<html" in html and 'id="editor"' in html and "Add gear" in html


def test_totals_split_base_worn_consumable_and_base_by_category(hiker, pack_list, make_item):
    tent = make_item("Tent", "Shelter", weight_grams=794)
    stakes = make_item("Stake", "Shelter", weight_grams=13)
    quilt = make_item("Quilt", "Sleep System", weight_grams=650)
    shell = make_item("Houdini", "Clothing", weight_grams=102)
    food = make_item("Food", "Food", weight_grams=750)
    pack_list.entries.create(gear_item=tent)
    pack_list.entries.create(gear_item=stakes, quantity=6)
    pack_list.entries.create(gear_item=quilt)
    pack_list.entries.create(gear_item=shell, worn=True)
    pack_list.entries.create(gear_item=food, quantity=3, consumable=True)

    s = summarize(pack_list.entries.select_related("gear_item__category"))

    assert (s.base, s.worn, s.consumable, s.total) == (794 + 78 + 650, 102, 2250, 794 + 78 + 650 + 102 + 2250)
    assert [(c.name, g) for c, g in s.by_category] == [("Shelter", 872), ("Sleep System", 650)]
    assert s.category_bars[0]["width"] == 100
    assert s.category_bars[0]["share"] == round(100 * 872 / 1522)


def test_editor_page_shows_groups_totals_and_warns_about_retired_gear(signed_in, pack_list, make_item):
    jetboil = make_item("Jetboil", "Kitchen", weight_grams=371)
    pack_list.entries.create(gear_item=jetboil)
    jetboil.status = "retired"
    jetboil.save()

    html = signed_in.get(f"/lists/{pack_list.pk}/").content.decode()

    assert "is-retired-entry" in html and "You retired this Gear Item" in html
    assert "Base Weight by Category" in html
    assert "371 g" in html  # still counted


def test_duplicating_copies_entries(signed_in, hiker, pack_list, make_item):
    pack_list.entries.create(gear_item=make_item("Food", "Food"), quantity=3, consumable=True)

    response = signed_in.post(f"/lists/{pack_list.pk}/duplicate/")

    copy = hiker.pack_lists.get(name="Summer 3-day solo (copy)")
    assert response.url == f"/lists/{copy.pk}/"
    assert [(e.quantity, e.consumable) for e in copy.entries.all()] == [(3, True)]


def test_renaming_and_deleting(signed_in, hiker, pack_list):
    signed_in.post(f"/lists/{pack_list.pk}/", {"name": "Summer solo", "description": ""})
    pack_list.refresh_from_db()
    assert pack_list.name == "Summer solo"

    signed_in.post(f"/lists/{pack_list.pk}/delete/")
    assert not PackList.objects.filter(pk=pack_list.pk).exists()


def test_other_users_lists_and_gear_are_off_limits(signed_in, client, other, pack_list, make_item):
    theirs = make_item("Their tent", owner=other)
    entry = pack_list.entries.create(gear_item=make_item("Mine"))

    assert signed_in.post(f"/lists/{pack_list.pk}/entries/", {"gear_item": theirs.pk}, **HX).status_code == 404
    client.force_login(other)
    assert client.get(f"/lists/{pack_list.pk}/").status_code == 404
    assert client.post(f"/lists/{pack_list.pk}/entries/{entry.pk}/", {"quantity": 9}, **HX).status_code == 404
    assert client.post(f"/lists/{pack_list.pk}/entries/{entry.pk}/remove/", **HX).status_code == 404
    assert client.post(f"/lists/{pack_list.pk}/duplicate/").status_code == 404
    assert PackListEntry.objects.filter(pk=entry.pk).exists()


def test_tooltips_carry_names_as_plain_text(signed_in, hiker, pack_list, make_item):
    """The tooltip script sets textContent, so a name only has to be escaped like any attribute."""
    cat = hiker.categories.get(name="Misc")
    cat.name = '<img src=x onerror=alert(1)>'
    cat.save()
    pack_list.entries.create(gear_item=make_item("Thing", cat.name, weight_grams=5))

    html = signed_in.get(f"/lists/{pack_list.pk}/").content.decode()

    assert "<img src=x" not in html
    assert 'data-tip-title="&lt;img src=x onerror=alert(1)&gt;"' in html


def test_a_huge_quantity_is_capped(signed_in, pack_list, make_item):
    entry = pack_list.entries.create(gear_item=make_item("Stake", weight_grams=13))

    response = signed_in.post(f"/lists/{pack_list.pk}/entries/{entry.pk}/", {"quantity": str(10**30)}, **HX)

    entry.refresh_from_db()
    assert response.status_code == 200 and entry.quantity == 9999


@pytest.mark.parametrize("gear_item", ["abc", "²", "9" * 30, ""])
def test_adding_an_entry_with_a_gear_item_that_is_not_an_id_is_not_found(signed_in, pack_list, gear_item):
    response = signed_in.post(f"/lists/{pack_list.pk}/entries/", {"gear_item": gear_item}, **HX)

    assert response.status_code == 404
