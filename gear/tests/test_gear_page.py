"""The Gear page: searching, ordering, changing several Gear Items at once, and wishes that arrive."""

import datetime
import json
from decimal import Decimal

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from gear.models import GearItem, Label
from packing import contents
from packing.models import PackList, Trek

pytestmark = pytest.mark.django_db
HTMX = {"HX-Request": "true"}


def names(response):
    return [i.name for g in response.context["groups"] for i in g.items]


def change(client, *items, **data):
    return client.post("/gear/change/", {"items": ",".join(str(i.pk) for i in items), **data}, headers=HTMX)


def snackbar(response):
    return json.loads(response["HX-Trigger"])["doger:snackbar"]


def undo(client, response):
    return client.post(snackbar(response)["undo"], headers=HTMX)


def years_ago(n, days=0):
    today = timezone.localdate()
    return datetime.date(today.year - n, today.month, min(today.day, 28)) - datetime.timedelta(days=days)


# ---------- what is shown ----------

def test_a_search_ignores_case_and_accents_and_looks_at_labels_and_notes(signed_in, hiker, make_item):
    make_item("Réchaud", "Kitchen").labels.add(Label.objects.create(owner=hiker, name="été"))
    make_item("Tarp", notes="Écru, 2023")

    assert names(signed_in.get("/gear/?q=RECHAUD")) == ["Réchaud"]
    assert names(signed_in.get("/gear/?q=ete")) == ["Réchaud"]
    assert names(signed_in.get("/gear/?q=ecru")) == ["Tarp"]


def test_a_search_says_when_retired_gear_matches_too(signed_in, make_item):
    make_item("Old tarp", status="retired")
    make_item("Tarp")

    page = signed_in.get("/gear/?q=tarp")

    assert names(page) == ["Tarp"]
    assert "1 Retired Gear Item matches too." in page.content.decode()
    assert "matches too" not in signed_in.get("/gear/").content.decode()


def test_wishes_come_last_in_their_category_and_do_not_weigh(signed_in, make_item):
    make_item("Wish", weight_grams=500, status="wishlist")
    make_item("Zpacks", weight_grams=600)

    page = signed_in.get("/gear/")

    assert names(page) == ["Zpacks", "Wish"]
    assert page.context["groups"][0].weight_grams == 600
    assert "1 on Wishlist" in page.content.decode()


def test_orders(signed_in, make_item):
    make_item("B", weight_grams=10, quantity_owned=8, price=Decimal("5"), purchase_date=years_ago(2))
    make_item("a", "Kitchen", weight_grams=50, purchase_date=years_ago(9))
    make_item("C", "Pack", weight_grams=20, price=Decimal("90"))

    def order(sort):
        return "".join(names(signed_in.get(f"/gear/?sort={sort}")))

    assert order("weight") == "BaC" and order("-weight") == "CaB"
    assert order("name") == "aBC" and order("-name") == "CBa"
    assert order("price") == "CBa" and order("age") == "aBC"
    assert order("nonsense") == order("category") == order("-category") == "BCa"


def test_the_wishlist_is_one_grid_that_a_category_filters(signed_in, hiker, make_item):
    make_item("Tent", status="wishlist")
    make_item("Pot", "Kitchen", status="wishlist")
    kitchen = hiker.categories.get(name="Kitchen")

    page = signed_in.get("/gear/?status=wishlist")
    assert len(page.context["groups"]) == 1
    line = next(x for x in page.context["overview"].lines if x.category == kitchen)

    filtered = signed_in.get(f"/gear/{line.link}")
    assert names(filtered) == ["Pot"]
    assert len(filtered.context["overview"].lines) == 2  # the other ones stay within reach


def test_age(make_item):
    assert make_item("a").age is None
    assert make_item("b", purchase_date=years_ago(3)).age == 3
    assert make_item("c", purchase_date=years_ago(3, days=-1)).age == 2
    assert make_item("d", purchase_date=timezone.localdate() + datetime.timedelta(days=9)).age == 0


