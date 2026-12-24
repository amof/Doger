"""Treks: planned from a Pack List, which they show until they leave, then corrected and kept."""

import importlib

import pytest
from django.apps import apps
from django.db import connection
from django.test.utils import CaptureQueriesContext

from packing import contents as pack_contents
from packing.models import Trek

pytestmark = pytest.mark.django_db
HX = {"HTTP_HX_REQUEST": "true"}


@pytest.fixture
def summer(hiker, pack_list, make_item):
    pack_list.entries.create(gear_item=make_item("X-Mid 1", weight_grams=794))
    pack_list.entries.create(gear_item=make_item("Socks", "Clothing", weight_grams=70), quantity=2)
    pack_list.entries.create(gear_item=hiker.gear_items.get(name="Socks"), worn=True)
    pack_list.entries.create(gear_item=make_item("Food", "Food", weight_grams=750), quantity=3, consumable=True)
    jetboil = make_item("Jetboil", "Kitchen", weight_grams=371)
    pack_list.entries.create(gear_item=jetboil)
    jetboil.status = "retired"
    jetboil.save()
    return pack_list


@pytest.fixture
def plan(signed_in, summer, day):
    """Plan a Trek from the Pack List's page, as the dialog does."""
    def post(start=10, nights=2, source=summer, **fields):
        data = {"name": "Eychauda loop", "start_date": day(start), "end_date": day(start + nights), "distance_km": "48"}
        return signed_in.post(f"/lists/{source.pk}/treks/", {**data, **fields})
    return post


def contents(trek):
    return sorted((e.gear_item.name, e.quantity, e.worn, e.consumable) for e in trek.entries.all())


SUMMER = [("Food", 3, False, True), ("Socks", 1, True, False), ("Socks", 2, False, False), ("X-Mid 1", 1, False, False)]


# ---------- planning ----------

def test_a_planned_trek_shows_its_pack_list_without_the_retired_gear(hiker, summer, plan):
    response = plan()

    trek = hiker.treks.get()
    assert response.url == f"/treks/{trek.pk}/"
    assert (trek.status, trek.nights, trek.source_pack_list) == ("planned", 2, summer)
    assert contents(trek) == SUMMER


def test_a_trek_cannot_end_before_it_starts(hiker, plan):
    response = plan(nights=-2)

    assert "end_date" in response.context["plan_form"].errors
    assert "data-open-now" in response.content.decode()  # the dialog opens again, with the error
    assert not hiker.treks.exists()


def test_the_plan_dialog_can_be_opened_from_a_link(signed_in, summer):
    assert "data-open-now" not in signed_in.get(f"/lists/{summer.pk}/").content.decode()
    assert "data-open-now" in signed_in.get(f"/lists/{summer.pk}/?plan").content.decode()


def test_a_trek_noted_down_afterwards_starts_from_the_list_as_it_is_today(hiker, summer, plan):
    plan(start=-5)
    pack_contents.remove(summer.entries.get(gear_item__name="X-Mid 1"))

    assert contents(hiker.treks.get()) == SUMMER


# ---------- following the Pack List until it leaves ----------

def test_a_planned_trek_follows_its_list_and_keeps_its_ticks(signed_in, hiker, summer, plan, make_item):
    plan()
    trek = hiker.treks.get()
    trek.entries.filter(gear_item__name__in=["X-Mid 1", "Socks"]).update(packed=True)
    pillow = make_item("Pillow", "Sleep System")

    signed_in.post(f"/lists/{summer.pk}/entries/", {"gear_item": pillow.pk}, **HX)
    food = summer.entries.get(gear_item__name="Food")
    signed_in.post(f"/lists/{summer.pk}/entries/{food.pk}/", {"quantity": "4"}, **HX)
    tent = summer.entries.get(gear_item__name="X-Mid 1")
    signed_in.post(f"/lists/{summer.pk}/entries/{tent.pk}/remove/", **HX)

    assert contents(trek) == [("Food", 4, False, True), ("Pillow", 1, False, False), ("Socks", 1, True, False),
                              ("Socks", 2, False, False)]
    assert sorted(e.gear_item.name for e in trek.entries.filter(packed=True)) == ["Socks", "Socks"]


def test_an_entry_that_becomes_worn_keeps_its_tick(signed_in, hiker, summer, plan):
    plan()
    trek = hiker.treks.get()
    trek.entries.filter(gear_item__name="X-Mid 1").update(packed=True)
    tent = summer.entries.get(gear_item__name="X-Mid 1")

    signed_in.post(f"/lists/{summer.pk}/entries/{tent.pk}/", {"way": "worn"}, **HX)

    entry = trek.entries.get(gear_item__name="X-Mid 1")
    assert entry.worn and entry.packed


