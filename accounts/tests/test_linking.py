"""Ticket 35: a Local User links authentik, and signs in either way."""

import time

import pytest
from authlib.integrations.base_client import OAuthError

from accounts import oidc

from . import PASSWORD

pytestmark = pytest.mark.django_db
ANSWER = "/auth/callback/?code=c&state=s"
LINK_ANSWER = "/auth/callback/?code=c&state=link.s"  # to a link: its state says so


@pytest.fixture
def marie(client, local_user):
    client.post("/auth/login/", {"username": "marie", "password": PASSWORD})
    return local_user


@pytest.fixture
def linked(client, provider, marie):
    client.get("/auth/me/authentik/")
    client.get(LINK_ANSWER)
    marie.refresh_from_db()
    return marie


def test_linking_goes_through_the_same_callback_and_keeps_the_username(client, provider, linked, django_user_model):
    assert provider.authorize_redirect.call_args.args[1] == "https://doger.example.org/auth/callback/"
    assert linked.oidc_subject == "abc123" and linked.username == "marie"
    assert linked.display_name == "Julien D." and linked.email == "julien@example.org"
    assert django_user_model.objects.count() == 1
    assert "Disconnect authentik" in client.get("/auth/me/").content.decode()


def test_both_ways_then_lead_to_the_same_user(client, linked):
    client.logout()
    client.get("/auth/authentik/")
    client.get(ANSWER)
    assert client.session["_auth_user_id"] == str(linked.pk)

    client.logout()
    client.post("/auth/login/", {"username": "marie", "password": PASSWORD})
    assert client.session["_auth_user_id"] == str(linked.pk)


def later(client, monkeypatch):
    now = time.time()
    monkeypatch.setattr(oidc.time, "time", lambda: now + oidc.RECHECK_AFTER + 60)
    return client.get("/auth/me/")


def test_a_session_started_with_the_password_never_asks_authentik(client, linked, monkeypatch):
    client.logout()
    client.post("/auth/login/", {"username": "marie", "password": PASSWORD})

    assert client.get("/auth/me/").status_code == 200
    assert later(client, monkeypatch).status_code == 200


def test_one_started_through_authentik_still_does(client, linked, monkeypatch):
    client.logout()
    client.get("/auth/authentik/")
    client.get(ANSWER)

    assert client.get("/auth/me/").status_code == 200
    assert later(client, monkeypatch).url.startswith("/auth/authentik/")


def test_an_identity_that_has_its_own_user_is_refused(client, provider, marie, id_claims, django_user_model):
    own = oidc.provision_user(id_claims)

    client.get("/auth/me/authentik/")
    page = client.get(LINK_ANSWER, follow=True).content.decode()

    assert "already has its own account" in page
    marie.refresh_from_db()
    assert marie.oidc_subject == ""
    assert client.session["_auth_user_id"] == str(marie.pk) != str(own.pk)


@pytest.mark.parametrize("answer", [
    "/auth/callback/?error=access_denied&error_description=Not+allowed&state=link.s", LINK_ANSWER])
def test_a_link_that_fails_comes_back_to_the_profile(client, provider, marie, answer):
    provider.authorize_access_token.side_effect = OAuthError(error="mismatching_state")
    client.get("/auth/me/authentik/")

    response = client.get(answer, follow=True)

    assert response.redirect_chain[-1][0] == "/auth/me/"
    assert "authentik was not linked." in response.content.decode()
    marie.refresh_from_db()
    assert marie.oidc_subject == ""


def test_a_link_given_up_does_not_turn_the_next_sign_in_into_one(client, provider, marie, django_user_model):
    client.get("/auth/me/authentik/")  # and no answer
    client.get("/auth/authentik/")
    client.get(ANSWER)

    marie.refresh_from_db()
    assert marie.oidc_subject == ""
    assert django_user_model.objects.get(oidc_subject="abc123").pk != marie.pk


def test_a_sign_in_started_in_another_tab_does_not_turn_the_link_into_one(client, provider, marie, django_user_model):
    client.get("/auth/me/authentik/")
    assert provider.authorize_redirect.call_args.kwargs["state"].startswith("link.")
    client.get("/auth/authentik/")  # the other tab, left there
    assert "state" not in provider.authorize_redirect.call_args.kwargs
    client.get(LINK_ANSWER)

    marie.refresh_from_db()
    assert marie.oidc_subject == "abc123"
    assert django_user_model.objects.count() == 1


@pytest.mark.parametrize("change", [{"is_active": False}, {"password": "changed on another device"}])
def test_what_changed_while_authentik_answered_is_not_undone(client, provider, marie, id_claims, django_user_model,
                                                             change):
    def answer(request):
        assert request.user.is_authenticated  # read before the change below, as on a slow network
        django_user_model.objects.filter(pk=marie.pk).update(**change)
        return {"access_token": "t", "userinfo": id_claims}

    provider.authorize_access_token.side_effect = answer
    client.get("/auth/me/authentik/")

    assert client.get(LINK_ANSWER).url == "/auth/login/"

    marie.refresh_from_db()
    assert {name: getattr(marie, name) for name in change} == change
    assert marie.oidc_subject == ""


@pytest.mark.parametrize(("has_password", "is_admin", "says"), [
    (True, False, "disconnect authentik on its Profile"),
    (True, True, "disconnect authentik on its Profile"),
    (False, True, "Another admin has to delete it"),
    (False, False, "delete that account from its Profile"),
])
def test_what_to_do_depends_on_who_has_the_identity(client, provider, marie, id_claims, has_password, is_admin, says):
    own = oidc.provision_user(id_claims)
    if has_password:
        own.set_password(PASSWORD)
    own.is_superuser = is_admin
    own.save()

    client.get("/auth/me/authentik/")

    assert says in client.get(LINK_ANSWER, follow=True).content.decode()


def test_an_answer_to_a_link_after_signing_out_links_and_signs_in_nobody(client, provider, marie, django_user_model):
    client.get("/auth/me/authentik/")
    session = client.session
    for key in ("_auth_user_id", "_auth_user_backend", "_auth_user_hash"):
        del session[key]
    session.save()

    assert client.get(LINK_ANSWER).url == "/auth/login/"
    assert not django_user_model.objects.exclude(oidc_subject="").exists()


def test_another_site_cannot_start_a_link(client, provider, marie):
    assert client.get("/auth/me/authentik/", headers={"Sec-Fetch-Site": "cross-site"}).url == "/auth/me/"
    provider.authorize_redirect.assert_not_called()


def test_disconnecting_leaves_the_password(client, linked, django_user_model):
    client.post("/auth/me/authentik/disconnect/")
    linked.refresh_from_db()
    assert linked.oidc_subject == "" and client.get("/auth/me/").status_code == 200

    client.logout()
    client.get("/auth/authentik/")
    client.get(ANSWER)
    assert client.session["_auth_user_id"] != str(linked.pk)  # a separate User, as said


def test_who_has_no_password_cannot_disconnect(client, provider, django_user_model):
    client.get("/auth/authentik/")
    client.get(ANSWER)

    client.post("/auth/me/authentik/disconnect/")

    assert django_user_model.objects.get().oidc_subject == "abc123"
