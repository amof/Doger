"""The sign-in flow with authentik mocked out."""

from unittest import mock

import pytest
from authlib.integrations.base_client import OAuthError
from django.contrib.auth import get_user_model

ID_CLAIMS = {
    "iss": "https://auth.example.org/application/o/doger/", "sub": "abc123",
    "preferred_username": "julien", "email": "julien@example.org", "name": "Julien D.",
}


@pytest.fixture
def provider():
    """A fake authentik: redirects to a fixed URL and answers the callback with ID_CLAIMS."""
    from django.http import HttpResponseRedirect

    fake = mock.Mock()
    fake.authorize_redirect.side_effect = lambda request, redirect_uri: HttpResponseRedirect(
        "https://auth.example.org/authorize?redirect_uri=" + redirect_uri)
    fake.authorize_access_token.return_value = {"access_token": "t", "userinfo": dict(ID_CLAIMS)}
    with mock.patch("accounts.oidc.client", return_value=fake):
        yield fake


@pytest.mark.django_db
def test_pages_redirect_to_sign_in_when_signed_out(client):
    response = client.get("/")

    assert response.status_code == 302
    assert response.url == "/auth/login/?next=/"


@pytest.mark.django_db
def test_sign_in_sends_the_browser_to_authentik_with_the_public_callback_url(client, provider):
    response = client.get("/auth/login/?next=/")

    assert response.status_code == 302
    assert response.url.startswith("https://auth.example.org/authorize")
    provider.authorize_redirect.assert_called_once()
    assert provider.authorize_redirect.call_args.args[1] == "https://doger.example.org/auth/callback/"


@pytest.mark.django_db
def test_callback_signs_in_and_returns_to_the_requested_page(client, provider):
    client.get("/auth/login/?next=/")

    response = client.get("/auth/callback/?code=c&state=s")

    assert response.status_code == 302
    assert response.url == "/"
    user = get_user_model().objects.get(oidc_subject="abc123")
    assert client.session["_auth_user_id"] == str(user.pk)
    assert client.get("/").status_code == 200


@pytest.mark.django_db
def test_callback_ignores_a_next_url_on_another_site(client, provider):
    client.get("/auth/login/?next=https://evil.example/steal")

    response = client.get("/auth/callback/?code=c&state=s")

    assert response.url == "/"


@pytest.mark.django_db
def test_callback_with_an_invalid_answer_shows_an_error_and_signs_nobody_in(client, provider):
    provider.authorize_access_token.side_effect = OAuthError(error="mismatching_state")

    response = client.get("/auth/callback/?code=c&state=wrong")

    assert response.status_code == 400
    assert b"Sign-in didn" in response.content
    assert "_auth_user_id" not in client.session


@pytest.mark.django_db
def test_callback_reports_an_error_sent_by_authentik(client, provider):
    response = client.get("/auth/callback/?error=access_denied&error_description=Not+allowed")

    assert response.status_code == 400
    assert b"Not allowed" in response.content
    provider.authorize_access_token.assert_not_called()


@pytest.mark.django_db
def test_disabled_user_is_refused(client, provider):
    client.get("/auth/login/")
    client.get("/auth/callback/?code=c&state=s")
    get_user_model().objects.filter(oidc_subject="abc123").update(is_active=False)
    client.logout()

    response = client.get("/auth/callback/?code=c&state=s")

    assert response.status_code == 403
    assert "_auth_user_id" not in client.session


@pytest.mark.django_db
def test_sign_out_ends_the_doger_session(client, provider):
    client.get("/auth/login/")
    client.get("/auth/callback/?code=c&state=s")

    response = client.post("/auth/logout/")

    assert response.url == "/auth/signed-out/"
    assert "_auth_user_id" not in client.session
    assert client.get("/auth/signed-out/").status_code == 200
    assert client.get("/").status_code == 302


@pytest.mark.django_db
def test_sign_out_needs_post(client, django_user_model):
    client.force_login(django_user_model.objects.create(username="hiker"))

    assert client.get("/auth/logout/").status_code == 405


@pytest.mark.django_db
def test_top_bar_shows_the_user_and_a_sign_out_button(client, provider):
    client.get("/auth/login/")
    client.get("/auth/callback/?code=c&state=s")

    html = client.get("/").content.decode()

    assert "Signed in as Julien D." in html
    assert 'action="/auth/logout/"' in html


@pytest.mark.django_db
def test_no_password_form_on_the_sign_in_path(client):
    with mock.patch("accounts.oidc.client") as fake:
        from django.http import HttpResponseRedirect
        fake.return_value.authorize_redirect.return_value = HttpResponseRedirect("https://auth.example.org/authorize")
        response = client.get("/auth/login/")

    assert response.status_code == 302  # straight to authentik, no local form


@pytest.mark.django_db
def test_break_glass_admin_from_the_command_line_can_use_the_admin(client, monkeypatch):
    from django.core.management import call_command

    monkeypatch.setenv("DJANGO_SUPERUSER_PASSWORD", "correct horse battery staple")
    call_command("createsuperuser", "--noinput", username="admin", email="admin@example.org")

    assert client.get("/admin/login/").status_code == 200
    assert client.login(username="admin", password="correct horse battery staple")
    assert client.get("/admin/").status_code == 200


@pytest.mark.django_db
def test_real_client_builds_an_authorize_url_with_pkce_state_and_nonce(client):
    """Uses Authlib for real; only the discovery document is faked."""
    from urllib.parse import parse_qs, urlsplit

    from accounts import oidc

    metadata = {
        "issuer": "https://auth.example.org/application/o/doger/",
        "authorization_endpoint": "https://auth.example.org/application/o/authorize/",
        "token_endpoint": "https://auth.example.org/application/o/token/",
        "jwks_uri": "https://auth.example.org/application/o/doger/jwks/",
    }
    oidc._oauth = None
    app = oidc.client()
    with mock.patch.object(type(app), "load_server_metadata", lambda self: self.server_metadata.update(metadata) or metadata):
        response = client.get("/auth/login/")
    oidc._oauth = None

    url = urlsplit(response.url)
    params = parse_qs(url.query)
    assert f"{url.scheme}://{url.netloc}{url.path}" == metadata["authorization_endpoint"]
    assert params["client_id"] == ["doger-test"]
    assert params["redirect_uri"] == ["https://doger.example.org/auth/callback/"]
    assert set(params["scope"][0].split()) == {"openid", "email", "profile"}
    assert params["code_challenge_method"] == ["S256"]
    assert params["state"] and params["nonce"] and params["code_challenge"]
