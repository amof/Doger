"""Ticket 25: the navigation bar at the bottom of the screen on phones, where there is no top bar."""

import datetime
import re

import pytest
from django.utils import timezone

from packing.models import Trek

pytestmark = pytest.mark.django_db


def tabbar(page):
    return re.search(r'<nav class="tabbar".*?</nav>', page, re.S).group(0)


def current_tab(page):
    return re.search(r'aria-current="page">.*?<span>(.*?)</span>', tabbar(page), re.S).group(1)


def test_signed_in_pages_have_the_three_tabs(signed_in):
    bar = tabbar(signed_in.get("/").content.decode())

    assert re.findall(r"<span>(.*?)</span>", bar) == ["Gear", "Lists & Treks", "Profile"]
    assert 'href="/auth/me/"' in bar


@pytest.mark.parametrize("url, tab", [("/", "Gear"), ("/gear/", "Gear"), ("/lists/", "Lists & Treks"), ("/treks/", "Lists & Treks"), ("/auth/me/", "Profile")])
def test_the_current_section_is_highlighted(signed_in, url, tab):
    assert current_tab(signed_in.get(url).content.decode()) == tab


def test_a_trek_page_highlights_lists_and_treks_and_a_gear_item_highlights_gear(signed_in, hiker, make_item):
    trek = Trek.objects.create(owner=hiker, name="Eychauda", start_date=datetime.date(2026, 7, 12),
                               end_date=datetime.date(2026, 7, 14))

    assert current_tab(signed_in.get(f"/treks/{trek.pk}/").content.decode()) == "Lists & Treks"
    assert current_tab(signed_in.get(f"/gear/{make_item().pk}/").content.decode()) == "Gear"


def test_the_trek_at_hand_is_a_tab(signed_in, hiker):
    start = timezone.localdate() + datetime.timedelta(days=5)
    trek = Trek.objects.create(owner=hiker, name="Eychauda", start_date=start, end_date=start)

    for url in ("/gear/", "/treks/"):  # where the page shows the Trek itself too: the tabs stay where they are
        bar = tabbar(signed_in.get(url).content.decode())
        assert re.findall(r"<span>(.*?)</span>", bar) == ["Gear", "Lists & Treks", "Eychauda", "Profile"]
        assert f'href="/treks/{trek.pk}/"' in bar and "in 5 days" in bar
        assert bar.count("aria-current") == 1

    page = signed_in.get(f"/treks/{trek.pk}/").content.decode()
    assert current_tab(page) == "Eychauda"
    assert tabbar(page).count("aria-current") == 1


def test_signed_out_pages_have_no_tabs_and_keep_the_top_bar(client):
    page = client.get("/auth/login/").content.decode()

    assert 'class="tabbar"' not in page and 'class="has-tabbar"' not in page
    assert '<header class="topbar">' in page


def test_sign_out_is_on_the_profile(signed_in):
    page = signed_in.get("/auth/me/").content.decode()
    main = page[page.index("<main"):page.index("</main>")]

    assert 'action="/auth/logout/"' in main


# ---------- where Doger opens ----------

def test_doger_opens_on_gear_until_there_is_a_pack_list(signed_in, hiker, other):
    other.pack_lists.create(name="Someone else's")
    assert "No Gear Items yet" in signed_in.get("/").content.decode()

    hiker.pack_lists.create(name="Summer")
    assert signed_in.get("/").url == "/lists/"
    assert "No Gear Items yet" in signed_in.get("/gear/").content.decode()


def test_an_older_link_to_filtered_gear_still_works(signed_in, hiker, make_item):
    hiker.pack_lists.create(name="Summer")
    make_item("Dream pack", "Pack", status="wishlist")

    assert "Dream pack" in signed_in.get("/?status=wishlist").content.decode()


def test_the_logo_goes_where_doger_opens_and_gear_to_the_gear(signed_in):
    page = signed_in.get("/auth/me/").content.decode()

    assert '<a class="brand" href="/">' in page
    assert '<a href="/gear/"' in tabbar(page)
