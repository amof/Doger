"""Ticket 15: Usage."""

import datetime
from decimal import Decimal

import pytest

from gear.models import GearItem
from packing.usage import usage_by_gear_item, usage_of
from packing.models import Trek

pytestmark = pytest.mark.django_db


def trek(owner, name, start, nights, km=None, status="done", entries=()):
    t = Trek.objects.create(owner=owner, name=name, start_date=start, end_date=start + datetime.timedelta(days=nights),
                            distance_km=km, status=status)
    for item, extra in entries:
        t.entries.create(gear_item=item, **extra)
    return t


@pytest.fixture
def gear(make_item):
    return {"tent": make_item("X-Mid 1"), "socks": make_item("Socks", "Clothing"), "spare": make_item("Spare", "Misc")}


def test_usage_counts_done_treks_nights_and_km(hiker, gear):
    d = datetime.date(2026, 7, 1)
    trek(hiker, "A", d, 2, Decimal("48"), entries=[(gear["tent"], {})])
    trek(hiker, "B", d, 3, None, entries=[(gear["tent"], {})])
    trek(hiker, "C", d, 5, Decimal("90"), status="planned", entries=[(gear["tent"], {})])

    u = usage_by_gear_item(hiker)[gear["tent"].pk]

    assert (u.treks, u.nights, u.km) == (2, 5, Decimal("48"))
    assert usage_of(gear["tent"]) == u and usage_of(gear["spare"]) is None


def test_several_entries_in_one_trek_count_once(hiker, gear):
    trek(hiker, "A", datetime.date(2026, 7, 1), 2, Decimal("30"),
         entries=[(gear["socks"], {"quantity": 2}), (gear["socks"], {"worn": True})])

    u = usage_by_gear_item(hiker)[gear["socks"].pk]

    assert (u.treks, u.nights, u.km) == (1, 2, Decimal("30"))


def test_the_gear_page_shows_usage(signed_in, hiker, gear):
    trek(hiker, "A", datetime.date(2026, 7, 1), 2, Decimal("48.5"), entries=[(gear["tent"], {})])

    def selected(item):
        return " ".join(signed_in.post("/gear/selection/", {"items": item.pk}).content.decode().split())

    assert signed_in.get("/").content.decode().count('title="2 nights"') == 1  # on the tent's card only
    assert "1 Trek</a> · 2 nights · 48.5 km" in selected(gear["tent"])
    assert "Never used" in selected(gear["socks"])


def test_gear_that_went_on_a_done_trek_cannot_be_deleted(signed_in, hiker, gear):
    trek(hiker, "A", datetime.date(2026, 7, 1), 2, entries=[(gear["tent"], {})])

    page = signed_in.get(f"/gear/{gear['tent'].pk}/delete/")
    response = signed_in.post(f"/gear/{gear['tent'].pk}/delete/")

    assert "can't be deleted" in page.content.decode()
    assert response.url == f"/gear/{gear['tent'].pk}/"
    assert GearItem.objects.filter(pk=gear["tent"].pk).exists()


def test_gear_only_on_planned_treks_can_still_be_deleted(signed_in, hiker, gear):
    trek(hiker, "Soon", datetime.date(2026, 7, 1), 2, status="planned", entries=[(gear["spare"], {})])

    signed_in.post(f"/gear/{gear['spare'].pk}/delete/")

    assert not GearItem.objects.filter(pk=gear["spare"].pk).exists()


def test_retired_gear_keeps_its_usage(signed_in, hiker, gear):
    trek(hiker, "A", datetime.date(2026, 7, 1), 2, entries=[(gear["tent"], {})])
    gear["tent"].status = "retired"
    gear["tent"].save()

    html = signed_in.get("/?status=retired").content.decode()

    assert 'title="2 nights"' in html


def test_other_users_treks_do_not_count(hiker, other, gear):
    trek(other, "Theirs", datetime.date(2026, 7, 1), 4, entries=[])

    assert usage_by_gear_item(hiker) == {}
