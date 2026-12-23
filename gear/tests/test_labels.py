"""Ticket 07: Labels."""

import pytest

from gear.models import Label, normalise_label

pytestmark = pytest.mark.django_db


def post_item(client, hiker, item=None, **overrides):
    data = {"name": "Microlight Alpine", "category": hiker.categories.get(name="Clothing").pk,
            "weight": 390, "quantity_owned": 1}
    url = f"/gear/{item.pk}/edit/" if item else "/gear/new/"
    return client.post(url, {**data, **overrides})


@pytest.mark.parametrize("raw, clean", [
    ("Winter", "winter"), ("#rain", "rain"), ("  Winter  Camping ", "winter-camping"), ("3-season", "3-season"),
])
def test_label_names_are_normalised(raw, clean):
    assert normalise_label(raw) == clean


def test_labels_are_saved_normalised_and_without_duplicates(signed_in, hiker):
    post_item(signed_in, hiker, labels_text="Winter, #rain, winter, , RAIN")

    item = hiker.gear_items.get()
    assert sorted(item.labels.values_list("name", flat=True)) == ["rain", "winter"]


def test_labels_are_per_user(signed_in, hiker, other):
    Label.objects.create(owner=other, name="winter")

    post_item(signed_in, hiker, labels_text="winter")

    assert Label.objects.filter(name="winter").count() == 2
    assert hiker.gear_items.get().labels.get().owner == hiker


def test_editing_replaces_labels_and_forgets_unused_ones(signed_in, hiker):
    post_item(signed_in, hiker, labels_text="winter, rain")
    item = hiker.gear_items.get()

    post_item(signed_in, hiker, item=item, labels_text="rain")

    assert list(item.labels.values_list("name", flat=True)) == ["rain"]
    assert list(hiker.labels.values_list("name", flat=True)) == ["rain"]


def test_edit_form_shows_current_labels(signed_in, hiker):
    post_item(signed_in, hiker, labels_text="winter, rain")
    item = hiker.gear_items.get()

    form = signed_in.get(f"/gear/{item.pk}/edit/").context["form"]

    assert form.initial["labels_text"] == "rain, winter"


def test_inventory_shows_label_chips_and_filters_by_label(signed_in, hiker, make_item):
    jacket = make_item("Jacket", "Clothing")
    quilt = make_item("Quilt", "Sleep System")
    tent = make_item("Tent")
    winter = Label.objects.create(owner=hiker, name="winter")
    jacket.labels.add(winter)
    quilt.labels.add(winter)
    tent.labels.add(Label.objects.create(owner=hiker, name="solo"))

    html = signed_in.get("/").content.decode()
    assert 'class="chip"' in html and ">winter<" in html

    filtered = signed_in.get("/?label=winter").context["groups"]
    assert sorted(i.name for g in filtered for i in g.items) == ["Jacket", "Quilt"]


def test_label_filter_combines_with_status_and_category(signed_in, hiker, make_item):
    winter = Label.objects.create(owner=hiker, name="winter")
    make_item("Jacket", "Clothing").labels.add(winter)
    make_item("Old quilt", "Sleep System", status="retired").labels.add(winter)
    sleep = hiker.categories.get(name="Sleep System")

    assert signed_in.get(f"/?label=winter&category={sleep.pk}").context["groups"] == []
    retired = signed_in.get(f"/?status=retired&label=winter&category={sleep.pk}").context["groups"]
    assert [i.name for g in retired for i in g.items] == ["Old quilt"]


def test_suggestions_and_filter_only_offer_the_users_labels(signed_in, hiker, other, make_item):
    make_item("Jacket", "Clothing").labels.add(Label.objects.create(owner=hiker, name="winter"))
    make_item("Theirs", owner=other).labels.add(Label.objects.create(owner=other, name="secret"))

    assert [lb.name for lb in signed_in.get("/gear/new/").context["known_labels"]] == ["winter"]
    assert [lb["name"] for lb in signed_in.get("/").context["page"].labels] == ["winter"]


def test_deleting_a_gear_item_forgets_labels_no_gear_item_carries_any_more(signed_in, hiker, make_item):
    # Saving a Gear Item forgot them, deleting one did not: they stayed in the filter and the suggestions.
    winter, rain = Label.objects.create(owner=hiker, name="winter"), Label.objects.create(owner=hiker, name="rain")
    tent = make_item("Tent")
    tent.labels.set([winter, rain])
    make_item("Jacket", "Clothing").labels.set([rain])

    response = signed_in.post(f"/gear/{tent.pk}/delete/")

    assert response.status_code == 302
    assert sorted(hiker.labels.values_list("name", flat=True)) == ["rain"]


def test_no_label_holds_a_comma_wherever_it_is_typed(signed_in, hiker, make_item):
    """The form of a Gear Item separates Labels with commas: one holding a comma became two when it was saved."""
    tent = make_item("Tent")

    signed_in.post("/gear/change/", {"items": tent.pk, "add_label": "winter, rain"}, HTTP_HX_REQUEST="true")

    assert [label.name for label in tent.labels.all()] == ["winter-rain"]
