"""Doger settings.

All configuration comes from environment variables prefixed ``DOGER_``
(see ``.env.example``). All state lives under ``DOGER_DATA_DIR`` (``/data``
in the container): the SQLite database and stored images.
"""

import os
from pathlib import Path
from urllib.parse import urlsplit

from django.core.exceptions import ImproperlyConfigured
from django.utils.csp import CSP

BASE_DIR = Path(__file__).resolve().parent.parent


def env(name, default=None):
    return os.environ.get(f"DOGER_{name}", default)


def env_bool(name, default=False):
    value = env(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


SECRET_KEY = env("SECRET_KEY")
if not SECRET_KEY:
    raise ImproperlyConfigured(
        "DOGER_SECRET_KEY is not set. Generate a long random value, for example with "
        "`python -c \"import secrets; print(secrets.token_urlsafe(50))\"`."
    )

DEBUG = env_bool("DEBUG")

# Public address of the app, as reached through the reverse proxy.
BASE_URL = env("BASE_URL", "http://localhost:8000").rstrip("/")
_base = urlsplit(BASE_URL)
if _base.scheme not in {"http", "https"} or not _base.hostname:
    raise ImproperlyConfigured(f"DOGER_BASE_URL must be an http(s) URL, got {BASE_URL!r}.")

# localhost stays allowed so the container healthcheck can reach /healthz.
ALLOWED_HOSTS = [_base.hostname, "localhost", "127.0.0.1"]
CSRF_TRUSTED_ORIGINS = [f"{_base.scheme}://{_base.netloc}"]

# TLS is terminated by the user's reverse proxy.
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = _base.scheme == "https"
# HTTPS redirects and HSTS belong to the reverse proxy; redirecting here would also
# break the container healthcheck, which calls /healthz over plain HTTP.
SILENCED_SYSTEM_CHECKS = ["security.W004", "security.W008"]

DATA_DIR = Path(env("DATA_DIR", "/data"))
BACKUP_KEEP = int(env("BACKUP_KEEP", "7"))

# Sign-in through authentik. Optional: without it only the
# local admin created on the setup page can sign in.
OIDC_DISCOVERY_URL = env("OIDC_DISCOVERY_URL")
OIDC_CLIENT_ID = env("OIDC_CLIENT_ID")
OIDC_CLIENT_SECRET = env("OIDC_CLIENT_SECRET")
OIDC_SCOPES = env("OIDC_SCOPES", "openid email profile")
# Only for a provider in authentik whose issuer is not the address the discovery URL is built from.
OIDC_ISSUER = env("OIDC_ISSUER")
_oidc = {
    "DOGER_OIDC_DISCOVERY_URL": OIDC_DISCOVERY_URL,
    "DOGER_OIDC_CLIENT_ID": OIDC_CLIENT_ID,
    "DOGER_OIDC_CLIENT_SECRET": OIDC_CLIENT_SECRET,
}
OIDC_ENABLED = all(_oidc.values())
if any(_oidc.values()) and not OIDC_ENABLED:
    _missing = ", ".join(name for name, value in _oidc.items() if not value)
    raise ImproperlyConfigured(f"Incomplete authentik settings, missing: {_missing}. See docs/install.md, 'Connect authentik'.")

AUTH_USER_MODEL = "accounts.User"

# Display defaults for new Users; each User can change them (ticket 04).
DEFAULT_UNITS = env("DEFAULT_UNITS", "metric")
DEFAULT_CURRENCY = env("DEFAULT_CURRENCY", "EUR").upper()
if DEFAULT_UNITS not in {"metric", "imperial"}:
    raise ImproperlyConfigured("DOGER_DEFAULT_UNITS must be 'metric' or 'imperial'.")
# The currencies a User can choose, as in accounts.models.User.CURRENCIES (a test keeps them the same).
CURRENCIES = ("EUR", "USD", "GBP", "CHF", "CAD", "AUD", "SEK", "NOK")
if DEFAULT_CURRENCY not in CURRENCIES:
    raise ImproperlyConfigured(f"DOGER_DEFAULT_CURRENCY must be one of {', '.join(CURRENCIES)}.")

# The git commit the image was built from, set by bin/build through a build argument (ticket 22).
GIT_COMMIT = env("GIT_COMMIT", "")
# The git tag the image was built from, if any: a build from the tag v<version> is a release.
GIT_TAG = env("GIT_TAG", "")
LOGIN_URL = "accounts:login"

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "whitenoise.runserver_nostatic",
    "django.contrib.staticfiles",
    "doger",  # its template tags, used by every app
    "accounts",
    "instance",
    "gear",
    "packing",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.csp.ContentSecurityPolicyMiddleware",
    "doger.middleware.RequestSizeLimitMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",  # the browser's language
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "instance.middleware.InstanceMiddleware",
    "accounts.middleware.LanguageMiddleware",  # the User's, if they chose one
    "accounts.middleware.AuthentikRecheckMiddleware",
    "accounts.middleware.LoginRequiredMiddleware",  # Django's, with htmx requests in mind
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "doger.middleware.DatabaseBusyMiddleware",
]