def test_retired_gear_shows_when_it_was_bought_and_a_wish_no_age(signed_in, make_item):
    make_item("Tent", purchase_date=datetime.date(2015, 4, 23), status="retired")
    make_item("Dream", purchase_date=datetime.date(2015, 4, 23), status="wishlist")

    assert "Bought 2015" in signed_in.get("/gear/?status=retired").content.decode()
    assert "year" not in signed_in.get("/gear/?status=wishlist").content.decode()


def test_the_list_is_remembered_and_shows_the_same_gear(signed_in, make_item):
    make_item("Tent")

    assert "<table" in signed_in.get("/gear/?view=list").content.decode()
    again = signed_in.get("/gear/")
    assert "<table" in again.content.decode() and names(again) == ["Tent"]
    assert "<table" not in signed_in.get("/gear/?view=grid").content.decode()


def test_htmx_gets_only_what_changes_and_the_address_to_show(signed_in, make_item):
    make_item("Tent")

    part = signed_in.get("/gear/?status=current&q=tent&sort=weight", headers=HTMX)
    typed = signed_in.get("/gear/?q=tent", headers={**HTMX, "HX-Trigger": "gear-search"})

    assert "<html" not in part.content.decode()
    assert part["HX-Push-Url"] == "/gear/?q=tent&sort=weight"
    assert typed["HX-Replace-Url"] == "/gear/?q=tent" and "HX-Push-Url" not in typed
    assert "HX-Request" in part["Vary"]
    assert "<html" in signed_in.get("/gear/", headers={**HTMX, "HX-History-Restore-Request": "true"}).content.decode()


def test_the_page_makes_as_many_queries_for_3_items_as_for_12(signed_in, hiker, make_item):
    label = Label.objects.create(owner=hiker, name="winter")

    def add(count):
        for n in range(count):
            item = make_item(f"{count}-{n}", replaces=hiker.gear_items.first())
            item.labels.add(label)
            hiker.pack_lists.create(name=f"{count}-{n}").entries.create(gear_item=item)

    def queries():
        with CaptureQueriesContext(connection) as captured:
            assert signed_in.get("/gear/").status_code == 200
        return len(captured)

    add(3)
    few = queries()
    add(9)
    assert queries() == few


# ---------- what is selected ----------

def test_the_selection_says_what_its_gear_shares(signed_in, hiker, make_item):
    tent, pot = make_item("Tent", weight_grams=900), make_item("Pot", "Kitchen", weight_grams=100)
    tent.labels.add(Label.objects.create(owner=hiker, name="winter"))

    page = signed_in.post("/gear/selection/", {"items": f"{tent.pk},{pot.pk}", "q": "tent"})
    selection = page.context["selection"]

    assert (selection.weight_grams, selection.category_id, selection.status, selection.hidden) == (1000, None, "owned", 1)
    assert selection.labels == [{"name": "winter", "count": 1, "checked": "mixed"}]
    assert "2 selected" in page.content.decode() and "1 not shown" in page.content.decode()


def test_one_selected_leads_to_its_page_and_its_form(signed_in, make_item):
    tent, pot = make_item("Tent"), make_item("Pot", "Kitchen")

    one = signed_in.post("/gear/selection/", {"items": tent.pk}).content.decode()
    two = signed_in.post("/gear/selection/", {"items": f"{tent.pk},{pot.pk}"}).content.decode()

    for url in (f"/gear/{tent.pk}/", f"/gear/{tent.pk}/edit/"):
        assert f'href="{url}"' in one and f'href="{url}"' not in two


def test_someone_elses_gear_cannot_be_selected_or_changed(signed_in, other, hiker, make_item):
    theirs, mine = make_item("Theirs", owner=other), make_item("Mine")

    assert "Theirs" not in signed_in.post("/gear/selection/", {"items": theirs.pk}).content.decode()
    change(signed_in, theirs, mine, to_status="retired")
    response = change(signed_in, mine, to_category=other.categories.first().pk)

    theirs.refresh_from_db()
    assert theirs.status == "owned" and response.status_code == 404


