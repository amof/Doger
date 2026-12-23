"""Ticket 26: snackbars, and deleting at once with Undo."""

import datetime
import json
import re

import pytest
from django.utils import timezone

from packing import undo
from packing.models import PackList, Trek

pytestmark = pytest.mark.django_db
HX = {"HTTP_HX_REQUEST": "true"}


@pytest.fixture
def filled(pack_list, make_item):
    pack_list.description = "Light and fast"
    pack_list.save()
    pack_list.entries.create(gear_item=make_item("X-Mid 1", weight_grams=794))
    pack_list.entries.create(gear_item=make_item("Houdini", "Clothing", weight_grams=102), worn=True, quantity=2)
    pack_list.share()
    return pack_list


@pytest.fixture
def planned(hiker, filled):
    t = Trek.objects.create(owner=hiker, name="Eychauda", start_date=datetime.date(2026, 7, 12),
                            end_date=datetime.date(2026, 7, 14), source_pack_list=filled, notes="Bring cash")
    for e in filled.entries.all():
        t.entries.create(gear_item=e.gear_item, quantity=e.quantity, worn=e.worn, packed=True, unused=True)
    t.share()
    return t


def undo_link(page):
    return re.search(r'class="snackbar-undo" method="post" action="([^"]+)"', page).group(1)


def test_deleting_a_pack_list_is_immediate_and_offers_undo(signed_in, filled):
    response = signed_in.post(f"/lists/{filled.pk}/delete/", follow=True)
    page = response.content.decode()

    assert not PackList.objects.filter(pk=filled.pk).exists()
    assert "Deleted Summer 3-day solo." in page and "Undo" in page


def test_undo_brings_a_pack_list_back_exactly(signed_in, client, filled, planned):
    pk, token, created = filled.pk, filled.share_token, filled.created_at
    page = signed_in.post(f"/lists/{pk}/delete/", follow=True).content.decode()
    planned.refresh_from_db()
    assert planned.source_pack_list is None
    assert client.get(f"/s/{token}/").status_code == 404  # its Share Link is gone while it can be undone

    response = signed_in.post(undo_link(page))

    restored = PackList.objects.get(pk=pk)
    assert response.url == f"/lists/{pk}/"
    assert (restored.name, restored.description, restored.share_token, restored.created_at) == (
        "Summer 3-day solo", "Light and fast", token, created)
    assert sorted((e.gear_item.name, e.quantity, e.worn) for e in restored.entries.all()) == [
        ("Houdini", 2, True), ("X-Mid 1", 1, False)]
    planned.refresh_from_db()
    assert planned.source_pack_list_id == pk
    assert signed_in.get(f"/s/{token}/").status_code == 200


def test_deleting_a_planned_trek_offers_undo_and_brings_it_back(signed_in, planned, filled):
    pk, token = planned.pk, planned.share_token
    page = signed_in.post(f"/treks/{pk}/delete/", follow=True).content.decode()
    assert not Trek.objects.filter(pk=pk).exists()

    signed_in.post(undo_link(page))

    trek = Trek.objects.get(pk=pk)
    assert (trek.name, trek.notes, trek.share_token, trek.source_pack_list_id, trek.status) == (
        "Eychauda", "Bring cash", token, filled.pk, Trek.Status.PLANNED)
    assert [(e.packed, e.unused) for e in trek.entries.all()] == [(True, True), (True, True)]


def test_a_done_trek_still_asks_first_and_has_no_undo(signed_in, planned):
    planned.status = Trek.Status.DONE
    planned.save()

    page = signed_in.get(f"/treks/{planned.pk}/").content.decode()
    assert f'href="/treks/{planned.pk}/delete/"' in page and "Delete…" in page
    page = signed_in.post(f"/treks/{planned.pk}/delete/", follow=True).content.decode()

    assert "Deleted Eychauda." in page and "snackbar-undo\" method=\"post\" action=" not in page