# Scripts come only from Doger's own static files: no inline scripts or event handlers. Inline styles
# stay allowed, since templates use style attributes for one-off layout.
SECURE_CSP = {
    "default-src": [CSP.SELF],
    "script-src": [CSP.SELF],
    "style-src": [CSP.SELF, CSP.UNSAFE_INLINE],
    "img-src": [CSP.SELF, "data:"],
    "object-src": [CSP.NONE],
    "base-uri": [CSP.NONE],
    "form-action": [CSP.SELF],
    "frame-ancestors": [CSP.NONE],
}

ROOT_URLCONF = "doger.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "doger.version.context",
                "doger.js_texts.context",
            ],
        },
    },
]

WSGI_APPLICATION = "doger.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": DATA_DIR / "db.sqlite3",
        # Keep each server thread's connection between requests instead of opening one, and running the
        # PRAGMAs below, for every request and every photo. 10 minutes, not forever: a database file
        # replaced by a restore is picked up again.
        "CONN_MAX_AGE": 600,
        "OPTIONS": {
            # WAL lets readers and the writer work side by side; IMMEDIATE avoids
            # "database is locked" errors when two requests start writing at once.
            "transaction_mode": "IMMEDIATE",
            "timeout": 5,
            "init_command": (
                "PRAGMA journal_mode=WAL;"
                "PRAGMA synchronous=NORMAL;"
                "PRAGMA foreign_keys=ON;"
                "PRAGMA busy_timeout=5000;"
            ),
        },
    }
}

# Only the local admin has a password.
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 12}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# The language of each page: the one the User chose on their Profile, otherwise the browser's, otherwise this.
LANGUAGE_CODE = "en"
# Each name in its own language, as the Profile lists them; texts are in locale/ (see docs/translations.md).
LANGUAGES = [
    ("en", "English"),
    ("de", "Deutsch"),
    ("es", "Español"),
    ("fr", "Français"),
    ("it", "Italiano"),
    ("nl", "Nederlands"),
    ("pt", "Português"),
]
LOCALE_PATHS = [BASE_DIR / "locale"]
# Suggested on the setup page; afterwards the instance setting chosen there applies.
TIME_ZONE = env("TIME_ZONE", "UTC")
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": (
            "django.contrib.staticfiles.storage.StaticFilesStorage"
            if DEBUG
            else "whitenoise.storage.CompressedManifestStaticFilesStorage"
        )
    },
}

MEDIA_ROOT = DATA_DIR / "media"
GEAR_IMAGE_MAX_BYTES = 10_000_000
DATA_UPLOAD_MAX_MEMORY_SIZE = 12_000_000
# A request body larger than this is refused before it is read (the largest is a photo upload).
MAX_REQUEST_BYTES = 12_000_000
# Except for importing a whole archive (accounts:import_data), photos included.
ARCHIVE_MAX_BYTES = 200_000_000
MEDIA_URL = "media/"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": env("LOG_LEVEL", "INFO")},
}

# Make sure the data folders exist (the volume may be empty on first start).
for _path in (DATA_DIR, MEDIA_ROOT):
    _path.mkdir(parents=True, exist_ok=True)