@pytest.mark.parametrize("items", ["", "abc", "1,,x", "99999999999999999999"])
def test_nonsense_ids_select_nothing(signed_in, make_item, items):
    item = make_item()
    make = signed_in.post("/gear/change/", {"items": items.replace("1", "0"), "to_status": "retired"}, headers=HTMX)

    item.refresh_from_db()
    assert make.status_code == 200 and item.status == "owned"
    assert "HX-Trigger" not in make


# ---------- changing several at once ----------

def test_moving_several_to_a_category_and_back(signed_in, hiker, make_item):
    lamp, axe, core = make_item("Lamp", "Misc"), make_item("Axe", "Pack"), make_item("Core", "Electronics")
    electronics = hiker.categories.get(name="Electronics")

    response = change(signed_in, lamp, axe, core, to_category=electronics.pk)

    assert set(electronics.gear_items.all()) == {lamp, axe, core}
    assert snackbar(response)["text"] == "Moved 2 Gear Items to Electronics."  # one was there already
    assert f'data-picked="{axe.pk},{core.pk},{lamp.pk}"' in response.content.decode()

    undone = undo(signed_in, response)
    assert undone.status_code == 204 and "doger:undone" in undone["HX-Trigger"]
    assert [GearItem.objects.get(pk=i.pk).category.name for i in (lamp, axe, core)] == ["Misc", "Pack", "Electronics"]


def test_retiring_several_says_which_are_in_a_pack_list_and_deselects_them(signed_in, hiker, make_item):
    tent, pot = make_item("Tent"), make_item("Pot", "Kitchen")
    hiker.pack_lists.create(name="Solo").entries.create(gear_item=tent)

    response = change(signed_in, tent, pot, to_status="retired")

    assert set(hiker.gear_items.filter(status="retired")) == {tent, pot}
    assert snackbar(response)["text"] == "2 Gear Items: now Retired. 1 is still in a Pack List."
    assert "data-picked" not in response.content.decode()


def test_what_a_search_hides_stays_selected_after_a_change(signed_in, make_item):
    tent, pot = make_item("Tent"), make_item("Pot", "Kitchen")

    response = change(signed_in, tent, pot, add_label="Winter Camp", q="tent")

    assert snackbar(response)["text"] == "Added #winter-camp to 2 Gear Items."
    assert f'data-picked="{pot.pk},{tent.pk}"' in response.content.decode()

    # Until a change takes it off the page for good.
    response = change(signed_in, tent, pot, to_status="retired", q="tent")
    assert "data-picked" not in response.content.decode()


def test_gear_that_loses_the_label_shown_is_deselected(signed_in, hiker, make_item):
    tent = make_item("Tent")
    tent.labels.add(Label.objects.create(owner=hiker, name="winter"))

    response = change(signed_in, tent, remove_label="winter", label="winter")

    assert "data-picked" not in response.content.decode()


def test_retired_gear_leaves_the_planned_treks_and_comes_back(signed_in, hiker, make_item):
    tent = make_item("Tent")
    pack_list = hiker.pack_lists.create(name="Solo")
    soon = timezone.localdate() + datetime.timedelta(days=9)
    trek = Trek.objects.create(owner=hiker, name="Next", start_date=soon, end_date=soon, source_pack_list=pack_list)
    contents.add(pack_list, [contents.Line(tent)])
    assert trek.entries.count() == 1

    response = change(signed_in, tent, to_status="retired")
    assert trek.entries.count() == 0
    undo(signed_in, response)
    assert trek.entries.count() == 1


def test_labels_are_added_removed_and_forgotten(signed_in, hiker, make_item):
    tent, pot = make_item("Tent"), make_item("Pot", "Kitchen")

    change(signed_in, tent, pot, add_label="#Winter")
    assert set(hiker.labels.get().gear_items.all()) == {tent, pot} and hiker.labels.get().name == "winter"

    response = change(signed_in, tent, pot, remove_label="winter")
    assert not hiker.labels.exists()

    undo(signed_in, response)
    assert set(hiker.labels.get().gear_items.all()) == {tent, pot}


