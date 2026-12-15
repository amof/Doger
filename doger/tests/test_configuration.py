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


def run_settings(extra_env):
    env = {k: v for k, v in os.environ.items() if not k.startswith("DOGER_")}
    env["DJANGO_SETTINGS_MODULE"] = "doger.settings"
    env.update(extra_env)
    return subprocess.run(
        [sys.executable, "-c", PRINT_SETTINGS],
        cwd=PROJECT_ROOT, env=env, capture_output=True, text=True, timeout=60,
    )


def test_refuses_to_start_without_a_secret_key(tmp_path):
    result = run_settings({"DOGER_DATA_DIR": str(tmp_path)})

    assert result.returncode != 0
    assert "DOGER_SECRET_KEY is not set" in result.stderr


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
