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

    assert f"v{pyproject_version()} · abc1234" in page
    assert "https://github.com/amof/Doger/commit/abc1234" in page


def test_the_profile_shows_the_version_where_phones_have_no_footer(signed_in):
    page = signed_in.get("/auth/me/").content.decode()
    main = page[page.index("<main"):page.index("</main>")]

    assert f"v{pyproject_version()} · dev" in main and "Source code" in main


def test_the_sign_in_page_shows_the_version_too(client):
    assert f"v{pyproject_version()} · dev" in client.get("/auth/login/").content.decode()


def test_the_version_links_to_its_commit_or_to_the_repository(settings):
    settings.GIT_COMMIT = "855279c-dirty"
    assert version.url() == "https://github.com/amof/Doger/commit/855279c"

    settings.GIT_COMMIT = ""
    assert version.url() == "https://github.com/amof/Doger"


def test_a_release_build_shows_only_its_version(settings):
    settings.GIT_COMMIT = "505d51e"
    settings.GIT_TAG = f"v{pyproject_version()}"

    assert version.label() == pyproject_version()
    assert version.url() == f"https://github.com/amof/Doger/tree/v{pyproject_version()}"


def test_a_tag_that_is_not_this_version_is_a_development_build(settings):
    settings.GIT_COMMIT = "505d51e"
    settings.GIT_TAG = "v0.0.1"

    assert version.label() == f"{pyproject_version()} · 505d51e"
    assert version.url() == "https://github.com/amof/Doger/commit/505d51e"
