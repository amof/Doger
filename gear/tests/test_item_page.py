"""The page of a Gear Item, and the sheet that shows it beside another page."""

import datetime
import re
from decimal import Decimal

import pytest

from packing.models import Trek

pytestmark = pytest.mark.django_db


@pytest.fixture
def tent(make_item):
    return make_item("Lunar Solo", brand="Six Moon", weight_grams=852, price=Decimal("165"), notes="Seams sealed",
                     purchase_date=datetime.date(2013, 5, 1))


@pytest.fixture
def summer(hiker, tent):
    pack_list = hiker.pack_lists.create(name="Summer")
    pack_list.entries.create(gear_item=tent)
    return pack_list


def page(client, url):
    response = client.get(url)
    assert response.status_code == 200, url
    return response.content.decode()


def test_the_page_tells_what_doger_knows_and_leads_to_the_form(signed_in, tent):
    html = page(signed_in, f"/gear/{tent.pk}/")

    assert "<h1>Lunar Solo" in html and "852 g" in html and "€165" in html and "Seams sealed" in html
    assert "Never used" in html and f'href="/gear/{tent.pk}/edit/"' in html
    assert "<form" not in html[html.index("<main"):html.index("</main>")]


@pytest.mark.parametrize("status, said", [("owned", "Owned"), ("wishlist", "✦ Wishlist"), ("retired", "Retired")])
def test_its_status_stands_under_its_weight(signed_in, tent, status, said):
    tent.status = status
    tent.save()

    assert f'852 g</b><span>{said}</span>' in page(signed_in, f"/gear/{tent.pk}/")


def test_reading_is_all_one_can_do_at_its_address(signed_in, tent):
    # It was the address of the form: a page open since before an update must not seem to save.
    assert signed_in.post(f"/gear/{tent.pk}/", {"name": "Tarp"}).status_code == 405
    assert signed_in.post(f"/gear/{tent.pk}/sheet/").status_code == 405


def test_it_can_be_added_to_and_removed_from_every_list_there(signed_in, hiker, tent, summer):
    winter = hiker.pack_lists.create(name="Winter")
    entry = summer.entries.get()

    html = page(signed_in, f"/gear/{tent.pk}/")

    assert f'hx-post="/lists/{winter.pk}/entries/"' in html  # not in it: add
    assert f'hx-post="/lists/{summer.pk}/entries/{entry.pk}/remove/"' in html
    assert f'hx-post="/lists/{summer.pk}/entries/"' not in html


def test_retired_gear_cannot_be_added(signed_in, hiker, tent):
    winter = hiker.pack_lists.create(name="Winter")
    tent.status = "retired"
    tent.save()

    for url in (f"/gear/{tent.pk}/", f"/gear/{tent.pk}/sheet/?from=list-{winter.pk}"):
        assert f'hx-post="/lists/{winter.pk}/entries/"' not in page(signed_in, url)


def test_the_treks_it_went_on_say_when_it_was_not_used(signed_in, hiker, tent):
    for name, flags in (("Queyras", [True, True]), ("Vercors", [True, False])):
        trek = Trek.objects.create(owner=hiker, name=name, start_date=datetime.date(2026, 7, 1),
                                   end_date=datetime.date(2026, 7, 3), status="done")
        for unused in flags:  # of two Entries, one used is enough
            trek.entries.create(gear_item=tent, unused=unused)

    html = page(signed_in, f"/gear/{tent.pk}/")

    assert html.count("Queyras") == html.count("Vercors") == 1 and html.count("Not used") == 1
    assert "2 Treks" in html and "4 nights" in html


def test_a_lighter_one_set_to_replace_it_is_shown_the_lightest_first(signed_in, make_item, tent):
    make_item("Heavier", weight_grams=900, replaces=tent)
    make_item("Gone", weight_grams=300, replaces=tent, status="retired")
    make_item("X-Mid", weight_grams=794, replaces=tent)
    tarp = make_item("Tarp", weight_grams=352, replaces=tent)

    html = page(signed_in, f"/gear/{tent.pk}/")

    assert re.findall(r"<b>(\d+ g)</b> lighter", html) == ["500 g", "58 g"]
    assert "Heavier" not in html and "Gone" not in html
    assert "Lunar Solo" in page(signed_in, f"/gear/{tarp.pk}/")


