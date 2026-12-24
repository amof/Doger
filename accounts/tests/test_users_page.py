"""Ticket 34: the Users page, Invitations and links to reset a password."""

import re
from datetime import timedelta

import pytest
from django.test import Client
from django.utils import timezone

from accounts.models import Invitation, PasswordReset
from packing.models import PackList, Trek

from . import PASSWORD

pytestmark = pytest.mark.django_db
NEW = "a brand new long password"


def link_in(response):
    """The path of the link the page shows, as someone who gets it opens it."""
    return re.search(r'data-copy="https://doger\.example\.org(/auth/[^"]+)"', response.content.decode())[1]


@pytest.fixture
def invitation(admin_client):
    return link_in(admin_client.post("/auth/users/invite/"))


def join(client, link, username="paul", password=NEW):
    return client.post(link, {"username": username, "password1": password, "password2": password})


# ---------- who sees the page ----------

def test_only_the_local_admin_opens_it_or_does_anything_there(client, local_user, admin_client):
    client.force_login(local_user)
    for url in ("/auth/users/", "/auth/users/1/delete/"):
        assert client.get(url).status_code == 403
    for url in ("invite/", "joining/", "invitations/1/revoke/", "1/reset/", "1/active/", "1/delete/"):
        assert client.post(f"/auth/users/{url}").status_code == 403
    assert "/auth/users/" not in client.get("/auth/me/").content.decode()
    assert 'href="/auth/users/"' in admin_client.get("/auth/me/").content.decode()


def test_it_says_who_there_is_and_how_they_sign_in_but_nothing_of_their_gear(admin_client, local_user, make_item,
                                                                            django_user_model):
    make_item("Secret tent", owner=local_user)
    django_user_model.objects.create(username="julien", display_name="Julien D.", password="!x", oidc_issuer="i",
                                     oidc_subject="s")

    page = admin_client.get("/auth/users/").content.decode()

    assert "marie" in page and "Julien D." in page and "julien · authentik · never signed in" in page
    assert "Secret tent" not in page


# ---------- Invitations ----------

def test_an_invitation_makes_a_local_user_and_signs_them_in(client, invitation, django_user_model):
    assert client.get(invitation).status_code == 200

    assert join(client, invitation).url == "/"

    paul = django_user_model.objects.get(username="paul")
    assert paul.has_password and not paul.is_staff and not paul.is_superuser
    assert client.session["_auth_user_id"] == str(paul.pk)
    assert paul.categories.exists()


def test_it_works_once_but_opening_it_does_not_count(client, invitation):
    for _ in range(3):
        assert client.get(invitation).status_code == 200
    join(client, invitation)

    assert Client().get(invitation).status_code == 404
    assert join(Client(), invitation, "second").status_code == 404


def test_a_form_that_is_refused_does_not_use_it_up(client, invitation, local_user):
    assert "already taken" in join(client, invitation, "Marie").content.decode()
    assert "at least 12 characters" in join(client, invitation, password="short").content.decode()
    assert "Enter a valid username" in join(client, invitation, "a b<c>").content.decode()

    assert join(client, invitation).status_code == 302


def test_it_is_too_old_after_seven_days(client, invitation):
    Invitation.objects.update(expires_at=timezone.now() + timedelta(seconds=30))
    assert client.get(invitation).status_code == 200
    Invitation.objects.update(expires_at=timezone.now() - timedelta(seconds=1))

    assert join(client, invitation).status_code == 404


def test_it_lasts_seven_days_and_only_its_hash_is_kept(invitation):
    kept = Invitation.objects.get()

    assert timedelta(days=6, hours=23) < kept.expires_at - timezone.now() <= timedelta(days=7)
    assert kept.token_hash not in invitation and invitation.split("/")[-2] not in str(vars(kept))


