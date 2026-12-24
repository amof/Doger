"""Ticket 04: weights stored in grams, shown in each User's units and currency."""

from decimal import Decimal

import pytest

from doger import units as u

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize("grams, units, shown", [
    (794, "metric", "794 g"), (999, "metric", "999 g"), (1000, "metric", "1.00 kg"), (3280, "metric", "3.28 kg"),
    (28, "imperial", "1.0 oz"), (100, "imperial", "3.5 oz"), (794, "imperial", "1.75 lb"), (454, "imperial", "1.00 lb"), (7070, "imperial", "15.59 lb"),
])
def test_weight_formatting(grams, units, shown):
    assert u.format_weight(grams, units) == shown


@pytest.mark.parametrize("grams", [0, 13, 85, 794, 907, 2250])
def test_imperial_round_trip_stays_within_two_grams(grams):
    """What a User sees in an imperial weight input, saved again, comes back to about the same grams."""
    assert abs(u.to_grams(u.to_display(grams, "imperial"), "imperial") - grams) <= 2


def test_metric_round_trip_is_exact():
    assert u.to_grams(u.to_display(794, "metric"), "metric") == 794


def test_money_uses_the_currency():
    assert u.format_money(Decimal("260"), "USD") == "$260"
    assert u.format_money(Decimal("3.5"), "GBP") == "£3.50"
    assert u.format_money(None, "EUR") == "–"


def test_units_are_set_on_the_profile_not_in_the_top_bar(signed_in):
    page = signed_in.get("/").content.decode()

    assert 'aria-label="Units"' not in page
    assert signed_in.post("/auth/me/units/", {"units": "imperial"}).status_code == 404


def test_inventory_shows_weights_in_the_users_units(signed_in, hiker, make_item):
    make_item("X-Mid 1", weight_grams=794)
    make_item("Groundhog stake", weight_grams=13)
    hiker.units = "imperial"
    hiker.save()

    html = signed_in.get("/").content.decode()

    assert "1.75 lb" in html and "0.5 oz" in html
    assert "794 g" not in html


def test_imperial_users_type_weights_in_ounces(signed_in, hiker):
    hiker.units = "imperial"
    hiker.save()

    signed_in.post("/gear/new/", {
        "name": "X-Mid 1", "category": hiker.categories.get(name="Shelter").pk, "weight": "28.0", "quantity_owned": 1,
    })

    item = hiker.gear_items.get()
    assert item.weight_grams == 794
    form = signed_in.get(f"/gear/{item.pk}/edit/").context["form"]
    assert form.initial["weight"] == Decimal("28.0")
    assert form.unit_label == "oz"


@pytest.mark.parametrize("grams", [1, 10, 1000])
def test_saving_a_gear_item_keeps_its_weight_when_only_something_else_changed(signed_in, hiker, make_item, grams):
    """Shown to a tenth of an ounce, the weight came back as another number of grams: 1 g as 0 g."""
    hiker.units = "imperial"
    hiker.save()
    item = make_item(weight_grams=grams)
    shown = signed_in.get(f"/gear/{item.pk}/edit/").context["form"].initial["weight"]
    data = {"name": item.name, "category": item.category_id, "quantity_owned": 1, "weight": shown}

    signed_in.post(f"/gear/{item.pk}/edit/", {**data, "notes": "Seam-sealed"})
    item.refresh_from_db()
    assert (item.notes, item.weight_grams) == ("Seam-sealed", grams)

    signed_in.post(f"/gear/{item.pk}/edit/", {**data, "weight": "2.0"})
    item.refresh_from_db()
    assert item.weight_grams == 57


def test_metric_weights_are_rounded_to_whole_grams(signed_in, hiker):
    signed_in.post("/gear/new/", {
        "name": "X", "category": hiker.categories.first().pk, "weight": "12.5", "quantity_owned": 1,
    })

    assert hiker.gear_items.get().weight_grams == 13


def test_preferences_page_changes_currency_and_units(signed_in, hiker, make_item):
    make_item("X-Mid 1", price=Decimal("260"))

    signed_in.post("/auth/me/", {"units": "imperial", "currency": "USD"})

    hiker.refresh_from_db()
    assert (hiker.units, hiker.currency) == ("imperial", "USD")
    assert "$260" in signed_in.get("/").content.decode()


def test_new_users_get_the_configured_defaults(settings, django_user_model):
    settings.DEFAULT_UNITS, settings.DEFAULT_CURRENCY = "imperial", "CHF"

    user = django_user_model.objects.create(username="new")

    assert (user.units, user.currency) == ("imperial", "CHF")
