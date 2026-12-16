"""Ticket 22: every page shows which Doger is running."""

import tomllib

from django.conf import settings

from doger import version


def pyproject_version():
    with open(settings.BASE_DIR / "pyproject.toml", "rb") as f:
        return tomllib.load(f)["project"]["version"]


def test_version_is_the_pyproject_version_and_the_build_commit(settings):
    settings.GIT_COMMIT = "855279c"

    assert version.label() == f"{pyproject_version()} · 855279c"


def test_without_a_build_commit_it_says_dev(settings):
    settings.GIT_COMMIT = ""

    assert version.label() == f"{pyproject_version()} · dev"


def test_signed_in_pages_show_the_version_in_the_footer(client, django_user_model, settings):
    settings.GIT_COMMIT = "abc1234"
    client.force_login(django_user_model.objects.create(username="hiker"))

    page = client.get("/").content.decode()

    assert f"Doger {pyproject_version()} · abc1234" in page


def test_the_sign_in_page_shows_the_version_too(client):
    assert f"Doger {pyproject_version()}" in client.get("/auth/login/").content.decode()