def test_it_can_be_revoked(admin_client, client, invitation):
    assert "Revoke" in admin_client.get("/auth/users/").content.decode()
    admin_client.post(f"/auth/users/invitations/{Invitation.objects.get().pk}/revoke/")

    assert client.get(invitation).status_code == 404


def test_the_page_does_not_show_the_link_again(admin_client, invitation):
    assert invitation not in admin_client.get("/auth/users/").content.decode()


def test_someone_signed_in_is_told_to_sign_out_first(client, local_user, invitation):
    client.force_login(local_user)

    assert "Sign out first" in client.get(invitation).content.decode()
    join(client, invitation)
    assert Invitation.objects.exists()


# ---------- a forgotten password ----------

@pytest.fixture
def reset(admin_client, local_user):
    return link_in(admin_client.post(f"/auth/users/{local_user.pk}/reset/"))


def choose(client, link, password=NEW):
    return client.post(link, {"password1": password, "password2": password})


def test_a_reset_link_sets_a_new_password_once_and_ends_the_sessions(client, local_user, reset):
    before = Client()
    before.force_login(local_user)

    assert choose(client, reset).url == "/"

    local_user.refresh_from_db()
    assert local_user.check_password(NEW)
    assert client.get("/auth/me/").status_code == 200
    assert before.get("/auth/me/").status_code == 302
    assert choose(Client(), reset, "yet another long password").status_code == 404


def test_a_weak_password_does_not_use_the_link_up(client, reset):
    assert choose(client, reset, "marie").status_code == 200
    assert choose(client, reset).status_code == 302


def test_it_lasts_a_day_and_a_new_one_replaces_it(client, admin_client, local_user, reset):
    assert timedelta(hours=23) < PasswordReset.objects.get().expires_at - timezone.now() <= timedelta(hours=24)

    second = link_in(admin_client.post(f"/auth/users/{local_user.pk}/reset/"))

    assert client.get(reset).status_code == 404
    assert client.get(second).status_code == 200
    PasswordReset.objects.update(expires_at=timezone.now())
    assert client.get(second).status_code == 404


def test_none_for_who_has_no_password_or_is_disabled_or_is_the_local_admin(client, admin_client, local_user, reset,
                                                                         django_user_model):
    through_authentik = django_user_model.objects.create(username="julien", password="!x", oidc_subject="s")
    boss = django_user_model.objects.get(username="boss")
    assert admin_client.post(f"/auth/users/{through_authentik.pk}/reset/").status_code == 302
    assert admin_client.post(f"/auth/users/{boss.pk}/reset/").status_code == 404
    assert PasswordReset.objects.count() == 1

    admin_client.post(f"/auth/users/{local_user.pk}/active/", {"active": "no"})

    assert choose(client, reset).status_code == 404  # the link made before


def test_nor_for_who_became_an_admin_since(client, local_user, reset):
    local_user.is_superuser = True
    local_user.save()

    assert client.get(reset).status_code == 404
    assert choose(client, reset).status_code == 404
    local_user.refresh_from_db()
    assert local_user.check_password(PASSWORD)


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("change", [{}, {"is_superuser": True}, {"is_active": False}])
def test_it_hashes_outside_the_transaction_and_looks_at_the_user_again(client, local_user, monkeypatch, change):
    from django.db import connection

    from accounts import joining

    def hash_slowly(password):
        assert not connection.in_atomic_block
        type(local_user).objects.filter(pk=local_user.pk).update(**change or {"display_name": "Marie"})
        return "!new"

    link = f"/auth/reset/{PasswordReset.issue(local_user)}/"
    before = local_user.password
    monkeypatch.setattr(joining, "make_password", hash_slowly)

    assert choose(client, link).status_code == (404 if change else 302)
    local_user.refresh_from_db()
    assert local_user.password == (before if change else "!new")


# ---------- disabling and deleting ----------

