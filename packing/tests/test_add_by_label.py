"""Ticket 11: add all Gear Items with a Label."""

import pytest

from gear.models import Label

pytestmark = pytest.mark.django_db
HX = {"HTTP_HX_REQUEST": "true"}


@pytest.fixture
def winter(hiker, make_item):
    label = Label.objects.create(owner=hiker, name="winter")
    for name, cat, status in [("Quilt 450", "Sleep System", "owned"), ("Down jacket", "Clothing", "owned"),
                              ("Old stove", "Kitchen", "retired"), ("Dream quilt", "Sleep System", "wishlist")]:
        make_item(name, cat, status=status).labels.add(label)
    make_item("Sun hat", "Clothing")
    return label


def names(pack_list):
    return sorted(e.gear_item.name for e in pack_list.entries.all())


def test_adds_every_non_retired_gear_item_with_the_label(signed_in, pack_list, winter):
    response = signed_in.post(f"/lists/{pack_list.pk}/entries/label/", {"label": "winter"}, **HX)

    assert names(pack_list) == ["Down jacket", "Dream quilt", "Quilt 450"]
    entry = pack_list.entries.first()
    assert (entry.quantity, entry.worn, entry.consumable) == (1, False, False)
    assert "Added 3 Gear Items labelled #winter" in response["HX-Trigger"]


def test_skips_gear_already_in_the_list(signed_in, hiker, pack_list, winter):
    pack_list.entries.create(gear_item=hiker.gear_items.get(name="Quilt 450"), worn=True)

    signed_in.post(f"/lists/{pack_list.pk}/entries/label/", {"label": "winter"}, **HX)
    response = signed_in.post(f"/lists/{pack_list.pk}/entries/label/", {"label": "winter"}, **HX)

    assert names(pack_list) == ["Down jacket", "Dream quilt", "Quilt 450"]
    assert "already in this list" in response["HX-Trigger"]


def test_only_the_users_own_labels(signed_in, other, pack_list):
    Label.objects.create(owner=other, name="secret")

    assert signed_in.post(f"/lists/{pack_list.pk}/entries/label/", {"label": "secret"}, **HX).status_code == 404


def test_the_sheet_to_add_gear_lists_the_users_labels(signed_in, pack_list, winter):
    html = signed_in.get(f"/lists/{pack_list.pk}/entries/new/").content.decode()

    assert "Add all with Label" in html and f'hx-post="/lists/{pack_list.pk}/entries/label/"' in html and "#winter</button>" in html
