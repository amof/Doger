"""Settings come only from DOGER_* environment variables (ticket 01)."""

import json
import os
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]

PRINT_SETTINGS = (
    "import json, django; from django.conf import settings; django.setup(); "
    "print(json.dumps({'db': str(settings.DATABASES['default']['NAME']), "
    "'media': str(settings.MEDIA_ROOT), 'hosts': settings.ALLOWED_HOSTS, "
    "'csrf': settings.CSRF_TRUSTED_ORIGINS, 'tz': settings.TIME_ZONE, "
    "'secure_cookies': settings.SESSION_COOKIE_SECURE}))"
)


OIDC_ENV = {
    "DOGER_OIDC_DISCOVERY_URL": "https://auth.example.org/application/o/doger/.well-known/openid-configuration",
    "DOGER_OIDC_CLIENT_ID": "doger",
    "DOGER_OIDC_CLIENT_SECRET": "secret",
}


def run_settings(extra_env, with_oidc=True):
    env = {k: v for k, v in os.environ.items() if not k.startswith("DOGER_")}
    env["DJANGO_SETTINGS_MODULE"] = "doger.settings"
    if with_oidc:
        env.update(OIDC_ENV)
    env.update(extra_env)
    return subprocess.run(
        [sys.executable, "-c", PRINT_SETTINGS],
        cwd=PROJECT_ROOT, env=env, capture_output=True, text=True, timeout=60,
    )


def test_refuses_to_start_without_a_secret_key(tmp_path):
    result = run_settings({"DOGER_DATA_DIR": str(tmp_path)})

    assert result.returncode != 0
    assert "DOGER_SECRET_KEY is not set" in result.stderr


def test_starts_without_authentik_settings_for_a_local_admin_only_install(tmp_path):
    result = run_settings({"DOGER_SECRET_KEY": "x", "DOGER_DATA_DIR": str(tmp_path)}, with_oidc=False)

    assert result.returncode == 0, result.stderr


def test_refuses_incomplete_authentik_settings(tmp_path):
    result = run_settings({
        "DOGER_SECRET_KEY": "x", "DOGER_DATA_DIR": str(tmp_path), "DOGER_OIDC_CLIENT_ID": "doger",
    }, with_oidc=False)

    assert result.returncode != 0
    assert "DOGER_OIDC_DISCOVERY_URL" in result.stderr
    assert "DOGER_OIDC_CLIENT_SECRET" in result.stderr


def test_refuses_a_base_url_that_is_not_http(tmp_path):
    result = run_settings({
        "DOGER_SECRET_KEY": "x", "DOGER_DATA_DIR": str(tmp_path), "DOGER_BASE_URL": "doger.lan",
    })

    assert result.returncode != 0
    assert "DOGER_BASE_URL" in result.stderr


def test_all_state_lives_under_the_data_dir(tmp_path):
    data = tmp_path / "data"
    result = run_settings({"DOGER_SECRET_KEY": "x", "DOGER_DATA_DIR": str(data)})

    assert result.returncode == 0, result.stderr
    settings = json.loads(result.stdout)
    assert Path(settings["db"]) == data / "db.sqlite3"
    assert Path(settings["media"]) == data / "media"
    assert (data / "media").is_dir()


def test_base_url_sets_allowed_hosts_csrf_origin_and_secure_cookies(tmp_path):
    result = run_settings({
        "DOGER_SECRET_KEY": "x", "DOGER_DATA_DIR": str(tmp_path),
        "DOGER_BASE_URL": "https://gear.example.org/", "DOGER_TIME_ZONE": "Europe/Brussels",
    })

    assert result.returncode == 0, result.stderr
    settings = json.loads(result.stdout)
    assert settings["hosts"] == ["gear.example.org", "localhost", "127.0.0.1"]
    assert settings["csrf"] == ["https://gear.example.org"]
    assert settings["secure_cookies"] is True
    assert settings["tz"] == "Europe/Brussels"


def env_example():
    """The settings .env.example sets, read the way Docker Compose reads an env_file."""
    lines = (PROJECT_ROOT / ".env.example").read_text().splitlines()
    pairs = (line.split("=", 1) for line in lines if line.strip() and not line.lstrip().startswith("#"))
    return {key.strip(): value for key, value in pairs}


def test_starts_with_env_example_once_the_secret_key_is_set(tmp_path):
    # It once pre-filled the authentik discovery URL but not the client: Doger refused to start.
    result = run_settings({**env_example(), "DOGER_SECRET_KEY": "x", "DOGER_DATA_DIR": str(tmp_path)},
                          with_oidc=False)

    assert result.returncode == 0, result.stderr


def test_the_authentik_guide_named_in_messages_exists():
    install = (PROJECT_ROOT / "docs" / "install.md").read_text()
    settings_py = (PROJECT_ROOT / "doger" / "settings.py").read_text()

    assert "## Connect authentik" in install
    assert "docs/install.md, 'Connect authentik'" in settings_py
    assert 'docs/install.md, "Connect authentik"' in (PROJECT_ROOT / ".env.example").read_text()


def test_refuses_a_default_currency_users_cannot_choose(tmp_path):
    # It was accepted: new Users then had a currency their Profile could not show or save.
    result = run_settings({"DOGER_SECRET_KEY": "x", "DOGER_DATA_DIR": str(tmp_path), "DOGER_DEFAULT_CURRENCY": "JPY"})

    assert result.returncode != 0
    assert "DOGER_DEFAULT_CURRENCY" in result.stderr and "NOK" in result.stderr


def test_a_default_currency_in_lower_case_is_accepted(tmp_path):
    result = run_settings({"DOGER_SECRET_KEY": "x", "DOGER_DATA_DIR": str(tmp_path), "DOGER_DEFAULT_CURRENCY": "usd"})

    assert result.returncode == 0, result.stderr


def test_the_default_currency_is_checked_against_the_users_choices():
    from django.conf import settings

    from accounts.models import User

    assert settings.CURRENCIES == tuple(code for code, _ in User.CURRENCIES)