def test_disabling_shuts_every_way_in_and_enabling_opens_them_again(client, admin_client, local_user, make_item):
    pack_list = PackList.objects.create(owner=local_user, name="Solo")
    day = timezone.localdate()
    trek = Trek.objects.create(owner=local_user, name="GR20", start_date=day, end_date=day)
    pack_list.share()
    trek.share()
    client.force_login(local_user)
    shared = [pack_list.share_url, trek.share_url]
    paths = [url.removeprefix("https://doger.example.org") for url in shared]
    assert [Client().get(path).status_code for path in paths] == [200, 200]

    admin_client.post(f"/auth/users/{local_user.pk}/active/", {"active": "no"})

    assert client.get("/auth/me/").status_code == 302
    assert Client().post("/auth/login/", {"username": "marie", "password": PASSWORD}).status_code == 200  # refused
    assert [Client().get(path).status_code for path in paths] == [404, 404]

    admin_client.post(f"/auth/users/{local_user.pk}/active/", {"active": "yes"})

    assert Client().post("/auth/login/", {"username": "marie", "password": PASSWORD}).status_code == 302
    assert [Client().get(path).status_code for path in paths] == [200, 200]


def test_deleting_needs_the_username(admin_client, local_user, make_item, django_user_model):
    make_item("Tent", owner=local_user)
    url = f"/auth/users/{local_user.pk}/delete/"
    assert "Type their username" in admin_client.get(url).content.decode()

    assert "not their username" in admin_client.post(url, {"username": "Marie"}).content.decode()
    assert django_user_model.objects.filter(pk=local_user.pk).exists()

    assert admin_client.post(url, {"username": "marie"}).url == "/auth/users/"
    assert not django_user_model.objects.filter(pk=local_user.pk).exists()


def test_the_local_admin_can_be_neither_disabled_nor_deleted(admin_client, django_user_model):
    boss = django_user_model.objects.get(username="boss")

    assert admin_client.post(f"/auth/users/{boss.pk}/active/", {"active": "no"}).status_code == 404
    assert admin_client.post(f"/auth/users/{boss.pk}/delete/", {"username": "boss"}).status_code == 404


def test_the_admin_pages_neither_list_nor_name_gear(admin_client, local_user, make_item):
    make_item("Secret tent", owner=local_user)

    assert "Gear items" not in admin_client.get("/admin/").content.decode()
    assert admin_client.get("/admin/gear/gearitem/").status_code == 404
    page = admin_client.get(f"/admin/accounts/user/{local_user.pk}/delete/").content.decode()
    assert "marie" in page and "Secret tent" not in page and "Shelter" not in page


# ---------- Django's admin pages ----------

def edit(admin_client, user, username):
    return admin_client.post(f"/admin/accounts/user/{user.pk}/change/", {
        "username": username, "is_active": "on", "date_joined_0": "2026-12-01", "date_joined_1": "10:00:00"})


def test_the_admin_pages_refuse_a_username_taken_but_for_its_capitals(admin_client, local_user, django_user_model):
    paul = django_user_model.objects.create_user("paul", password=PASSWORD)
    django_user_model.objects.create_user("Élodie", password=PASSWORD)

    assert "already taken" in edit(admin_client, paul, "MARIE").content.decode()
    added = admin_client.post("/admin/accounts/user/add/", {"username": "élodie", "usable_password": "true",
                                                            "password1": NEW, "password2": NEW})
    assert "already taken" in added.content.decode()

    assert edit(admin_client, paul, "Paul").status_code == 302  # their own, with a capital
    paul.refresh_from_db()
    assert paul.username == "Paul" and django_user_model.objects.count() == 4


def test_two_older_users_alike_can_still_be_edited_there(admin_client, local_user, django_user_model):
    django_user_model.objects.create_user("Marie", password=PASSWORD)

    assert edit(admin_client, local_user, "marie").status_code == 302


def test_the_unit_of_the_storage_is_translated(admin_client):
    page = admin_client.get("/auth/users/", headers={"Accept-Language": "fr"}).content.decode()

    assert "<em>Mo</em>" in page
