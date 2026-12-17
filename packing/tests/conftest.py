import pytest



@pytest.fixture
def pack_list(hiker):
    return hiker.pack_lists.create(name="Summer 3-day solo")
