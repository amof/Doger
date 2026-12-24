"""Ticket 36: anyone can register, when the Local Admin allows it."""

import time

import pytest
from django.test import Client

from instance.models import InstanceSettings

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("quick_hashing")]
PASSWORD = "a brand new long password"


@pytest.fixture
def opened():
    InstanceSettings.objects.update(registration_open=True)


def register(username="paul", client=None):
    return (client or Client()).post("/auth/register/",
                                     {"username": username, "password1": PASSWORD, "password2": PASSWORD})


def test_it_is_closed_by_default(client, django_user_model):
    assert "/auth/register/" not in client.get("/auth/login/").content.decode()
    assert client.get("/auth/register/").status_code == 404
    assert register().status_code == 404
    assert not django_user_model.objects.exists()


def test_once_open_someone_who_registers_gets_in_at_once(client, opened, django_user_model):
    assert 'href="/auth/register/"' in client.get("/auth/login/").content.decode()
    assert client.get("/auth/register/").status_code == 200

    assert register(client=client).url == "/"

    paul = django_user_model.objects.get()
    assert client.session["_auth_user_id"] == str(paul.pk)
    assert not paul.is_staff and not paul.is_superuser


def test_twenty_in_an_hour_at_most_and_deleting_users_gives_none_back(opened, django_user_model):
    for n in range(InstanceSettings.REGISTRATIONS_PER_HOUR):
        assert register(f"hiker{n}").status_code == 302
    django_user_model.objects.all().delete()

    assert "Too many people registered" in register().content.decode()
    assert not django_user_model.objects.exists()

    an_hour_ago = [at - 3600 for at in InstanceSettings.load().registration_times]
    InstanceSettings.objects.update(registration_times=an_hour_ago)
    assert register().status_code == 302


def test_any_hour_counts_not_one_that_starts_with_the_first(opened):
    now = time.time()
    InstanceSettings.objects.update(registration_times=[now - 3601] + [now - 60] * 19)

    assert register("last").status_code == 302
    assert "Too many people registered" in register("one-more").content.decode()


def test_a_refused_form_does_not_count(opened):
    register()
    register("PAUL")

    assert len(InstanceSettings.load().registration_times) == 1


def test_an_invitation_works_whatever_the_limit(admin_client, client, opened):
    from accounts.models import Invitation

    InstanceSettings.objects.update(registration_times=[time.time()] * 20)
    link = f"/auth/invitation/{Invitation.issue()}/"

    response = client.post(link, {"username": "paul", "password1": PASSWORD, "password2": PASSWORD})

    assert response.status_code == 302


def test_the_local_admin_opens_it_and_sets_the_storage(admin_client):
    admin_client.post("/auth/users/joining/", {"registration_open": "on", "storage_limit_mb": "250"})
    now = InstanceSettings.load()
    assert now.registration_open and now.storage_limit_mb == 250

    assert "field-error" in admin_client.post("/auth/users/joining/", {"storage_limit_mb": "0"}).content.decode()
    admin_client.post("/auth/users/joining/", {"storage_limit_mb": "250"})
    assert not InstanceSettings.load().registration_open


@pytest.mark.django_db(transaction=True)
def test_passwords_are_hashed_outside_the_transaction(opened, monkeypatch, instance_is_set_up):
    from django.db import connection

    from accounts import joining

    def hash_slowly(password):
        assert not connection.in_atomic_block
        return "!"

    InstanceSettings.objects.update(registration_open=True)
    monkeypatch.setattr(joining, "make_password", hash_slowly)

    assert register().status_code == 302