def test_a_change_without_a_kind_is_refused(signed_in, make_item):
    item = make_item()

    assert change(signed_in, item).status_code == 400
    assert change(signed_in, item, to_status="lost").status_code == 400
    assert signed_in.get("/gear/change/").status_code == 405


def test_undo_skips_gear_deleted_meanwhile(signed_in, hiker, make_item):
    tent, pot = make_item("Tent"), make_item("Pot", "Kitchen")
    response = change(signed_in, tent, pot, to_status="retired")
    tent.delete()

    undo(signed_in, response)

    assert hiker.gear_items.get().status == "owned"


def test_undo_without_htmx_goes_back_to_the_page(signed_in, make_item):
    response = change(signed_in, make_item(), to_status="retired")
    url = snackbar(response)["undo"]

    assert signed_in.post(url, {"next": "/gear/?q=mid"}).url == "/gear/?q=mid"


# ---------- a wish arrives ----------

@pytest.fixture
def wish(make_item):
    old = make_item("Old tent", weight_grams=900)
    return make_item("New tent", weight_grams=800, status="wishlist", replaces=old)


def test_the_window_shows_what_a_wish_changes(signed_in, hiker, wish):
    hiker.pack_lists.create(name="Solo").entries.create(gear_item=wish.replaces)

    page = " ".join(signed_in.get(f"/gear/{wish.pk}/got/").content.decode().split())

    assert "<b>100 g</b> lighter" in page and "Retire Old tent" in page and "Swap it in 1 Pack List" in page
    assert "100 g lighter than Old tent" in signed_in.get("/gear/").content.decode()


def test_a_wish_takes_the_place_of_the_old_one_and_undo_puts_all_back(signed_in, hiker, wish):
    old = wish.replaces
    solo, both, other_list = (hiker.pack_lists.create(name=n) for n in ("Solo", "Both", "Other"))
    solo.entries.create(gear_item=old, quantity=2, worn=True)
    both.entries.create(gear_item=old)
    both.entries.create(gear_item=wish)
    day = datetime.date(2026, 7, 1)
    done = Trek.objects.create(owner=hiker, name="Past", start_date=day, end_date=day, status="done", source_pack_list=solo)
    done.entries.create(gear_item=old)

    def contents():
        return {p.name: sorted((e.gear_item.name, e.quantity, e.worn) for e in p.entries.all()) for p in PackList.objects.all()}

    before = contents()
    response = signed_in.post(f"/gear/{wish.pk}/got/", {"retire": "1", "swap": "1"}, headers=HTMX)

    wish.refresh_from_db()
    old.refresh_from_db()
    assert (wish.status, old.status) == ("owned", "retired")
    assert contents() == {"Solo": [("New tent", 2, True)], "Both": [("New tent", 1, False)], "Other": []}
    assert done.entries.get().gear_item == old  # what was carried
    assert snackbar(response)["text"] == "New tent is yours. Old tent is Retired. Swapped in 2 Pack Lists."

    undo(signed_in, response)
    wish.refresh_from_db()
    old.refresh_from_db()
    assert (wish.status, old.status) == ("wishlist", "owned")
    assert contents() == before


def test_the_old_one_may_stay(signed_in, hiker, wish):
    hiker.pack_lists.create(name="Solo").entries.create(gear_item=wish.replaces)

    signed_in.post(f"/gear/{wish.pk}/got/", headers=HTMX)

    assert set(hiker.gear_items.values_list("status", flat=True)) == {"owned"}
    assert hiker.pack_lists.get().entries.get().gear_item == wish.replaces


def test_only_ones_own_wishes_arrive(signed_in, other, make_item):
    theirs = make_item("Theirs", owner=other, status="wishlist")

    assert signed_in.post(f"/gear/{theirs.pk}/got/").status_code == 404
    assert signed_in.post(f"/gear/{make_item('Mine').pk}/got/").status_code == 404