def test_gear_retired_after_planning_stays_home_until_it_is_back(hiker, summer, plan):
    plan()
    trek = hiker.treks.get()
    tent = hiker.gear_items.get(name="X-Mid 1")

    tent.status = "retired"
    tent.save()
    assert not trek.entries.filter(gear_item=tent).exists()

    tent.status = "owned"
    tent.save()
    assert trek.entries.filter(gear_item=tent).exists()


@pytest.mark.parametrize("start, follows", [(1, True), (0, True), (-1, False)])
def test_a_trek_follows_its_list_up_to_the_day_it_starts(hiker, summer, plan, start, follows):
    """The first morning included: the User may still be packing."""
    plan(start=start)
    pack_contents.remove(summer.entries.get(gear_item__name="Food"))

    assert hiker.treks.get().entries.filter(gear_item__name="Food").exists() is not follows


def test_a_done_trek_ahead_of_its_date_keeps_what_it_had(signed_in, hiker, summer, plan, day):
    plan(start=0)
    trek = hiker.treks.get()
    signed_in.post(f"/treks/{trek.pk}/done/", {"end_date": day(0)})

    for entry in summer.entries.all():
        pack_contents.remove(entry)

    assert contents(trek) == SUMMER


def test_deleting_the_pack_list_leaves_its_treks_as_they_are(signed_in, hiker, summer, plan):
    plan()

    signed_in.post(f"/lists/{summer.pk}/delete/")

    trek = hiker.treks.get()
    assert trek.source_pack_list is None and contents(trek) == SUMMER
    assert signed_in.get(f"/treks/{trek.pk}/").status_code == 200


def test_opening_a_trek_in_step_with_its_list_writes_nothing(signed_in, hiker, plan):
    """With SQLite a write waits for every other User's; reading does not."""
    plan()

    with CaptureQueriesContext(connection) as captured:
        signed_in.get(f"/treks/{hiker.treks.get().pk}/")

    assert not [q["sql"] for q in captured if q["sql"].startswith(("INSERT", "UPDATE", "DELETE", "BEGIN", "SAVEPOINT"))]


def test_the_contents_of_a_trek_that_follows_are_changed_in_its_list(signed_in, hiker, summer, plan):
    plan()
    trek = hiker.treks.get()
    entry = trek.entries.first()

    assert signed_in.get(f"/treks/{trek.pk}/entries/").url == f"/lists/{summer.pk}/"
    assert signed_in.post(f"/treks/{trek.pk}/entries/add/{entry.pk}/remove/", **HX).status_code == 403


# ---------- its page: the Pack List's, in three modes ----------

def test_the_checklist_saves_packed_state_and_shows_progress(signed_in, hiker, plan):
    plan()
    trek = hiker.treks.get()
    tent = trek.entries.get(gear_item__name="X-Mid 1")

    html = signed_in.post(f"/treks/{trek.pk}/packed/{tent.pk}/", {"packed": "on"}, **HX).content.decode()

    tent.refresh_from_db()
    assert tent.packed
    assert 'id="checklist-progress" hx-swap-oob="true"' in html and "1 of 4 packed" in html
    assert f'id="checklist-cat-{tent.gear_item.category_id}" hx-swap-oob="true">1/1<' in html
    signed_in.post(f"/treks/{trek.pk}/packed/{tent.pk}/", **HX)  # as a browser sends a box that is not ticked
    tent.refresh_from_db()
    assert not tent.packed


def test_a_tick_leaves_the_other_boxes_of_the_checklist_alone(signed_in, hiker, plan):
    """Each answer had every row, as saved by then: it took back a tick made meanwhile, and lost its answer."""
    plan()
    trek = hiker.treks.get()
    tent = trek.entries.get(gear_item__name="X-Mid 1")

    html = signed_in.post(f"/treks/{trek.pk}/packed/{tent.pk}/", {"packed": "on"}, **HX).content.decode()

    assert "<input" not in html and 'id="checklist"' not in html


def test_a_tick_says_what_it_wants_so_sent_twice_it_stays(signed_in, hiker, plan):
    plan()
    trek = hiker.treks.get()
    tent = trek.entries.get(gear_item__name="X-Mid 1")
    page = signed_in.get(f"/treks/{trek.pk}/").content.decode()

    assert 'type="checkbox" name="packed"' in page
    for _ in range(2):
        signed_in.post(f"/treks/{trek.pk}/packed/{tent.pk}/", {"packed": "on"}, **HX)

    tent.refresh_from_db()
    assert tent.packed