def test_removing_an_entry_sends_a_snackbar_with_undo(signed_in, filled):
    entry = filled.entries.get(gear_item__name="Houdini")

    response = signed_in.post(f"/lists/{filled.pk}/entries/{entry.pk}/remove/", **HX)

    event = json.loads(response["HX-Trigger"])[undo.SNACKBAR_EVENT]
    assert event["text"] == "Removed Houdini."
    back = signed_in.post(event["undo"], {"next": f"/lists/{filled.pk}/"})
    assert back.url == f"/lists/{filled.pk}/"
    restored = filled.entries.get(pk=entry.pk)
    assert (restored.quantity, restored.worn) == (2, True)


def test_undo_twice_or_too_late_does_nothing(signed_in, filled, monkeypatch):
    page = signed_in.post(f"/lists/{filled.pk}/delete/", follow=True).content.decode()
    link = undo_link(page)
    signed_in.post(link)

    assert "Too late to undo." in signed_in.post(link, follow=True).content.decode()
    assert PackList.objects.filter(name="Summer 3-day solo").count() == 1

    page = signed_in.post(f"/lists/{filled.pk}/delete/", follow=True).content.decode()
    later = timezone.now() + undo.WINDOW + datetime.timedelta(seconds=1)
    monkeypatch.setattr(undo.timezone, "now", lambda: later)
    signed_in.post(undo_link(page))
    assert not PackList.objects.filter(pk=filled.pk).exists()


def test_another_user_cannot_undo_a_deletion(signed_in, client, other, filled):
    page = signed_in.post(f"/lists/{filled.pk}/delete/", follow=True).content.decode()
    client.force_login(other)

    client.post(undo_link(page))

    assert not PackList.objects.filter(pk=filled.pk).exists()


def test_a_gear_item_deleted_meanwhile_is_left_out(signed_in, filled):
    page = signed_in.post(f"/lists/{filled.pk}/delete/", follow=True).content.decode()
    filled.owner.gear_items.get(name="Houdini").delete()

    signed_in.post(undo_link(page))

    assert [e.gear_item.name for e in PackList.objects.get(pk=filled.pk).entries.all()] == ["X-Mid 1"]


def test_other_confirmations_show_as_snackbars(signed_in, hiker):
    page = signed_in.post("/auth/me/", {"units": "metric", "currency": "EUR"}, follow=True).content.decode()

    assert re.search(r'class="snackbar".*?Preferences saved\.', page, re.S)
    assert 'class="message' not in page


def test_an_entry_does_not_come_back_into_a_trek_marked_done_meanwhile(signed_in, planned):
    entry = planned.entries.get(gear_item__name="Houdini")
    response = signed_in.post(f"/treks/{planned.pk}/entries/add/{entry.pk}/remove/", **HX)
    link = json.loads(response["HX-Trigger"])[undo.SNACKBAR_EVENT]["undo"]
    signed_in.post(f"/treks/{planned.pk}/done/", {"end_date": "2026-07-14"})
    assert Trek.objects.get(pk=planned.pk).is_done

    page = signed_in.post(link, follow=True).content.decode()

    assert "Too late to undo." in page
    assert [e.gear_item.name for e in planned.entries.all()] == ["X-Mid 1"]


def test_an_entry_that_comes_back_into_a_list_comes_back_into_its_planned_treks(signed_in, pack_list, make_trek, make_item):
    """From the page of a Gear Item: nothing then opens the list, which would have had them follow it."""
    stove = make_item("Stove", "Kitchen")
    entry = pack_list.entries.create(gear_item=stove)
    trek = make_trek(start=10, source=pack_list, gear=[stove])
    removed = signed_in.post(f"/lists/{pack_list.pk}/entries/{entry.pk}/remove/", {"elsewhere": "1"}, **HX)
    assert not trek.entries.exists()

    signed_in.post(json.loads(removed["HX-Trigger"])["doger:snackbar"]["undo"], {"next": f"/gear/{stove.pk}/"})

    assert [e.gear_item for e in trek.entries.all()] == [stove]
