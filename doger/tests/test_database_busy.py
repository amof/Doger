"""A write that waited too long for SQLite's write lock is a temporary state, not a server error."""

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import OperationalError

from accounts import archive

pytestmark = pytest.mark.django_db


@pytest.fixture
def signed_in(client, django_user_model):
    client.force_login(django_user_model.objects.create(username="ada"))
    return client


def test_a_locked_database_answers_busy_and_try_again(signed_in, monkeypatch):
    def locked(user, upload):
        raise OperationalError("database is locked")

    monkeypatch.setattr(archive, "import_", locked)

    response = signed_in.post("/auth/me/import/", {"archive": SimpleUploadedFile("doger.zip", b"x")})

    assert response.status_code == 503
    assert response["Retry-After"] == "5"
    assert "try again" in response.content.decode()


def test_other_database_errors_are_not_hidden(signed_in, monkeypatch):
    def broken(user, upload):
        raise OperationalError("no such table: gear_gearitem")

    monkeypatch.setattr(archive, "import_", broken)

    with pytest.raises(OperationalError, match="no such table"):
        signed_in.post("/auth/me/import/", {"archive": SimpleUploadedFile("doger.zip", b"x")})