def test_a_planned_trek_has_the_checklist_beside_the_weights(signed_in, hiker, summer, plan):
    summer.target_base_weight_grams = 900
    summer.save()
    plan()

    html = signed_in.get(f"/treks/{hiker.treks.get().pk}/").content.decode()

    assert "0 of 4 packed" in html and "Change the list" in html
    assert '<div class="hero">934 g</div>' in html  # 794 + 2 × 70
    assert "Target 900 g · 34 g to go" in html
    assert 'id="editor"' not in html and "Not used" not in html


def test_a_trek_that_left_is_corrected_on_its_own_page(signed_in, hiker, summer, plan, make_item):
    plan(start=-5)
    trek = hiker.treks.get()
    crampons = make_item("Crampons", "Misc", weight_grams=890)

    html = signed_in.get(f"/treks/{trek.pk}/").content.decode()
    assert 'id="editor"' in html and "To mark Done" in html and 'id="checklist"' not in html
    assert signed_in.get(f"/treks/{trek.pk}/entries/").url == f"/treks/{trek.pk}/"

    signed_in.post(f"/treks/{trek.pk}/entries/add/", {"gear_item": crampons.pk}, **HX)
    entry = trek.entries.get(gear_item=crampons)
    signed_in.post(f"/treks/{trek.pk}/entries/add/{entry.pk}/", {"way": "worn"}, **HX)
    entry.refresh_from_db()
    assert entry.worn
    assert not summer.entries.filter(gear_item=crampons).exists()
    signed_in.post(f"/treks/{trek.pk}/entries/add/{entry.pk}/remove/", **HX)
    assert not trek.entries.filter(gear_item=crampons).exists()


def test_a_done_trek_is_read_only_and_says_what_changed_since(signed_in, summer, make_trek, make_item):
    trek = make_trek(source=summer, gear=[make_item("Old tent", weight_grams=1500)])
    trek.done_at = trek.created_at
    trek.save()

    html = signed_in.get(f"/treks/{trek.pk}/").content.decode()

    assert "Weights frozen on" in html and "1.50 kg" in html
    assert "− Old tent" in html and "+ X-Mid 1" in html
    assert 'id="editor"' not in html and 'id="checklist"' not in html and "Mark Done" not in html


def test_a_planned_trek_without_a_list_has_contents_of_its_own(signed_in, make_trek, make_item):
    trek = make_trek(start=10)
    quilt = make_item("Quilt", "Sleep System", weight_grams=650)

    assert "Edit Entries" in signed_in.get(f"/treks/{trek.pk}/").content.decode()
    assert signed_in.get(f"/treks/{trek.pk}/entries/").status_code == 200
    signed_in.post(f"/treks/{trek.pk}/entries/add/", {"gear_item": quilt.pk}, **HX)
    assert [e.gear_item for e in trek.entries.all()] == [quilt]


def test_editing_trek_details(signed_in, hiker, plan, day):
    plan()
    trek = hiker.treks.get()

    signed_in.post(f"/treks/{trek.pk}/", {"name": "Eychauda", "start_date": day(10), "end_date": day(13),
                                          "distance_km": "52.5", "notes": "Windy"})

    trek.refresh_from_db()
    assert (trek.name, trek.nights, str(trek.distance_km), trek.notes) == ("Eychauda", 3, "52.5", "Windy")


def test_details_with_an_error_open_again(signed_in, make_trek, day):
    trek = make_trek(start=10)

    response = signed_in.post(f"/treks/{trek.pk}/", {"name": "", "start_date": day(10), "end_date": day(12)})

    assert response.status_code == 200 and '<dialog id="edit-dialog" aria-labelledby="ed-title" data-open-now>' in response.content.decode()


def test_dates_that_are_refused_do_not_change_the_page(signed_in, summer, make_trek, day):
    # The form had put them in the Trek already: it looked as if it had left, with an editor in place of the checklist.
    trek = make_trek("Queyras", start=5, source=summer)

    context = signed_in.post(f"/treks/{trek.pk}/", {"name": "Écrins", "start_date": day(-5), "end_date": day(-9)}).context

    assert context["mode"] == "pack"
    assert (context["trek"].name, context["trek"].start_date) == ("Queyras", day(5))
    assert context["form"]["name"].value() == "Écrins" and "end_date" in context["form"].errors  # to correct them


def test_deleting_a_trek_goes_back_to_its_list(signed_in, summer, hiker, plan):
    plan()

    response = signed_in.post(f"/treks/{hiker.treks.get().pk}/delete/")

    assert response.url == f"/lists/{summer.pk}/" and not Trek.objects.exists()


