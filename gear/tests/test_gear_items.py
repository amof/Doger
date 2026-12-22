"""Ticket 03: Categories, Gear Items and the Gear inventory."""

from decimal import Decimal

import pytest

from gear.models import DEFAULT_CATEGORIES, GearItem

pytestmark = pytest.mark.django_db


def test_a_new_user_starts_with_the_default_categories(hiker):
    assert list(hiker.categories.values_list("name", flat=True)) == DEFAULT_CATEGORIES


def test_adding_a_gear_item(signed_in, hiker):
    response = signed_in.post("/gear/new/", {
        "name": "Microlight Alpine jacket", "brand": "Rab",
        "category": hiker.categories.get(name="Clothing").pk,
        "weight": 390, "quantity_owned": 1, "price": "260",
        "purchase_date": "2025-03-01", "product_url": "https://www.rab.equipment/x", "notes": "Size M",
    })

    item = GearItem.objects.get()
    assert response.status_code == 302
    assert response.url == f"/gear/#item-{item.pk}"
    assert (item.owner, item.category.name, item.weight_grams, item.price) == (hiker, "Clothing", 390, Decimal("260"))


def test_save_and_add_another_returns_to_an_empty_form(signed_in, hiker):
    response = signed_in.post("/gear/new/", {
        "name": "Stake", "category": hiker.categories.first().pk,
        "weight": 13, "quantity_owned": 8, "add_another": "",
    })

    assert response.url == "/gear/new/"


@pytest.mark.parametrize("field, value", [
    ("name", ""), ("weight", "-5"), ("quantity_owned", "0"), ("price", "-1"), ("product_url", "not a url"),
])
def test_invalid_gear_items_are_refused(signed_in, hiker, field, value):
    data = {"name": "Stake", "category": hiker.categories.first().pk, "weight": 13, "quantity_owned": 1}
    data[field] = value

    response = signed_in.post("/gear/new/", data)

    assert response.status_code == 200
    assert field in response.context["form"].errors
    assert not GearItem.objects.exists()


def test_cannot_file_a_gear_item_under_another_users_category(signed_in, other):
    response = signed_in.post("/gear/new/", {
        "name": "Stake", "category": other.categories.first().pk, "weight": 13, "quantity_owned": 1,
    })

    assert "category" in response.context["form"].errors


def test_editing_a_gear_item(signed_in, make_item):
    item = make_item(weight_grams=800)

    response = signed_in.post(f"/gear/{item.pk}/edit/", {
        "name": "X-Mid 1", "category": item.category.pk, "weight": 794, "quantity_owned": 1,
    })

    item.refresh_from_db()
    assert item.weight_grams == 794
    assert response.url == f"/gear/{item.pk}/"  # back to the page one came from


def test_a_refused_form_says_so_where_it_is_and_is_not_saved_yet(signed_in, make_item):
    item = make_item(weight_grams=800)
    url = f"/gear/{item.pk}/edit/"
    assert "data-unsaved" not in signed_in.get(url).content.decode()  # doger.js: leaving it loses nothing

    page = signed_in.post(url, {"name": "X-Mid 1", "category": item.category.pk, "weight": "", "quantity_owned": 0,
                                "labels_text": "x" * 501}).content.decode()

    assert "data-unsaved" in page
    assert page.count('class="field-error"') == 3  # the Labels too, which used to be refused without a word


def test_another_users_gear_item_cannot_be_opened(signed_in, make_item, other):
    theirs = make_item(owner=other)

    assert signed_in.get(f"/gear/{theirs.pk}/edit/").status_code == 404
    assert signed_in.post(f"/gear/{theirs.pk}/edit/", {"name": "mine now"}).status_code == 404


def test_inventory_groups_by_category_in_category_order_with_subtotals(signed_in, make_item):
    make_item("Quilt 350", "Sleep System", weight_grams=650)
    make_item("Groundhog stake", "Shelter", weight_grams=13, quantity_owned=8)
    make_item("X-Mid 1", "Shelter", weight_grams=794)

    groups = signed_in.get("/").context["groups"]

    assert [g.category.name for g in groups] == ["Shelter", "Sleep System"]
    assert [i.name for i in groups[0].items] == ["Groundhog stake", "X-Mid 1"]
    assert groups[0].weight_grams == 13 * 8 + 794


def test_the_page_says_what_the_gear_adds_up_to(signed_in, make_item):
    make_item("X-Mid 1", weight_grams=794, price=Decimal("260"))
    make_item("Groundhog stake", weight_grams=13, quantity_owned=8, price=Decimal("3.50"))

    html = signed_in.get("/").content.decode()
    overview = signed_in.get("/").context["overview"]

    assert (len(overview.items), overview.weight_grams, overview.price) == (2, 898, Decimal("288.00"))
    assert "898 g" in html and "€288" in html


def test_search_matches_name_or_brand(signed_in, make_item):
    make_item("X-Mid 1", brand="Durston")
    make_item("Quilt 350", "Sleep System", brand="Cumulus")

    names = lambda r: [i.name for g in r.context["groups"] for i in g.items]  # noqa: E731
    assert names(signed_in.get("/?q=durst")) == ["X-Mid 1"]
    assert names(signed_in.get("/?q=QUILT")) == ["Quilt 350"]


def test_category_filter(signed_in, hiker, make_item):
    make_item("X-Mid 1")
    make_item("Quilt 350", "Sleep System")
    sleep = hiker.categories.get(name="Sleep System")

    groups = signed_in.get(f"/?category={sleep.pk}").context["groups"]

    assert [g.category.name for g in groups] == ["Sleep System"]


def test_inventory_only_shows_the_users_own_gear(signed_in, make_item, other):
    make_item("Mine")
    make_item("Theirs", owner=other)

    html = signed_in.get("/").content.decode()

    assert "Mine" in html and "Theirs" not in html


def test_brand_suggestions_come_from_the_users_own_brands(signed_in, make_item, other):
    make_item("X-Mid 1", brand="Durston")
    make_item("Other", brand="Secret Brand", owner=other)

    brands = list(signed_in.get("/gear/new/").context["brands"])

    assert brands == ["Durston"]


def test_weights_and_prices_are_formatted():
    from doger.templatetags.doger_units import money, weight

    assert weight(794) == "794 g"
    assert weight(1240) == "1.24 kg"
    assert money(Decimal("260")) == "€260"
    assert money(Decimal("3.5")) == "€3.50"
    assert money(None) == "–"


@pytest.mark.parametrize("category", ["abc", "²"])
def test_a_category_filter_that_is_not_an_id_shows_everything(signed_in, make_item, category):
    make_item("Stake")

    response = signed_in.get(f"/?category={category}")

    assert response.status_code == 200 and len(response.context["groups"]) == 1
