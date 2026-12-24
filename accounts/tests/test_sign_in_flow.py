"""The sign-in flow with authentik mocked out."""

from unittest import mock

import pytest
from authlib.integrations.base_client import OAuthError
from django.contrib.auth import get_user_model

@pytest.mark.django_db
def test_pages_redirect_to_sign_in_when_signed_out(client):
    response = client.get("/")

    assert response.status_code == 302
    assert response.url == "/auth/login/?next=/"


@pytest.mark.django_db
def test_sign_in_sends_the_browser_to_authentik_with_the_public_callback_url(client, provider):
    response = client.get("/auth/authentik/?next=/")

    assert response.status_code == 302
    assert response.url.startswith("https://auth.example.org/authorize")
    provider.authorize_redirect.assert_called_once()
    assert provider.authorize_redirect.call_args.args[1] == "https://doger.example.org/auth/callback/"


@pytest.mark.django_db
def test_callback_signs_in_and_returns_to_the_requested_page(client, provider):
    client.get("/auth/authentik/?next=/")

    response = client.get("/auth/callback/?code=c&state=s")

    assert response.status_code == 302
    assert response.url == "/"
    user = get_user_model().objects.get(oidc_subject="abc123")
    assert client.session["_auth_user_id"] == str(user.pk)
    assert client.get("/").status_code == 200


@pytest.mark.django_db
def test_callback_ignores_a_next_url_on_another_site(client, provider):
    client.get("/auth/authentik/?next=https://evil.example/steal")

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
    client.get("/auth/authentik/")
    client.get("/auth/callback/?code=c&state=s")
    get_user_model().objects.filter(oidc_subject="abc123").update(is_active=False)
    client.logout()

    response = client.get("/auth/callback/?code=c&state=s")

    assert response.status_code == 403
    assert "_auth_user_id" not in client.session


@pytest.mark.django_db
def test_sign_out_ends_the_doger_session(client, provider):
    client.get("/auth/authentik/")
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
    client.get("/auth/authentik/")
    client.get("/auth/callback/?code=c&state=s")

    html = client.get("/").content.decode()

    top_bar = html[html.index('<header class="topbar"'):html.index("</header>")]
    assert "Signed in as Julien D." in top_bar
    assert 'href="/auth/me/"' in top_bar
    assert 'action="/auth/logout/"' in top_bar


@pytest.mark.django_db
def test_sign_in_page_offers_authentik_and_a_password(client):
    html = client.get("/auth/login/?next=/").content.decode()

    assert 'href="/auth/authentik/?next=/"' in html
    assert 'name="password"' in html


@pytest.mark.django_db
def test_without_authentik_settings_only_the_password_form_is_shown(client, settings):
    settings.OIDC_ENABLED = False

    html = client.get("/auth/login/").content.decode()

    assert "/auth/authentik/" not in html
    assert 'name="password"' in html
    assert client.get("/auth/authentik/").url == "/auth/login/"


@pytest.fixture
def local_admin(django_user_model):
    return django_user_model.objects.create_superuser("admin", "", "correct horse battery staple")


@pytest.mark.django_db
def test_local_admin_signs_in_with_a_password(client, local_admin):
    response = client.post("/auth/login/", {
        "username": "admin", "password": "correct horse battery staple", "next": "/",
    })

    assert response.status_code == 302
    assert response.url == "/"
    assert client.session["_auth_user_id"] == str(local_admin.pk)
    assert client.get("/admin/").status_code == 200


@pytest.mark.django_db
def test_wrong_password_is_refused(client, local_admin):
    response = client.post("/auth/login/", {"username": "admin", "password": "nope"})

    assert response.status_code == 200
    assert "_auth_user_id" not in client.session
    assert b"field-error" in response.content


@pytest.mark.django_db
def test_authentik_users_have_no_password_to_sign_in_with(client, provider):
    client.get("/auth/authentik/")
    client.get("/auth/callback/?code=c&state=s")
    client.logout()

    response = client.post("/auth/login/", {"username": "julien", "password": ""})

    assert "_auth_user_id" not in client.session
    assert response.status_code == 200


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
        response = client.get("/auth/authentik/")
    oidc._oauth = None

    url = urlsplit(response.url)
    params = parse_qs(url.query)
    assert f"{url.scheme}://{url.netloc}{url.path}" == metadata["authorization_endpoint"]
    assert params["client_id"] == ["doger-test"]
    assert params["redirect_uri"] == ["https://doger.example.org/auth/callback/"]
    assert set(params["scope"][0].split()) == {"openid", "email", "profile"}
    assert params["code_challenge_method"] == ["S256"]
    assert params["state"] and params["nonce"] and params["code_challenge"]


