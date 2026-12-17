"""What was carried but not used: marked on a Trek, counted on its Pack List's statistics page."""

import re

import pytest

from packing.statistics import pack_list_statistics

pytestmark = pytest.mark.django_db
HX = {"HTTP_HX_REQUEST": "true"}


@pytest.fixture
def gear(pack_list, make_item):
    g = {name: make_item(name, category, weight_grams=w) for name, category, w in [
        ("Tent", "Shelter", 800), ("Stove", "Kitchen", 300), ("Rain jacket", "Clothing", 400), ("Camera", "Electronics", 500)]}
    for name in ("Tent", "Stove", "Rain jacket"):
        pack_list.entries.create(gear_item=g[name])
    return g


@pytest.fixture
def outing(pack_list, gear, make_trek):
    """A Done Trek of the list that carried these, some of them not used."""
    weeks = iter(range(1, 100))

    def make(*carried, unused=(), **fields):
        trek = make_trek(start=-7 * next(weeks), gear=[gear[n] for n in carried], **{"source": pack_list, **fields})
        trek.entries.filter(gear_item__name__in=unused).update(unused=True)
        return trek
    return make


def found(pack_list):
    return [(u.entry.gear_item.name, u.times, u.treks) for u in pack_list_statistics(pack_list).unused]


@pytest.mark.parametrize("status", ["planned", "done"])
def test_an_entry_is_marked_once_the_trek_has_left(signed_in, gear, make_trek, status):
    trek = make_trek(status=status, gear=[gear["Tent"]])
    entry = trek.entries.get()
    url = f"/treks/{trek.pk}/unused/{entry.pk}/"
    assert url in signed_in.get(f"/treks/{trek.pk}/").content.decode()

    assert 'aria-pressed="true"' in signed_in.post(url, **HX).content.decode()
    entry.refresh_from_db()
    assert entry.unused
    assert 'aria-pressed="false"' in signed_in.post(url, **HX).content.decode()
    entry.refresh_from_db()
    assert not entry.unused


def test_nothing_is_marked_before_the_trek_leaves(signed_in, gear, make_trek):
    trek = make_trek(start=10, gear=[gear["Tent"]])

    assert signed_in.post(f"/treks/{trek.pk}/unused/{trek.entries.get().pk}/", **HX).status_code == 404


def test_the_mark_survives_correcting_the_entry_and_marking_done(signed_in, gear, make_trek, day):
    trek = make_trek(status="planned", gear=[gear["Tent"]])
    entry = trek.entries.get()
    signed_in.post(f"/treks/{trek.pk}/unused/{entry.pk}/", **HX)

    signed_in.post(f"/treks/{trek.pk}/entries/add/{entry.pk}/", {"quantity": "2"}, **HX)
    signed_in.post(f"/treks/{trek.pk}/done/", {"end_date": day(-8)})

    entry.refresh_from_db()
    assert (entry.quantity, entry.unused, entry.frozen_weight_grams) == (2, True, 800)


def test_not_used_at_least_twice_and_half_of_the_times(pack_list, outing):
    outing("Tent", "Stove", "Rain jacket", unused=["Rain jacket", "Stove"])
    assert found(pack_list) == []  # once says little

    outing("Tent", "Stove", "Rain jacket", unused=["Rain jacket"])
    assert found(pack_list) == [("Rain jacket", 2, 2)]

    for _ in range(2):
        outing("Tent", "Stove", "Rain jacket", unused=["Stove"])
    assert found(pack_list) == [("Rain jacket", 2, 4), ("Stove", 3, 4)]  # the heaviest first

    outing("Tent", "Rain jacket", "Stove", unused=["Stove"])
    assert found(pack_list) == [("Stove", 4, 5)]


def test_new_gear_is_not_held_against_the_list(pack_list, gear, outing):
    """"What Treks did" counted every Trek since the beginning, and advised to remove whatever was new."""
    for _ in range(6):
        outing("Stove", "Camera", unused=["Camera"])  # before the tent; the camera has left the list since
    outing("Stove", "Tent")

    assert found(pack_list) == []


def test_treks_where_nothing_is_marked_do_not_count(pack_list, outing):
    for _ in range(2):
        outing("Tent", "Rain jacket", unused=["Rain jacket"])
    for _ in range(5):
        outing("Tent", "Rain jacket")

    assert found(pack_list) == [("Rain jacket", 2, 2)]


def test_other_lists_and_treks_not_done_do_not_count(hiker, pack_list, outing):
    outing("Rain jacket", unused=["Rain jacket"])
    outing("Rain jacket", unused=["Rain jacket"], source=hiker.pack_lists.create(name="Other"))
    outing("Rain jacket", unused=["Rain jacket"], status="planned")

    assert found(pack_list) == []


def test_of_two_entries_of_a_gear_item_one_used_is_enough(pack_list, outing):
    for _ in range(2):
        trek = outing("Tent", "Rain jacket", unused=["Rain jacket", "Tent"])
        trek.entries.create(gear_item=trek.entries.get(gear_item__name="Tent").gear_item)

    assert found(pack_list) == [("Rain jacket", 2, 2)]


def test_the_statistics_page_says_so_and_removes_with_undo(signed_in, pack_list, outing):
    url = f"/lists/{pack_list.pk}/stats/"
    assert "Carried but not used" not in signed_in.get(url).content.decode()  # never taken out: nothing to say
    outing("Tent", "Rain jacket", unused=["Rain jacket"])
    assert "After two Treks, this shows what you could leave at home." in signed_in.get(url).content.decode()
    outing("Tent", "Rain jacket", unused=["Rain jacket"])

    page = signed_in.get(url).content.decode()
    assert "Not used on 2 of 2 Treks" in page and "What Treks did" not in page
    entry = pack_list.entries.get(gear_item__name="Rain jacket")
    page = signed_in.post(f"{url}remove/{entry.pk}/", follow=True).content.decode()

    assert "Removed Rain jacket." in page and not pack_list.entries.filter(pk=entry.pk).exists()
    signed_in.post(re.search(r'class="snackbar-undo" method="post" action="([^"]+)"', page).group(1))
    assert pack_list.entries.filter(pk=entry.pk).exists()


def test_visitors_of_a_shared_trek_do_not_see_it(client, outing):
    trek = outing("Tent", "Rain jacket", unused=["Rain jacket"])
    trek.share()

    assert "Not used" not in client.get(f"/s/t/{trek.share_token}/").content.decode()
