"""Ticket 33: Local Users sign in with a password, whatever its username's capitals, and change it."""

import pytest
from django.test import Client

from accounts import throttle, usernames

from .conftest import PASSWORD

pytestmark = pytest.mark.django_db
NEW = "a brand new long password"


def sign_in(client, username, password=PASSWORD, url="/auth/login/"):
    return client.post(url, {"username": username, "password": password})


def signed_in_as(client):
    return client.session.get("_auth_user_id")


@pytest.mark.parametrize("typed", ["marie", "Marie", "MARIE"])
def test_the_username_ignores_capitals(client, local_user, typed):
    assert sign_in(client, typed).status_code == 302
    assert signed_in_as(client) == str(local_user.pk)


def test_so_it_does_beyond_ascii_and_on_the_admin_pages(client, quick_hashing, django_user_model):
    user = django_user_model.objects.create_superuser("Élodie", password=PASSWORD)

    sign_in(client, "élodie", url="/admin/login/")

    assert signed_in_as(client) == str(user.pk)


def test_usernames_that_differ_by_capitals_alone_must_be_typed_exactly(client, local_user, django_user_model):
    other = django_user_model.objects.create_user("Marie", password=NEW)

    assert sign_in(client, "MARIE").status_code == 200
    assert signed_in_as(client) is None
    sign_in(client, "Marie", NEW)
    assert signed_in_as(client) == str(other.pk)


def test_a_username_is_taken_whatever_its_capitals(local_user, django_user_model):
    django_user_model.objects.create(username="Élodie")

    assert usernames.taken("MARIE") and usernames.taken("élodie")
    assert not usernames.taken("mari")


def change(client, current=PASSWORD, new=NEW, again=None):
    return client.post("/auth/me/password/", {"current": current, "password1": new, "password2": again or new})


def test_a_new_password_keeps_this_session_and_ends_the_others(client, local_user):
    elsewhere = Client()
    sign_in(client, "marie")
    sign_in(elsewhere, "marie")

    assert change(client).url == "/auth/me/"

    assert client.get("/auth/me/").status_code == 200
    assert elsewhere.get("/auth/me/").status_code == 302
    local_user.refresh_from_db()
    assert local_user.check_password(NEW)


@pytest.mark.parametrize(("fields", "says"), [
    ({"current": "nope"}, "This is not your current password."),
    ({"again": "something else entirely"}, "don&#x27;t match"),
    ({"new": "short"}, "at least 12 characters"),
    ({"new": "123456789012"}, "entirely numeric"),
])
def test_a_password_that_will_not_do_changes_nothing(client, local_user, fields, says):
    sign_in(client, "marie")

    assert says in change(client, **fields).content.decode()

    local_user.refresh_from_db()
    assert local_user.check_password(PASSWORD)


def test_guessing_the_current_password_locks_it_too(client, local_user):
    sign_in(client, "marie")
    for _ in range(throttle.LIMIT):
        change(client, current="nope")

    assert "Too many wrong passwords" in change(client).content.decode()
    local_user.refresh_from_db()
    assert local_user.check_password(PASSWORD)


def test_users_of_authentik_alone_cannot_give_themselves_a_password(client, provider, django_user_model):
    client.get("/auth/authentik/")
    client.get("/auth/callback/?code=c&state=s")

    assert "/auth/me/password/" not in client.get("/auth/me/").content.decode()
    assert change(client, current="").url == "/auth/me/"
    assert not django_user_model.objects.get(oidc_subject="abc123").has_password


def test_the_profile_offers_to_change_the_password(client, local_user):
    client.force_login(local_user)

    assert 'href="/auth/me/password/"' in client.get("/auth/me/").content.decode()
    assert client.get("/auth/me/password/").status_code == 200
