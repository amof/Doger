"""Ticket 29: a Target Base Weight for each Pack List."""

import datetime
import re

import pytest

from packing.models import Trek

pytestmark = pytest.mark.django_db


def edit(client, pack_list, **fields):
    data = {"name": pack_list.name, "description": pack_list.description}
    data.update(fields)
    return client.post(f"/lists/{pack_list.pk}/", data)


def test_the_target_is_typed_in_grams_and_can_be_cleared(signed_in, pack_list):
    edit(signed_in, pack_list, target="4500")
    pack_list.refresh_from_db()
    assert pack_list.target_base_weight_grams == 4500

    edit(signed_in, pack_list, target="")
    pack_list.refresh_from_db()
    assert pack_list.target_base_weight_grams is None


def test_the_target_is_typed_in_ounces_for_imperial_users(signed_in, hiker, pack_list):
    hiker.units = "imperial"
    hiker.save()

    edit(signed_in, pack_list, target="160")

    pack_list.refresh_from_db()
    assert pack_list.target_base_weight_grams == 4536  # 10 lb
    assert 'value="160.0"' in signed_in.get(f"/lists/{pack_list.pk}/").content.decode()


def test_renaming_a_list_keeps_its_target_to_the_gram(signed_in, hiker, pack_list):
    hiker.units = "imperial"
    hiker.save()
    pack_list.target_base_weight_grams = 5000
    pack_list.save()

    edit(signed_in, pack_list, name="Winter", target="176.4")  # 5000 g, as the form shows it

    pack_list.refresh_from_db()
    assert (pack_list.name, pack_list.target_base_weight_grams) == ("Winter", 5000)


def test_a_negative_target_is_refused(signed_in, pack_list):
    edit(signed_in, pack_list, target="-5")

    pack_list.refresh_from_db()
    assert pack_list.target_base_weight_grams is None


def test_the_sidebar_shows_the_gap_to_the_target(signed_in, pack_list, make_item):
    pack_list.entries.create(gear_item=make_item("Tent", weight_grams=5800))
    pack_list.target_base_weight_grams = 5000
    pack_list.save()

    page = signed_in.get(f"/lists/{pack_list.pk}/").content.decode()
    assert re.search(r"Target 5\.00 kg · 800 g to go", page)

    pack_list.target_base_weight_grams = 6100
    pack_list.save()
    page = signed_in.get(f"/lists/{pack_list.pk}/").content.decode()
    assert "✓ 300 g under target" in page


def test_worn_and_consumable_entries_do_not_count_toward_the_target(signed_in, pack_list, make_item):
    pack_list.entries.create(gear_item=make_item("Tent", weight_grams=1000))
    pack_list.entries.create(gear_item=make_item("Food", "Food", weight_grams=3000), consumable=True)
    pack_list.target_base_weight_grams = 1200
    pack_list.save()

    assert "✓ 200 g under target" in signed_in.get(f"/lists/{pack_list.pk}/").content.decode()


def test_treks_and_share_links_do_not_show_the_target(signed_in, client, hiker, pack_list, make_item):
    pack_list.entries.create(gear_item=make_item("Tent", weight_grams=1000))
    pack_list.target_base_weight_grams = 900
    pack_list.save()
    pack_list.share()
    trek = Trek.objects.create(owner=hiker, name="Ecrins", start_date=datetime.date(2027, 7, 1),
                               end_date=datetime.date(2027, 7, 3), source_pack_list=pack_list)
    trek.entries.create(gear_item=pack_list.entries.get().gear_item)

    assert "to go" not in signed_in.get(f"/treks/{trek.pk}/entries/").content.decode()
    client.logout()
    assert "to go" not in client.get(f"/s/{pack_list.share_token}/").content.decode()


def test_duplicating_copies_the_target(signed_in, hiker, pack_list):
    pack_list.target_base_weight_grams = 4500
    pack_list.save()

    signed_in.post(f"/lists/{pack_list.pk}/duplicate/")

    assert hiker.pack_lists.get(name__endswith="(copy)").target_base_weight_grams == 4500


def test_undo_after_deleting_brings_the_target_back(signed_in, hiker, pack_list):
    pack_list.target_base_weight_grams = 4500
    pack_list.save()

    response = signed_in.post(f"/lists/{pack_list.pk}/delete/", follow=True)
    undo = re.search(r'class="snackbar-undo" method="post" action="([^"]+)"', response.content.decode()).group(1)
    signed_in.post(undo)

    assert hiker.pack_lists.get().target_base_weight_grams == 4500
