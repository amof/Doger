"""Ticket 13: Planned Treks and the packing checklist."""

import pytest

from packing.models import Trek

pytestmark = pytest.mark.django_db
HX = {"HTTP_HX_REQUEST": "true"}


def new_trek(client, **overrides):
    data = {"name": "Eychauda loop", "start_date": "2026-07-12", "end_date": "2026-07-14", "distance_km": "48"}
    return client.post("/treks/", {**data, **overrides})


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


def test_starting_a_trek_from_a_pack_list_copies_its_entries(signed_in, hiker, summer):
    response = new_trek(signed_in, source=summer.pk)

    trek = hiker.treks.get()
    assert response.url == f"/treks/{trek.pk}/"
    assert (trek.status, trek.nights, trek.source_pack_list) == ("planned", 2, summer)
    copied = sorted((e.gear_item.name, e.quantity, e.worn, e.consumable) for e in trek.entries.all())
    assert copied == [("Food", 3, False, True), ("Socks", 1, True, False), ("Socks", 2, False, False), ("X-Mid 1", 1, False, False)]


def test_retired_gear_is_not_copied_and_the_user_is_told(signed_in, hiker, summer):
    response = new_trek(signed_in, source=summer.pk)

    assert not hiker.treks.get().entries.filter(gear_item__name="Jetboil").exists()
    page = signed_in.get(response.url).content.decode()
    assert "Retired gear was not copied: Jetboil." in page


def test_trek_and_pack_list_are_independent_after_the_copy(signed_in, hiker, summer, make_item):
    new_trek(signed_in, source=summer.pk)
    trek = hiker.treks.get()

    summer.entries.create(gear_item=make_item("Pillow", "Sleep System"))
    trek.entries.filter(gear_item__name="X-Mid 1").delete()

    assert summer.entries.filter(gear_item__name="X-Mid 1").exists()
    assert not trek.entries.filter(gear_item__name="Pillow").exists()


def test_a_trek_can_start_empty(signed_in, hiker):
    new_trek(signed_in)

    trek = hiker.treks.get()
    assert trek.source_pack_list is None and not trek.entries.exists()


def test_a_trek_cannot_end_before_it_starts(signed_in, hiker):
    response = new_trek(signed_in, start_date="2026-07-14", end_date="2026-07-12")

    assert "end_date" in response.context["form"].errors
    assert not hiker.treks.exists()


def test_the_new_trek_form_can_be_prefilled_from_a_pack_list(signed_in, summer):
    form = signed_in.get(f"/treks/?from={summer.pk}").context["form"]

    assert form.initial["name"] == "Summer 3-day solo" and form.initial["source"] == summer


def test_treks_page_lists_planned_and_done(signed_in, hiker):
    new_trek(signed_in, name="Next week")
    new_trek(signed_in, name="Last summer")
    hiker.treks.filter(name="Last summer").update(status="done")

    context = signed_in.get("/treks/").context

    assert [t.name for t in context["planned"]] == ["Next week"]
    assert [t.name for t in context["done"]] == ["Last summer"]


def test_checklist_saves_packed_state_and_shows_progress(signed_in, hiker, summer):
    new_trek(signed_in, source=summer.pk)
    trek = hiker.treks.get()
    tent = trek.entries.get(gear_item__name="X-Mid 1")

    response = signed_in.post(f"/treks/{trek.pk}/packed/{tent.pk}/", **HX)

    tent.refresh_from_db()
    assert tent.packed
    html = response.content.decode()
    assert html.lstrip().startswith('<div id="checklist">')
    assert "1 of 4 packed" in html
    signed_in.post(f"/treks/{trek.pk}/packed/{tent.pk}/", **HX)
    tent.refresh_from_db()
    assert not tent.packed


def test_checklist_page_shows_entries_base_weight_and_total(signed_in, hiker, summer):
    new_trek(signed_in, source=summer.pk)
    trek = hiker.treks.get()

    html = signed_in.get(f"/treks/{trek.pk}/").content.decode()

    assert "0 of 4 packed" in html
    assert "Base Weight <b class=\"num\">934 g</b>" in html  # 794 + 2 × 70
    assert "Edit Entries" in html


def test_trek_entries_are_edited_like_a_pack_lists(signed_in, hiker, make_item):
    new_trek(signed_in)
    trek = hiker.treks.get()
    quilt = make_item("Quilt", "Sleep System", weight_grams=650)

    assert signed_in.get(f"/treks/{trek.pk}/entries/").status_code == 200
    signed_in.post(f"/treks/{trek.pk}/entries/add/", {"gear_item": quilt.pk}, **HX)
    entry = trek.entries.get()
    signed_in.post(f"/treks/{trek.pk}/entries/add/{entry.pk}/", {"toggle": "worn"}, **HX)
    entry.refresh_from_db()
    assert entry.worn
    signed_in.post(f"/treks/{trek.pk}/entries/add/{entry.pk}/remove/", **HX)
    assert not trek.entries.exists()


def test_editing_trek_details(signed_in, hiker):
    new_trek(signed_in)
    trek = hiker.treks.get()

    signed_in.post(f"/treks/{trek.pk}/", {"name": "Eychauda", "start_date": "2026-07-12", "end_date": "2026-07-15",
                                          "distance_km": "52.5", "notes": "Windy"})

    trek.refresh_from_db()
    assert (trek.name, trek.nights, str(trek.distance_km), trek.notes) == ("Eychauda", 3, "52.5", "Windy")


def test_deleting_a_trek(signed_in, hiker):
    new_trek(signed_in)
    trek = hiker.treks.get()

    signed_in.post(f"/treks/{trek.pk}/delete/")

    assert not Trek.objects.exists()


def test_another_users_treks_are_off_limits(signed_in, client, hiker, other, summer):
    new_trek(signed_in, source=summer.pk)
    trek = hiker.treks.get()
    entry = trek.entries.first()
    client.force_login(other)

    assert client.get(f"/treks/{trek.pk}/").status_code == 404
    assert client.post(f"/treks/{trek.pk}/packed/{entry.pk}/", **HX).status_code == 404
    assert client.post(f"/treks/{trek.pk}/entries/add/{entry.pk}/remove/", **HX).status_code == 404
    assert client.post("/treks/", {"name": "x", "start_date": "2026-01-01", "end_date": "2026-01-01",
                                   "source": summer.pk}).status_code == 200  # someone else's list is not offered
    assert not other.treks.exists()


@pytest.mark.parametrize("source", ["abc", "²", "9" * 30])
def test_a_new_trek_form_from_something_that_is_not_a_pack_list_starts_empty(signed_in, source):
    response = signed_in.get(f"/treks/?from={source}")

    assert response.status_code == 200 and not response.context["form"].initial.get("source")
