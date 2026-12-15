"""Settings for the test suite: real settings with a throwaway secret and data folder."""

import os
import tempfile

os.environ.setdefault("DOGER_SECRET_KEY", "test-secret-key-not-for-production")
os.environ.setdefault("DOGER_DATA_DIR", tempfile.mkdtemp(prefix="doger-test-"))
os.environ.setdefault("DOGER_BASE_URL", "https://doger.example.org")
os.environ.setdefault("DOGER_OIDC_DISCOVERY_URL", "https://auth.example.org/application/o/doger/.well-known/openid-configuration")
os.environ.setdefault("DOGER_OIDC_CLIENT_ID", "doger-test")
os.environ.setdefault("DOGER_OIDC_CLIENT_SECRET", "doger-test-secret")

from .settings import *  # noqa: E402,F403

# No collectstatic manifest in tests.
STORAGES = {
    **STORAGES,  # noqa: F405
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}

# WhiteNoise expects STATIC_ROOT to exist; give it an empty throwaway folder.
STATIC_ROOT = DATA_DIR / "static"  # noqa: F405
STATIC_ROOT.mkdir(parents=True, exist_ok=True)
