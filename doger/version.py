"""Ticket 22: which Doger is running — the version in pyproject.toml and the git commit the image was built from.

A release is an image built from the tag v<version> (v0.1.0): it shows just the version. Any other build is a
development build and shows the commit too.
"""

import tomllib
from functools import cache

from django.conf import settings

REPOSITORY_URL = "https://github.com/amof/Doger"


@cache
def number():
    with open(settings.BASE_DIR / "pyproject.toml", "rb") as f:
        return tomllib.load(f)["project"]["version"]


def commit():
    return settings.GIT_COMMIT or "dev"


def is_release():
    return settings.GIT_TAG == f"v{number()}"


def label():
    """0.1.0 for a release, 0.1.0 · 855279c otherwise"""
    return number() if is_release() else f"{number()} · {commit()}"


def url():
    """The release's tag or the commit's page on GitHub, or the repository when the build has neither."""
    if is_release():
        return f"{REPOSITORY_URL}/tree/{settings.GIT_TAG}"
    sha = settings.GIT_COMMIT.removesuffix("-dirty")
    return f"{REPOSITORY_URL}/commit/{sha}" if sha else REPOSITORY_URL


def context(request):
    return {"doger_version": label(), "doger_version_url": url(), "doger_repository_url": REPOSITORY_URL}
