"""authentik, faked for the sign-in tests."""

from unittest import mock

import pytest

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


@pytest.fixture
def id_claims():
    return dict(ID_CLAIMS)
