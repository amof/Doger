"""Ticket 20: LighterPack export of a Pack List or a Trek."""

import csv
import datetime
import io
from decimal import Decimal

import pytest

from packing import lighterpack as lp
from packing.models import Trek

pytestmark = pytest.mark.django_db


@pytest.fixture
def filled(pack_list, make_item):
    jacket = make_item("Houdini", "Clothing", brand="Patagonia", weight_grams=102)
    pack_list.entries.create(gear_item=jacket, worn=True)
    pack_list.entries.create(gear_item=make_item("Food (per day)", "Food", weight_grams=750), quantity=4, consumable=True)
    pack_list.entries.create(gear_item=make_item("X-Mid 1", brand="Durston", model="2023", weight_grams=794,
                                                 price=Decimal("260"), product_url="https://durstongear.com/x-mid"))
    return pack_list


def rows(response):
    return list(csv.reader(io.StringIO(response.content.decode("utf-8"))))


def test_exports_a_pack_list_with_lighterpack_columns_in_grams_and_category_order(signed_in, hiker, filled):
    hiker.units = "imperial"
    hiker.save()

    response = signed_in.get(f"/lists/{filled.pk}/export.csv")

    assert response["Content-Type"].startswith("text/csv")
    assert 'filename="Summer 3-day solo.csv"' in response["Content-Disposition"]
    assert response["X-Doger-Version"]
    assert rows(response) == [
        ["Item Name", "Category", "desc", "qty", "weight", "unit", "url", "price", "worn", "consumable"],
        ["X-Mid 1", "Shelter", "Durston 2023", "1", "794", "gram", "https://durstongear.com/x-mid", "260.00", "", ""],
        ["Houdini", "Clothing", "Patagonia", "1", "102", "gram", "", "", "Worn", ""],
        ["Food (per day)", "Food", "", "4", "750", "gram", "", "", "", "Consumable"],
    ]


def test_a_done_trek_exports_its_frozen_weights(signed_in, hiker, make_item):
    trek = Trek.objects.create(owner=hiker, name="Eychauda", start_date=datetime.date(2026, 7, 12),
                               end_date=datetime.date(2026, 7, 14), status=Trek.Status.DONE)
    item = make_item("X-Mid 1", weight_grams=700)  # lighter now than when it was carried
    trek.entries.create(gear_item=item, frozen_weight_grams=794)

    response = signed_in.get(f"/treks/{trek.pk}/export.csv")

    assert rows(response)[1][4] == "794"


def test_the_export_reads_back_through_the_lighterpack_import(signed_in, filled):
    parsed = lp.parse(signed_in.get(f"/lists/{filled.pk}/export.csv").content)

    assert [(r.name, r.category, r.qty, r.grams, r.worn, r.consumable, r.price) for r in parsed] == [
        ("X-Mid 1", "Shelter", 1, 794, False, False, "260.00"),
        ("Houdini", "Clothing", 1, 102, True, False, ""),
        ("Food (per day)", "Food", 4, 750, False, True, ""),
    ]


def test_another_users_lists_cannot_be_exported(client, other, filled):
    client.force_login(other)

    assert client.get(f"/lists/{filled.pk}/export.csv").status_code == 404


def test_importing_is_offered_where_a_pack_list_is_made(signed_in, make_item):
    make_item()

    assert "/lists/import/" not in signed_in.get("/").content.decode()
    assert '<a href="/lists/import/">import one from LighterPack</a>' in signed_in.get("/lists/").content.decode()


@pytest.mark.parametrize("name", ["=HYPERLINK(\"https://evil.example\")", "+1", "-2 °C quilt", "@SUM(A1)"])
def test_text_a_spreadsheet_would_run_as_a_formula_is_exported_as_text_and_imported_back(signed_in, pack_list, make_item, name):
    pack_list.owner.categories.create(name="=Cat")
    pack_list.entries.create(gear_item=make_item(name, "=Cat", brand="@Brand"))

    exported = rows(signed_in.get(f"/lists/{pack_list.pk}/export.csv"))[1]

    assert exported[:3] == ["'" + name, "'=Cat", "'@Brand"]
    parsed = lp.parse(signed_in.get(f"/lists/{pack_list.pk}/export.csv").content)[0]
    assert (parsed.name, parsed.category, parsed.desc) == (name, "=Cat", "@Brand")
