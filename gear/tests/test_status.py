"""Ticket 05: Owned / Wishlist / Retired."""

from decimal import Decimal

import pytest

from gear.models import GearItem

pytestmark = pytest.mark.django_db


def post_new(client, hiker, **overrides):
    data = {"name": "Arc Haul Ultra", "category": hiker.categories.get(name="Pack").pk,
            "weight": 595, "quantity_owned": 1}
    return client.post("/gear/new/", {**data, **overrides})


def test_new_gear_items_are_owned_by_default(signed_in, hiker):
    post_new(signed_in, hiker)

    assert hiker.gear_items.get().status == "owned"


def test_a_new_gear_item_can_go_on_the_wishlist(signed_in, hiker):
    response = post_new(signed_in, hiker, status="wishlist")

    assert hiker.gear_items.get().status == "wishlist"
    assert response.url.startswith("/gear/?status=wishlist")


def test_a_new_gear_item_cannot_start_retired(signed_in, hiker):
    response = post_new(signed_in, hiker, status="retired")

    assert "status" in response.context["form"].errors
    assert not hiker.gear_items.exists()


def test_existing_gear_can_be_retired_and_brought_back(signed_in, make_item):
    item = make_item(weight_grams=371)
    data = {"name": item.name, "category": item.category.pk, "weight": 371, "quantity_owned": 1}

    signed_in.post(f"/gear/{item.pk}/", {**data, "status": "retired"})
    item.refresh_from_db()
    assert item.status == "retired"

    signed_in.post(f"/gear/{item.pk}/", {**data, "status": "owned"})
    item.refresh_from_db()
    assert item.status == "owned"


def test_editing_without_a_status_keeps_the_current_one(signed_in, make_item):
    item = make_item(status="wishlist")

    signed_in.post(f"/gear/{item.pk}/", {"name": "X", "category": item.category.pk, "weight": 1, "quantity_owned": 1})

    item.refresh_from_db()
    assert item.status == "wishlist"


def test_tabs_show_one_status_at_a_time_with_counts(signed_in, make_item):
    make_item("Owned one")
    make_item("Owned two")
    make_item("Dream pack", "Pack", status="wishlist")
    make_item("Jetboil", "Kitchen", status="retired")

    def names(response):
        return [i.name for g in response.context["groups"] for i in g["items"]]

    owned = signed_in.get("/")
    assert names(owned) == ["Owned one", "Owned two"]
    assert [(t["value"], t["count"]) for t in owned.context["tabs"]] == [("owned", 2), ("wishlist", 1), ("retired", 1)]
    assert names(signed_in.get("/?status=wishlist")) == ["Dream pack"]
    assert names(signed_in.get("/?status=retired")) == ["Jetboil"]
    assert names(signed_in.get("/?status=nonsense")) == ["Owned one", "Owned two"]


def test_tiles_count_owned_gear_only(signed_in, make_item):
    make_item("Tent", weight_grams=800, price=Decimal("300"))
    make_item("Dream pack", "Pack", status="wishlist", weight_grams=595, price=Decimal("379"))
    make_item("Jetboil", "Kitchen", status="retired", weight_grams=371, price=Decimal("120"))

    tiles = signed_in.get("/").context["tiles"]

    assert {k: tiles[k] for k in ("count", "wishlist", "weight_grams", "value")} == {
        "count": 1, "wishlist": 1, "weight_grams": 800, "value": Decimal("300")}


def test_badges_mark_wishlist_and_retired_gear(signed_in, make_item):
    make_item("Dream pack", "Pack", status="wishlist")
    make_item("Jetboil", "Kitchen", status="retired")

    assert "✦ Wishlist" in signed_in.get("/?status=wishlist").content.decode()
    html = signed_in.get("/?status=retired").content.decode()
    assert "badge-retired" in html and "is-retired" in html


def test_deleting_asks_for_confirmation_first(signed_in, make_item):
    item = make_item()

    page = signed_in.get(f"/gear/{item.pk}/delete/")

    assert page.status_code == 200
    assert "Retired" in page.content.decode()
    assert GearItem.objects.filter(pk=item.pk).exists()


def test_deleting_a_gear_item(signed_in, make_item):
    item = make_item()

    response = signed_in.post(f"/gear/{item.pk}/delete/")

    assert response.url == "/gear/"
    assert not GearItem.objects.filter(pk=item.pk).exists()


def test_cannot_delete_another_users_gear(signed_in, make_item, other):
    theirs = make_item(owner=other)

    assert signed_in.post(f"/gear/{theirs.pk}/delete/").status_code == 404
    assert GearItem.objects.filter(pk=theirs.pk).exists()
