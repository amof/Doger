import pytest


@pytest.fixture
def hiker(django_user_model):
    return django_user_model.objects.create(username="hiker")


@pytest.fixture
def other(django_user_model):
    return django_user_model.objects.create(username="other")


@pytest.fixture
def signed_in(client, hiker):
    client.force_login(hiker)
    return client


@pytest.fixture
def make_item(hiker):
    def make(name="X-Mid 1", category="Shelter", owner=None, **fields):
        owner = owner or hiker
        return owner.gear_items.create(name=name, category=owner.categories.get(name=category), **fields)
    return make