AUTHENTIK = "https://auth.example.org"


@pytest.fixture
def discovery(monkeypatch):
    """Uses Authlib for real; returns a function that fakes the discovery document, with this issuer."""
    from accounts import oidc

    monkeypatch.setattr(oidc, "_oauth", None)

    def announce(issuer):
        document = {"issuer": issuer, "authorization_endpoint": f"{AUTHENTIK}/authorize",
                    "end_session_endpoint": f"{AUTHENTIK}/end"}
        answer = mock.Mock(**{"json.return_value": document})
        monkeypatch.setattr("requests.Session.request", lambda *args, **kwargs: answer)

    return announce


@pytest.mark.django_db
@pytest.mark.parametrize(("issuer", "setting"), [
    (f"{AUTHENTIK}/application/o/doger/", ""),  # authentik's default: an issuer for each provider
    (f"{AUTHENTIK}/", f"{AUTHENTIK}/"),  # one issuer for all of them
])
def test_sign_in_and_out_with_either_issuer_mode_of_authentik(client, settings, discovery, issuer, setting):
    from accounts import oidc

    settings.OIDC_ISSUER = setting
    discovery(issuer)

    assert client.get("/auth/authentik/").url.startswith(f"{AUTHENTIK}/authorize?")
    assert oidc.end_session_url("id-token").startswith(f"{AUTHENTIK}/end?")


@pytest.mark.django_db
def test_the_state_of_a_link_reaches_authentik_and_the_session(client, hiker, discovery):
    from urllib.parse import parse_qs, urlsplit

    discovery(f"{AUTHENTIK}/application/o/doger/")
    hiker.set_password("correct horse battery staple")
    hiker.save()
    client.force_login(hiker)

    [state] = parse_qs(urlsplit(client.get("/auth/me/authentik/").url).query)["state"]

    assert state.startswith("link.") and len(state) > 40
    assert any(key.endswith(state) for key, _ in client.session.items())  # what authlib compares the answer with


@pytest.mark.django_db
def test_an_error_is_shown_only_for_a_sign_in_this_browser_started(client, discovery):
    # The page showed any text a link held, as if it came from Doger.
    from urllib.parse import parse_qs, urlsplit

    discovery(f"{AUTHENTIK}/application/o/doger/")
    [state] = parse_qs(urlsplit(client.get("/auth/authentik/").url).query)["state"]

    def page(**params):
        response = client.get("/auth/callback/", {"error": "access_denied", "error_description": "Call 555-0100", **params})
        assert response.status_code == 400
        return response.content.decode()

    for made_up in (page(), page(state="made-up"), page(state="link.made-up")):
        assert "555-0100" not in made_up and "could not be verified" in made_up
    assert "Call 555-0100" in page(state=state)


@pytest.mark.django_db
def test_an_authentik_that_never_answers_is_given_up_on(client, settings, monkeypatch):
    """It held a server thread for as long as it kept quiet: a few of them, and Doger answered nobody."""
    import socket
    import time

    from accounts import oidc

    with socket.create_server(("127.0.0.1", 0)) as silent:  # it takes the connection, and says nothing
        settings.OIDC_DISCOVERY_URL = f"http://127.0.0.1:{silent.getsockname()[1]}/.well-known/openid-configuration"
        monkeypatch.setattr(oidc, "_oauth", None)
        monkeypatch.setattr(oidc, "TIMEOUT", 0.3)
        started = time.monotonic()

        response = client.get("/auth/authentik/")

    assert response.status_code == 502 and "could not be reached" in response.content.decode()
    assert time.monotonic() - started < 5


@pytest.mark.django_db
def test_an_issuer_that_is_not_the_one_expected_is_refused_without_an_error_page(client, discovery, caplog):
    from accounts import oidc

    discovery(f"{AUTHENTIK}/")

    response = client.get("/auth/authentik/")

    assert response.status_code == 400
    assert "could not be verified" in response.content.decode()
    assert f"{AUTHENTIK}/" in caplog.text
    assert oidc.end_session_url("id-token") == ""