# ---------- beside another page ----------

def test_the_sheet_is_not_a_whole_page(signed_in, tent):
    html = page(signed_in, f"/gear/{tent.pk}/sheet/")

    assert "<html" not in html and "Lunar Solo" in html and f'href="/gear/{tent.pk}/"' in html


def test_the_product_page_is_told_by_its_site(signed_in, tent):
    tent.product_url = "https://www.sixmoondesigns.com/products/lunar-solo?variant=1"
    tent.save()

    for url in (f"/gear/{tent.pk}/", f"/gear/{tent.pk}/sheet/"):
        assert ">sixmoondesigns.com <" in page(signed_in, url)


def test_several_in_a_list_say_what_they_weigh_together(signed_in, tent, summer):
    url = f"/gear/{tent.pk}/sheet/?from=list-{summer.pk}"
    assert "= 852 g" not in page(signed_in, url)

    summer.entries.update(quantity=2)

    assert "= 1.70 kg" in page(signed_in, url)


def test_from_a_list_it_is_changed_there(signed_in, make_item, tent, summer):
    summer.entries.create(gear_item=make_item("Quilt", "Sleep System", weight_grams=852))
    summer.entries.create(gear_item=make_item("Shoes", "Clothing", weight_grams=600), worn=True)
    entry = summer.entries.get(gear_item=tent)

    html = page(signed_in, f"/gear/{tent.pk}/sheet/?from=list-{summer.pk}")

    assert "In Summer" in html and "50% of Base Weight" in html
    assert f'hx-post="/lists/{summer.pk}/entries/{entry.pk}/"' in html and f'hx-target="#entry-{entry.pk}"' in html
    assert f'id="packed-{entry.pk}" aria-pressed="true"' in html and f'id="worn-{entry.pk}" aria-pressed="false"' in html


def test_worn_it_has_no_share_of_base_weight(signed_in, tent, summer):
    summer.entries.update(worn=True)

    assert "of Base Weight" not in page(signed_in, f"/gear/{tent.pk}/sheet/?from=list-{summer.pk}")


def test_from_a_list_without_it_it_can_be_added(signed_in, hiker, tent):
    winter = hiker.pack_lists.create(name="Winter")

    html = page(signed_in, f"/gear/{tent.pk}/sheet/?from=list-{winter.pk}")

    assert "Not in Winter" in html and f'hx-post="/lists/{winter.pk}/entries/"' in html


@pytest.mark.parametrize("start, status, editable", [(9, "planned", False), (-9, "planned", True), (-9, "done", False)])
def test_from_a_trek_it_is_changed_only_between_leaving_and_done(signed_in, hiker, tent, summer, start, status, editable):
    day = datetime.date.today() + datetime.timedelta(days=start)
    trek = Trek.objects.create(owner=hiker, name="Queyras", start_date=day, end_date=day, status=status,
                               source_pack_list=summer)
    entry = trek.entries.create(gear_item=tent)

    html = page(signed_in, f"/gear/{tent.pk}/sheet/?from=trek-{trek.pk}")

    assert "In Queyras" in html
    assert (f'hx-post="/treks/{trek.pk}/entries/add/{entry.pk}/"' in html) is editable


@pytest.mark.parametrize("text", ["", "list", "list-", "list-x", "list-999999", "gear-1", "list-" + "9" * 30, "-1"])
def test_from_nowhere_it_is_only_shown(signed_in, tent, summer, text):
    html = page(signed_in, f"/gear/{tent.pk}/sheet/?from={text}")

    assert "Lunar Solo" in html and "sheet-place" not in html


def test_another_users_gear_and_lists_stay_private(signed_in, make_item, other, tent):
    theirs, secret = make_item("Their tent", owner=other), other.pack_lists.create(name="Secret")

    assert signed_in.get(f"/gear/{theirs.pk}/").status_code == signed_in.get(f"/gear/{theirs.pk}/sheet/").status_code == 404
    assert "Secret" not in page(signed_in, f"/gear/{tent.pk}/sheet/?from=list-{secret.pk}")
