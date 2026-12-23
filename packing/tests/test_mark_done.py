"""Ticket 14: marking a Trek Done."""

import datetime

import pytest

from packing.models import Trek

pytestmark = pytest.mark.django_db
HX = {"HTTP_HX_REQUEST": "true"}


@pytest.fixture
def trek(hiker, make_item):
    t = Trek.objects.create(owner=hiker, name="Eychauda", start_date=datetime.date(2026, 7, 12),
                            end_date=datetime.date(2026, 7, 14))
    t.entries.create(gear_item=make_item("X-Mid 1", weight_grams=794))
    t.entries.create(gear_item=make_item("Food", "Food", weight_grams=750), quantity=3, consumable=True)
    return t


@pytest.fixture
def dream(trek, make_item):
    item = make_item("Arc Haul Ultra", "Pack", weight_grams=595, status="wishlist")
    trek.entries.create(gear_item=item)
    return item


def done(client, trek, **extra):
    return client.post(f"/treks/{trek.pk}/done/", {"end_date": "2026-07-14", "distance_km": "48", **extra})


def test_marking_done_freezes_weights_and_records_end_and_distance(signed_in, trek):
    response = done(signed_in, trek, end_date="2026-07-15")

    trek.refresh_from_db()
    assert response.url == f"/treks/{trek.pk}/"
    assert trek.status == "done" and trek.done_at
    assert (trek.end_date, str(trek.distance_km), trek.nights) == (datetime.date(2026, 7, 15), "48.0", 3)
    assert sorted(e.frozen_weight_grams for e in trek.entries.all()) == [750, 794]


def test_later_gear_edits_do_not_change_a_done_trek(signed_in, hiker, trek):
    done(signed_in, trek)
    tent = hiker.gear_items.get(name="X-Mid 1")
    tent.weight_grams = 700
    tent.save()

    entry = trek.entries.get(gear_item=tent)
    assert entry.weight_grams() == 794
    html = signed_in.get(f"/treks/{trek.pk}/").content.decode()
    assert "794 g" in html and "Weights frozen on" in html


def test_wishlist_items_must_be_resolved_first(signed_in, trek, dream):
    response = done(signed_in, trek)

    trek.refresh_from_db()
    assert response.status_code == 400
    assert trek.status == "planned"
    assert "you bought it, or remove it" in response.content.decode()


def test_i_bought_it_makes_the_gear_owned(signed_in, trek, dream):
    done(signed_in, trek, **{f"resolve_{dream.pk}": "owned"})

    dream.refresh_from_db()
    assert dream.status == "owned"
    assert trek.entries.filter(gear_item=dream).get().frozen_weight_grams == 595


def test_remove_takes_the_wishlist_gear_out_of_the_trek(signed_in, trek, dream):
    done(signed_in, trek, **{f"resolve_{dream.pk}": "remove"})

    dream.refresh_from_db()
    assert dream.status == "wishlist"
    assert not trek.entries.filter(gear_item=dream).exists()


def test_end_date_cannot_be_before_the_start(signed_in, trek):
    response = done(signed_in, trek, end_date="2026-07-01")

    trek.refresh_from_db()
    assert response.status_code == 400 and trek.status == "planned"


def test_a_done_trek_cannot_be_packed_edited_or_marked_done_again(signed_in, trek):
    done(signed_in, trek)
    entry = trek.entries.first()

    assert signed_in.post(f"/treks/{trek.pk}/packed/{entry.pk}/", **HX).status_code == 404
    assert signed_in.post(f"/treks/{trek.pk}/entries/add/{entry.pk}/remove/", **HX).status_code == 403
    assert signed_in.get(f"/treks/{trek.pk}/entries/").url == f"/treks/{trek.pk}/"
    assert done(signed_in, trek).status_code == 404


def test_done_trek_dates_stay_fixed_but_notes_can_be_written(signed_in, trek):
    done(signed_in, trek)

    signed_in.post(f"/treks/{trek.pk}/", {"name": "Eychauda", "start_date": "2020-01-01", "end_date": "2020-01-09",
                                          "notes": "Cold night at the lake"})

    trek.refresh_from_db()
    assert trek.notes == "Cold night at the lake"
    assert trek.start_date == datetime.date(2026, 7, 12)


def test_done_page_shows_frozen_totals(signed_in, trek):
    done(signed_in, trek)

    html = signed_in.get(f"/treks/{trek.pk}/").content.decode()

    assert "Total pack weight" in html and "3.04 kg" in html  # 794 + 3 × 750
    assert "Mark Done" not in html


def test_the_dialog_lists_wishlist_items_to_resolve(signed_in, trek, dream):
    html = signed_in.get(f"/treks/{trek.pk}/").content.decode()

    assert f'name="resolve_{dream.pk}"' in html and "I bought it" in html


def test_only_the_owner_can_mark_it_done(client, other, trek):
    client.force_login(other)

    assert done(client, trek).status_code == 404


def test_wishlist_gear_removed_the_day_a_trek_starts_does_not_come_back(signed_in, hiker, pack_list, make_trek, make_item):
    """A day hike marked Done the same evening still follows its list: "I bought it" had it take the list's Entries again."""
    mug, tent = make_item("A mug", "Kitchen", status="wishlist"), make_item("Z tent", status="wishlist")
    for item in (mug, tent):
        pack_list.entries.create(gear_item=item)
    trek = make_trek(start=0, nights=0, source=pack_list, gear=[mug, tent])

    done(signed_in, trek, end_date=trek.end_date.isoformat(), **{f"resolve_{mug.pk}": "remove", f"resolve_{tent.pk}": "owned"})

    trek.refresh_from_db()
    assert trek.is_done and [e.gear_item for e in trek.entries.all()] == [tent]
