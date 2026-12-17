"""How long an authentik sign-in counts, and signing out of authentik too."""

import re
from urllib.parse import parse_qs, urlsplit

import pytest
from requests import RequestException

from accounts import oidc

pytestmark = pytest.mark.django_db

END_SESSION = "https://auth.example.org/application/o/doger/end-session/"


@pytest.fixture
def via_authentik(client, provider, id_claims):
    provider.authorize_access_token.return_value = {"access_token": "t", "id_token": "the.id.token",
                                                    "userinfo": id_claims}
    provider.load_server_metadata.return_value = {"end_session_endpoint": END_SESSION}
    client.get("/auth/authentik/")
    client.get("/auth/callback/?code=c&state=s")
    return client


def signed_in_hours_ago(client, hours):
    session = client.session
    session[oidc.SIGNED_IN_AT] -= hours * 3600
    session.save()


def test_an_authentik_sign_in_counts_for_12_hours(via_authentik):
    signed_in_hours_ago(via_authentik, 11)

    assert via_authentik.get("/lists/").status_code == 200


def test_after_12_hours_doger_asks_authentik_again_and_comes_back(via_authentik):
    # A User disabled in authentik kept using Doger as long as their session lasted: 2 weeks.
    signed_in_hours_ago(via_authentik, 13)

    response = via_authentik.get("/lists/?status=x")

    assert response.status_code == 302 and response.url == "/auth/authentik/?next=/lists/%3Fstatus%3Dx"
    assert "_auth_user_id" not in via_authentik.session


def test_an_htmx_request_after_12_hours_reloads_the_whole_page_through_authentik(via_authentik):
    signed_in_hours_ago(via_authentik, 13)

    response = via_authentik.post("/lists/1/entries/", HTTP_HX_REQUEST="true",
                                  HTTP_HX_CURRENT_URL="http://testserver/lists/1/")

    assert response.status_code == 200 and response["HX-Redirect"] == "/auth/authentik/?next=/lists/1/"


def test_a_session_from_before_this_check_is_checked_at_once(client, django_user_model, id_claims):
    client.force_login(django_user_model.objects.create(username="julien", oidc_issuer=id_claims["iss"],
                                                        oidc_subject=id_claims["sub"]))

    assert client.get("/").url == "/auth/authentik/?next=/"


def test_the_local_admin_is_not_sent_to_authentik(client, django_user_model):
    client.force_login(django_user_model.objects.create_superuser("admin", password="pw-for-the-test"))

    assert client.get("/").status_code == 200


def test_signing_out_offers_to_sign_out_of_authentik_too(via_authentik):
    via_authentik.post("/auth/logout/")

    html = via_authentik.get("/auth/signed-out/").content.decode()

    [link] = [href.replace("&amp;", "&") for href in re.findall(r'href="([^"]+)"', html) if href.startswith(END_SESSION)]
    assert link.startswith(END_SESSION), html
    assert parse_qs(urlsplit(link).query) == {
        "id_token_hint": ["the.id.token"], "client_id": ["doger-test"],
        "post_logout_redirect_uri": ["https://doger.example.org/auth/signed-out/"],
    }
    assert "_auth_user_id" not in via_authentik.session
    assert END_SESSION not in via_authentik.get("/auth/signed-out/").content.decode()  # once, not on coming back


@pytest.mark.parametrize("metadata", [{}, RequestException("down")])
def test_without_an_end_session_endpoint_signing_out_still_works(via_authentik, provider, metadata):
    if isinstance(metadata, Exception):
        provider.load_server_metadata.side_effect = metadata
    else:
        provider.load_server_metadata.return_value = metadata

    response = via_authentik.post("/auth/logout/", follow=True)

    assert response.status_code == 200 and "authentik" not in response.content.decode().split("<main", 1)[1]
    assert "_auth_user_id" not in via_authentik.session


def test_the_local_admin_signs_out_of_doger_only(client, django_user_model, provider):
    provider.load_server_metadata.return_value = {"end_session_endpoint": END_SESSION}
    client.force_login(django_user_model.objects.create_superuser("admin", password="pw-for-the-test"))

    html = client.post("/auth/logout/", follow=True).content.decode()

    assert END_SESSION not in html


def test_an_htmx_request_from_another_site_comes_back_to_the_inventory(via_authentik):
    signed_in_hours_ago(via_authentik, 13)

    response = via_authentik.post("/lists/1/entries/", HTTP_HX_REQUEST="true", HTTP_HX_CURRENT_URL="https://evil.example/x")

    assert response["HX-Redirect"] == "/auth/authentik/?next=/"


def test_an_htmx_request_without_a_session_loads_the_sign_in_page_whole(client):
    # It got the redirect to the sign-in page, and swapped that page into the editor.
    response = client.post("/lists/1/entries/2/", HTTP_HX_REQUEST="true", HTTP_HX_CURRENT_URL="http://testserver/lists/1/")

    assert response.status_code == 200 and response["HX-Redirect"] == "/auth/login/?next=/lists/1/"


def test_a_page_without_a_session_still_redirects_to_sign_in(client):
    response = client.get("/lists/1/")

    assert response.status_code == 302 and response.url == "/auth/login/?next=/lists/1/"
