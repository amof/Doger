"""Ticket 30: the statistics page of a Pack List, to find ways to make it better."""

import pytest

from packing.statistics import pack_list_statistics

pytestmark = pytest.mark.django_db


def stats_page(client, pack_list):
    return client.get(f"/lists/{pack_list.pk}/stats/").content.decode()


def test_only_the_owner_can_open_the_page(signed_in, client, other, pack_list):
    assert signed_in.get(f"/lists/{pack_list.pk}/stats/").status_code == 200

    client.force_login(other)
    assert client.get(f"/lists/{pack_list.pk}/stats/").status_code == 404


def test_an_empty_pack_list_says_so(signed_in, pack_list):
    assert "No Entries yet" in stats_page(signed_in, pack_list)


def test_the_summary_shows_base_weight_and_the_target(signed_in, pack_list, make_item):
    pack_list.entries.create(gear_item=make_item("Tent", weight_grams=5800))
    pack_list.target_base_weight_grams = 5000
    pack_list.save()

    page = stats_page(signed_in, pack_list)

    assert "5.80 kg" in page
    assert "Target 5.00 kg · 800 g to go" in page
    assert "what you own today" not in page


def test_with_wishlist_gear_the_summary_also_shows_what_you_own_today(signed_in, pack_list, make_item):
    pack_list.entries.create(gear_item=make_item("Tent", weight_grams=1000))
    pack_list.entries.create(gear_item=make_item("Dream quilt", "Sleep System", weight_grams=400, status="wishlist"))

    stats = pack_list_statistics(pack_list)

    assert (stats.summary.base, stats.owned_today) == (1400, 1000)
    assert "1.00 kg with what you own today" in stats_page(signed_in, pack_list)


def test_heaviest_entries_are_the_ten_heaviest_of_base_weight(pack_list, make_item):
    for n in range(12):
        pack_list.entries.create(gear_item=make_item(f"Item {n}", weight_grams=100 + n))
    pack_list.entries.create(gear_item=make_item("Boots", "Clothing", weight_grams=1500), worn=True)
    pack_list.entries.create(gear_item=make_item("Stake", weight_grams=60), quantity=6)

    heaviest = pack_list_statistics(pack_list).heaviest

    assert len(heaviest) == 10
    assert [r.entry.gear_item.name for r in heaviest[:3]] == ["Stake", "Item 11", "Item 10"]
    assert heaviest[0].grams == 360
    assert heaviest[0].share == round(100 * 360 / (sum(100 + n for n in range(12)) + 360))


def test_small_stuff_counts_base_weight_entries_under_50_g(pack_list, make_item):
    pack_list.entries.create(gear_item=make_item("Tent", weight_grams=800))
    pack_list.entries.create(gear_item=make_item("Lighter", "Kitchen", weight_grams=20))
    pack_list.entries.create(gear_item=make_item("Spoon", "Kitchen", weight_grams=12))
    pack_list.entries.create(gear_item=make_item("Stake", weight_grams=13), quantity=6)  # 78 g in all
    pack_list.entries.create(gear_item=make_item("Buff", "Clothing", weight_grams=30), worn=True)
    pack_list.entries.create(gear_item=make_item("Unknown", "Misc", weight_grams=0))

    small = pack_list_statistics(pack_list).small

    assert sorted(r.entry.gear_item.name for r in small.rows) == ["Lighter", "Spoon"]
    assert (small.grams, small.share) == (32, round(100 * 32 / 910))


def test_data_problems(signed_in, pack_list, make_item):
    pack_list.entries.create(gear_item=make_item("Unweighed", "Misc", weight_grams=0))
    pack_list.entries.create(gear_item=make_item("Old stove", "Kitchen", weight_grams=300, status="retired"))
    socks = make_item("Socks", "Clothing", weight_grams=70, quantity_owned=2)
    pack_list.entries.create(gear_item=socks, worn=True)
    pack_list.entries.create(gear_item=socks, quantity=2)
    dream = make_item("Dream socks", "Clothing", weight_grams=50, status="wishlist")
    pack_list.entries.create(gear_item=dream, quantity=3)  # Wishlist: quantity owned means nothing yet

    problems = pack_list_statistics(pack_list).problems

    assert [e.gear_item.name for e in problems.zero_weight] == ["Unweighed"]
    assert [e.gear_item.name for e in problems.retired] == ["Old stove"]
    assert [(i.name, taken) for i, taken in problems.more_than_owned] == [("Socks", 3)]
    assert problems.count == 3
    page = stats_page(signed_in, pack_list)
    assert "Socks</a>: 3 taken, 2 owned" in page


def test_the_editor_links_to_the_page_with_a_count_of_problems(signed_in, pack_list, make_item):
    page = signed_in.get(f"/lists/{pack_list.pk}/").content.decode()
    assert f'href="/lists/{pack_list.pk}/stats/"' in page
    assert "stat-count" not in page

    pack_list.entries.create(gear_item=make_item("Unweighed", "Misc", weight_grams=0))

    page = signed_in.get(f"/lists/{pack_list.pk}/").content.decode()
    assert '<span class="stat-count"' in page and ">1</span>" in page


def test_share_links_do_not_show_statistics(client, pack_list, make_item):
    pack_list.entries.create(gear_item=make_item("Unweighed", "Misc", weight_grams=0))
    pack_list.share()

    page = client.get(f"/s/{pack_list.share_token}/").content.decode()

    assert "/stats/" not in page