def test_another_users_treks_are_off_limits(client, hiker, other, summer, plan, day):
    plan()
    trek = hiker.treks.get()
    entry = trek.entries.first()
    client.force_login(other)

    assert client.get(f"/treks/{trek.pk}/").status_code == 404
    for url in (f"packed/{entry.pk}/", f"unused/{entry.pk}/", f"entries/add/{entry.pk}/remove/", "list/", "done/"):
        assert client.post(f"/treks/{trek.pk}/{url}", **HX).status_code == 404, url
    assert client.get(f"/lists/{summer.pk}/treks/").status_code == 404
    assert client.post(f"/lists/{summer.pk}/treks/", {"name": "x", "start_date": day(1), "end_date": day(1)}).status_code == 404
    assert not other.treks.exists()


@pytest.mark.django_db(transaction=True)
def test_looking_at_the_treks_of_a_list_takes_no_write_lock(signed_in, pack_list, monkeypatch):
    from django.db import connection

    from packing.views import treks

    locked = []
    monkeypatch.setattr(treks, "story", lambda *args: locked.append(connection.in_atomic_block))

    signed_in.get(f"/lists/{pack_list.pk}/treks/")

    assert locked == [False]


# ---------- Treks without a Pack List ----------

def test_a_trek_without_a_list_is_put_in_one(signed_in, summer, make_trek, make_item):
    trek = make_trek("GR 20", gear=[make_item("Old tent")])

    assert "1 Trek without a Pack List" in signed_in.get("/treks/").content.decode()
    signed_in.post(f"/treks/{trek.pk}/list/", {"list": summer.pk})

    trek.refresh_from_db()
    assert trek.source_pack_list == summer
    assert [e.gear_item.name for e in trek.entries.all()] == ["Old tent"]  # history does not change
    assert "without a Pack List" not in signed_in.get("/treks/").content.decode()


def test_a_trek_ahead_put_in_a_list_shows_that_list_at_once(signed_in, pack_list, make_trek, make_item):
    pack_list.entries.create(gear_item=make_item("New tent"))
    trek = make_trek("GR 20", start=10, gear=[make_item("Old tent")])

    response = signed_in.post(f"/treks/{trek.pk}/list/", {"list": pack_list.pk}, follow=True)

    assert [e.gear_item.name for e in response.context["panel"].entries] == ["New tent"]


def test_a_trek_without_a_list_makes_a_new_one(signed_in, hiker, make_trek, make_item):
    sold = make_item("Sold stove", "Kitchen", status="retired")
    trek = make_trek("GR 20", gear=[make_item("Old tent"), sold])

    response = signed_in.post(f"/treks/{trek.pk}/list/", {"list": "new"})

    pack_list = hiker.pack_lists.get()
    trek.refresh_from_db()
    assert response.url == f"/lists/{pack_list.pk}/"
    assert (pack_list.name, trek.source_pack_list) == ("GR 20", pack_list)
    assert [e.gear_item.name for e in pack_list.entries.all()] == ["Old tent"]


def test_the_page_warns_that_a_trek_ahead_takes_the_contents_of_the_list(signed_in, summer, make_trek):
    warning = "A Trek that has not left yet then shows what is in that list."
    make_trek("Past")
    assert warning not in signed_in.get("/treks/").content.decode()

    make_trek("Ahead", start=10)
    assert warning in signed_in.get("/treks/").content.decode()


@pytest.mark.parametrize("target", ["", "abc", "²", "9" * 30])
def test_a_trek_is_not_put_in_something_that_is_not_a_list(signed_in, make_trek, target):
    assert signed_in.post(f"/treks/{make_trek().pk}/list/", {"list": target}).status_code == 404


def test_a_trek_is_not_put_in_someone_elses_list(signed_in, other, make_trek):
    theirs = other.pack_lists.create(name="Theirs")

    assert signed_in.post(f"/treks/{make_trek().pk}/list/", {"list": theirs.pk}).status_code == 404


# ---------- upgrading ----------

def test_the_migration_keeps_what_was_changed_in_planned_treks(hiker, summer, plan, make_trek, make_item):
    """They were copies, free to change; following their list would have thrown the changes away."""
    plan(name="As the list")
    changed = make_trek("Changed", start=10, source=summer, gear=[make_item("Crampons", "Misc")])
    gone = make_trek("Gone", source=summer, gear=[hiker.gear_items.get(name="Crampons")])

    importlib.import_module("packing.migrations.0006_trek_entry_unused").keep_the_contents_of_planned_treks(apps, None)

    changed.refresh_from_db()
    gone.refresh_from_db()
    assert hiker.treks.get(name="As the list").source_pack_list == summer
    assert changed.source_pack_list is None and contents(changed) == [("Crampons", 1, False, False)]
    assert gone.source_pack_list == summer
