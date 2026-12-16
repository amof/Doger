"""Ticket 22: which Doger is running — the version in pyproject.toml and the git commit the image was built from."""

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


def label():
    """0.1.0 · 855279c"""
    return f"{number()} · {commit()}"


def url():
    """The commit's page on GitHub, or the repository when the build has no commit."""
    sha = settings.GIT_COMMIT.removesuffix("-dirty")
    return f"{REPOSITORY_URL}/commit/{sha}" if sha else REPOSITORY_URL


def context(request):
    return {"doger_version": label(), "doger_version_url": url(), "doger_repository_url": REPOSITORY_URL}
