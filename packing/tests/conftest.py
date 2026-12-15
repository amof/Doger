import pytest

from gear.tests.conftest import hiker, make_item, other, signed_in  # noqa: F401


@pytest.fixture
def pack_list(hiker):
    return hiker.pack_lists.create(name="Summer 3-day solo")
