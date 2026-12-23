"""Changing a Pack List from the sheet beside it: adding gear, how an Entry is taken, Swaps, and what rows say."""

import json

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

pytestmark = pytest.mark.django_db
HX = {"HTTP_HX_REQUEST": "true"}


def events(response):
    return json.loads(response["HX-Trigger"])


def page(client, url):
    return client.get(url).content.decode()


@pytest.fixture
def tent(make_item):
    return make_item("Lunar Solo", weight_grams=852)


def test_every_row_opens_its_gear_item(signed_in, pack_list, tent, make_trek):
    pack_list.entries.create(gear_item=tent)
    done, back, ahead = (make_trek(name, start, source=pack_list, gear=[tent], status=status)
                         for name, start, status in (("A", -30, "done"), ("B", -9, "planned"), ("C", 9, "planned")))

    for url in (f"/lists/{pack_list.pk}/", *(f"/treks/{t.pk}/" for t in (done, back, ahead))):
        html = page(signed_in, url)
        assert f'data-sheet href="/gear/{tent.pk}/"' in html, url
    assert f'data-from="list-{pack_list.pk}"' in page(signed_in, f"/lists/{pack_list.pk}/")
    assert f'data-from="trek-{back.pk}"' in page(signed_in, f"/treks/{back.pk}/")


def test_statistics_and_comparisons_lead_to_the_gear_too(signed_in, hiker, pack_list, tent, make_item):
    pin = make_item("Pin", weight_grams=3)
    lighter = make_item("Tarp", weight_grams=300, replaces=tent)
    for item in (tent, pin):
        pack_list.entries.create(gear_item=item)
    winter = hiker.pack_lists.create(name="Winter")

    statistics = page(signed_in, f"/lists/{pack_list.pk}/stats/")
    compared = page(signed_in, f"/lists/compare/?from={pack_list.pk}&to={winter.pk}")

    for item in (tent, pin, lighter):
        assert f'data-sheet href="/gear/{item.pk}/"' in statistics
    for item in (tent, pin):
        assert f'data-sheet href="/gear/{item.pk}/"' in compared


# ---------- adding ----------

def test_the_gear_to_add_leaves_out_retired_gear_and_marks_what_is_there(signed_in, pack_list, tent, make_item, other):
    make_item("Old tent", status="retired")
    make_item("Their tent", owner=other)
    make_item("Dream", "Pack", status="wishlist")
    pack_list.entries.create(gear_item=tent)

    html = page(signed_in, f"/lists/{pack_list.pk}/entries/new/")

    assert "<html" not in html and "Old tent" not in html and "Their tent" not in html
    assert html.count("data-adds") == 2 and html.count("already in this list") == 1 and "Wishlist" in html


def test_adding_says_so_to_the_sheet(signed_in, pack_list, tent):
    response = signed_in.post(f"/lists/{pack_list.pk}/entries/", {"gear_item": tent.pk}, **HX)

    assert "doger:entries" in events(response)


def test_gear_is_added_to_a_trek_that_left_but_not_to_one_that_follows_its_list(signed_in, pack_list, tent, make_trek):
    left, ahead, done = (make_trek(start=n, source=pack_list, status=s) for n, s in ((-9, "planned"), (9, "planned"), (-9, "done")))

    assert f'hx-post="/treks/{left.pk}/entries/add/"' in page(signed_in, f"/treks/{left.pk}/entries/new/")
    assert signed_in.get(f"/treks/{ahead.pk}/entries/new/").status_code == 403
    assert signed_in.get(f"/treks/{done.pk}/entries/new/").status_code == 403


def test_another_users_list_is_not_found(client, other, pack_list):
    client.force_login(other)

    assert client.get(f"/lists/{pack_list.pk}/entries/new/").status_code == 404


# ---------- changing ----------

def test_a_change_and_a_removal_say_so_to_the_sheet(signed_in, pack_list, tent):
    entry = pack_list.entries.create(gear_item=tent)
    url = f"/lists/{pack_list.pk}/entries/{entry.pk}/"

    assert "doger:entries" in events(signed_in.post(url, {"way": "worn"}, **HX))
    removed = events(signed_in.post(f"{url}remove/", **HX))
    assert "doger:entries" in removed and removed["doger:snackbar"]["undo"]


