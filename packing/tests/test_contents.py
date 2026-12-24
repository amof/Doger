"""Changes to the Contents of a Pack List or Trek, and the Treks that follow their list."""

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from packing import contents
from packing.contents import Line
from packing.models import MAX_QUANTITY, PackListEntry

pytestmark = pytest.mark.django_db


def held(container):
    return sorted((e.gear_item.name, e.quantity, e.worn, e.consumable) for e in container.entries.all())


def writes(captured):
    return [q["sql"] for q in captured if q["sql"].startswith(("INSERT", "UPDATE", "DELETE", "BEGIN", "SAVEPOINT"))]


@pytest.fixture
def tent(make_item):
    return make_item("Tent", weight_grams=800)


@pytest.fixture
def ahead(pack_list, make_trek):
    return make_trek(start=10, source=pack_list)


# ---------- changes ----------

@pytest.mark.parametrize("quantity, kept", [(0, 1), (3, 3), (MAX_QUANTITY + 1, MAX_QUANTITY)])
def test_quantities_stay_between_one_and_the_most_an_entry_takes(pack_list, tent, quantity, kept):
    [entry] = contents.add(pack_list, [Line(tent, quantity)])
    assert entry.quantity == kept

    contents.change(entry, quantity=quantity)
    assert pack_list.entries.get().quantity == kept


def test_retired_gear_is_not_added(pack_list, tent, make_item):
    added = contents.add(pack_list, [Line(make_item("Old tent", status="retired")), Line(tent, 2, worn=True)])

    assert [e.gear_item for e in added] == [tent]
    assert held(pack_list) == [("Tent", 2, True, False)]


def test_an_entry_is_taken_one_way_at_a_time(pack_list, tent):
    [entry] = contents.add(pack_list, [Line(tent, consumable=True)])

    contents.change(entry, way="worn")
    assert held(pack_list) == [("Tent", 1, True, False)]
    contents.change(entry, way="packed")
    assert held(pack_list) == [("Tent", 1, False, False)]


def test_a_trek_of_its_own_changes_without_its_list(pack_list, tent, make_trek):
    left = make_trek(start=-3, status="planned", source=pack_list)

    contents.add(left, [Line(tent)])

    assert held(left) == [("Tent", 1, False, False)] and held(pack_list) == []


def test_a_swap_everywhere_reaches_every_list_and_its_treks(hiker, pack_list, ahead, tent, make_item):
    tarp, both = make_item("Tarp"), hiker.pack_lists.create(name="Both")
    contents.add(pack_list, [Line(tent, 2)])
    contents.add(both, [Line(tent), Line(tarp, 3)])

    before = contents.swap_everywhere(tent, tarp)

    assert sorted((e.pack_list.name, e.gear_item.name, e.quantity) for e in before) == [
        ("Both", "Tent", 1), ("Summer 3-day solo", "Tent", 2)]
    assert held(pack_list) == held(ahead) == [("Tarp", 2, False, False)]
    assert held(both) == [("Tarp", 3, False, False)]


# ---------- following ----------

def test_treks_follow_every_kind_of_change(pack_list, ahead, tent, make_item):
    [entry] = contents.add(pack_list, [Line(tent)])
    assert held(ahead) == [("Tent", 1, False, False)]

    contents.change(entry, quantity=2, way="worn")
    assert held(ahead) == [("Tent", 2, True, False)]

    contents.change(entry, gear_item=make_item("Tarp"))
    assert held(ahead) == [("Tarp", 2, True, False)]

    row = {"pk": entry.pk, "gear_item": entry.gear_item_id, "quantity": 2, "worn": True, "consumable": False}
    contents.remove(entry)
    assert held(ahead) == []

    contents.restore(pack_list, [row])
    assert held(ahead) == [("Tarp", 2, True, False)]


def test_what_is_ticked_stays_ticked(pack_list, ahead, make_item):
    socks = make_item("Socks", "Clothing")
    packed, _worn = contents.add(pack_list, [Line(socks, 2), Line(socks, worn=True)])
    ahead.entries.filter(worn=True).update(packed=True)

    contents.change(packed, quantity=3)

    assert sorted((e.quantity, e.worn, e.packed) for e in ahead.entries.all()) == [(1, True, True), (3, False, False)]


def test_treks_follow_once_per_change_however_many_entries(pack_list, make_trek, make_item):
    for n in range(3):
        make_trek(f"Trek {n}", start=10 + n, source=pack_list)

    def cost(count):
        lines = [Line(make_item(f"Item {count}-{n}")) for n in range(count)]
        with CaptureQueriesContext(connection) as captured:
            contents.add(pack_list, lines)
        return len(captured)

    assert cost(1) == cost(10)


def test_a_change_and_its_treks_are_saved_together_or_not_at_all(pack_list, ahead, tent, monkeypatch):
    def fail(trek):
        raise RuntimeError

    monkeypatch.setattr(contents, "follow", fail)
    with pytest.raises(RuntimeError):
        contents.add(pack_list, [Line(tent)])

    assert not PackListEntry.objects.exists()


# ---------- the moments a Trek starts to follow ----------

def test_a_trek_that_is_ahead_again_follows_its_list(signed_in, pack_list, tent, make_trek, day):
    contents.add(pack_list, [Line(tent)])
    trek = make_trek(start=-3, status="planned", source=pack_list)

    signed_in.post(f"/treks/{trek.pk}/", {"name": trek.name, "start_date": day(5), "end_date": day(6)})

    assert held(trek) == [("Tent", 1, False, False)]


def test_undo_has_the_treks_follow_without_opening_anything(signed_in, client, pack_list, tent, ahead):
    """A Share Link shows a Trek as it is, and nobody may have opened it since."""
    contents.add(pack_list, [Line(tent)])
    ahead.share()
    signed_in.post(f"/treks/{ahead.pk}/delete/")
    [token] = signed_in.session["doger_undo"]
    contents.change(pack_list.entries.get(), quantity=4)

    signed_in.post(f"/undo/{token}/")

    assert held(ahead) == [("Tent", 4, False, False)]
    client.logout()
    assert "× 4" in client.get(f"/s/t/{ahead.share_token}/").content.decode()


def test_opening_a_list_or_a_trek_writes_nothing(signed_in, pack_list, ahead, tent):
    contents.add(pack_list, [Line(tent)])

    with CaptureQueriesContext(connection) as captured:
        assert signed_in.get(f"/lists/{pack_list.pk}/").status_code == 200
        assert signed_in.get(f"/treks/{ahead.pk}/").status_code == 200

    assert writes(captured) == []
