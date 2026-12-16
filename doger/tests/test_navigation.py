"""Ticket 25: the navigation bar at the bottom of the screen on phones."""

import datetime
import re

import pytest

from gear.tests.conftest import hiker, make_item, signed_in  # noqa: F401
from packing.models import Trek

pytestmark = pytest.mark.django_db


def tabbar(page):
    return re.search(r'<nav class="tabbar".*?</nav>', page, re.S).group(0)


def current_tab(page):
    return re.search(r'aria-current="page">.*?<span>(.*?)</span>', tabbar(page), re.S).group(1)


def test_signed_in_pages_have_the_four_tabs(signed_in):
    bar = tabbar(signed_in.get("/").content.decode())

    assert re.findall(r"<span>(.*?)</span>", bar) == ["Gear", "Pack Lists", "Treks", "Profile"]
    assert 'href="/auth/me/"' in bar


@pytest.mark.parametrize("url, tab", [("/", "Gear"), ("/lists/", "Pack Lists"), ("/treks/", "Treks"), ("/auth/me/", "Profile")])
def test_the_current_section_is_highlighted(signed_in, url, tab):
    assert current_tab(signed_in.get(url).content.decode()) == tab


def test_a_trek_page_highlights_treks_and_a_gear_item_highlights_gear(signed_in, hiker, make_item):
    trek = Trek.objects.create(owner=hiker, name="Eychauda", start_date=datetime.date(2026, 7, 12),
                               end_date=datetime.date(2026, 7, 14))

    assert current_tab(signed_in.get(f"/treks/{trek.pk}/").content.decode()) == "Treks"
    assert current_tab(signed_in.get(f"/gear/{make_item().pk}/").content.decode()) == "Gear"


def test_signed_out_pages_have_no_tabs(client):
    assert 'class="tabbar"' not in client.get("/auth/login/").content.decode()


def test_sign_out_is_on_the_profile(signed_in):
    page = signed_in.get("/auth/me/").content.decode()
    main = page[page.index("<main"):page.index("</main>")]

    assert 'action="/auth/logout/"' in main