def test_the_summary_comes_apart_from_the_rows(signed_in, pack_list, tent):
    """Its table of Categories came after table rows: the browser took its rows for Entries, and showed them among them."""
    entry = pack_list.entries.create(gear_item=tent)
    url = f"/lists/{pack_list.pk}/entries/"

    answers = [signed_in.post(url, {"gear_item": tent.pk}, **HX), signed_in.post(f"{url}{entry.pk}/", {"way": "worn"}, **HX),
               signed_in.post(f"{url}{entry.pk}/remove/", **HX)]

    for answer in answers:
        assert '<template><div id="editor-summary"' in answer.content.decode()


def test_from_the_page_of_a_gear_item_only_the_event_comes_back(signed_in, pack_list, tent):
    response = signed_in.post(f"/lists/{pack_list.pk}/entries/", {"gear_item": tent.pk, "elsewhere": "1"}, **HX)

    assert response.status_code == 204 and "doger:entries" in events(response) and pack_list.entries.count() == 1


def test_a_swap_from_the_sheet_changes_the_list_in_place_with_undo(signed_in, pack_list, tent, make_item):
    lighter = make_item("Tarp", weight_grams=300, replaces=tent)
    entry = pack_list.entries.create(gear_item=tent)

    response = signed_in.post(f"/lists/{pack_list.pk}/stats/swap/{entry.pk}/", {"gear_item": lighter.pk}, **HX)

    html = response.content.decode()
    assert '<tbody id="entry-rows">' in html and "Tarp" in html and "Lunar Solo" not in html
    assert events(response)["doger:snackbar"]["text"] == "Swapped Lunar Solo for Tarp."
    signed_in.post(events(response)["doger:snackbar"]["undo"], **HX)
    entry.refresh_from_db()
    assert entry.gear_item == tent


# ---------- what rows say ----------

def test_a_row_names_the_swap_that_saves_the_most(signed_in, pack_list, tent, make_item):
    make_item("X-Mid", weight_grams=794, replaces=tent)
    make_item("Tarp", weight_grams=352, replaces=tent)
    pack_list.entries.create(gear_item=tent)

    html = page(signed_in, f"/lists/{pack_list.pk}/")

    assert "Tarp would save 500 g" in html and "X-Mid would save" not in html


def test_a_row_says_what_often_stays_in_the_pack(signed_in, pack_list, tent, make_trek):
    pack_list.entries.create(gear_item=tent)
    for n in (1, 2):
        make_trek(start=-9 * n, source=pack_list, gear=[tent]).entries.update(unused=True)

    assert "Not used on 2 of 2 Treks" in page(signed_in, f"/lists/{pack_list.pk}/")


def test_the_page_makes_as_many_queries_for_2_entries_as_for_20(signed_in, pack_list, make_item):
    def queries():
        with CaptureQueriesContext(connection) as captured:
            signed_in.get(f"/lists/{pack_list.pk}/")
            signed_in.get(f"/lists/{pack_list.pk}/entries/new/")
        return len(captured)

    for n in range(2):
        pack_list.entries.create(gear_item=make_item(f"Item {n}"))
    few = queries()
    for n in range(18):
        pack_list.entries.create(gear_item=make_item(f"Thing {n}"))

    assert queries() == few


# ---------- the Share Link of a Trek ----------

def test_sharing_a_trek_from_its_page_swaps_the_box(signed_in, make_trek):
    trek = make_trek()

    html = signed_in.post(f"/treks/{trek.pk}/share/", {"share": "on"}, **HX).content.decode()

    trek.refresh_from_db()
    assert 'id="share-box"' in html and trek.share_url in html and "your packing checklist" in html


# ---------- a Planned Trek without a Pack List ----------

def test_the_entries_of_a_planned_trek_without_a_list_are_changed_in_the_sheet(signed_in, tent, make_trek):
    trek = make_trek(start=9, gear=[tent])
    entry = trek.entries.get()

    assert f'data-from="trek-{trek.pk}"' in page(signed_in, f"/treks/{trek.pk}/entries/")
    sheet = page(signed_in, f"/gear/{tent.pk}/sheet/?from=trek-{trek.pk}")

    assert f'hx-post="/treks/{trek.pk}/entries/add/{entry.pk}/remove/"' in sheet


def test_from_its_checklist_which_has_no_rows_to_swap_they_are_only_shown(signed_in, tent, make_trek):
    trek = make_trek(start=9, gear=[tent])

    assert f'data-from="checklist-{trek.pk}"' in page(signed_in, f"/treks/{trek.pk}/")
    sheet = page(signed_in, f"/gear/{tent.pk}/sheet/?from=checklist-{trek.pk}")

    assert "In Queyras" in sheet and "entries/add/" not in sheet
