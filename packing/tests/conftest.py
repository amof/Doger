import datetime

import pytest
from django.utils import timezone


@pytest.fixture
def pack_list(hiker):
    return hiker.pack_lists.create(name="Summer 3-day solo")


@pytest.fixture
def day():
    """A date so many days from today: whether a Trek has left depends on it."""
    return lambda n: timezone.localdate() + datetime.timedelta(days=n)


@pytest.fixture
def make_trek(hiker, day):
    """A Trek of hiker, n days from today, holding these Gear Items; done unless it is still ahead."""
    def make(name="Queyras", start=-10, nights=2, source=None, gear=(), **fields):
        fields.setdefault("status", "done" if start < 0 else "planned")
        trek = hiker.treks.create(name=name, start_date=day(start), end_date=day(start + nights),
                                  source_pack_list=source, **fields)
        for item in gear:
            trek.entries.create(gear_item=item, frozen_weight_grams=item.weight_grams if trek.is_done else None)
        return trek
    return make
