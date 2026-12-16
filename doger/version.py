"""Ticket 22: which Doger is running — the version in pyproject.toml and the git commit the image was built from."""

import tomllib
from functools import cache

from django.conf import settings


@cache
def number():
    with open(settings.BASE_DIR / "pyproject.toml", "rb") as f:
        return tomllib.load(f)["project"]["version"]


def commit():
    return settings.GIT_COMMIT or "dev"


def label():
    """0.1.0 · 855279c"""
    return f"{number()} · {commit()}"


def context(request):
    return {"doger_version": label()}
