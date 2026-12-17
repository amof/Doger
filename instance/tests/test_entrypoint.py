"""docker-entrypoint.sh: migrations on every start, after a backup when there are any to apply."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def start(data_dir):
    """Run the entrypoint as the container does, with `true` standing for the server."""
    env = {k: v for k, v in os.environ.items() if not k.startswith(("DOGER_", "DJANGO_"))}
    env.update(DOGER_SECRET_KEY="x", DOGER_DATA_DIR=str(data_dir),
               PATH=f"{Path(sys.executable).parent}{os.pathsep}{env.get('PATH', '')}")
    return subprocess.run(["sh", str(PROJECT_ROOT / "docker-entrypoint.sh"), "true"], cwd=PROJECT_ROOT, env=env,
                          capture_output=True, text=True, timeout=120)


def manage(data_dir, *args):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("DOGER_", "DJANGO_"))}
    env.update(DOGER_SECRET_KEY="x", DOGER_DATA_DIR=str(data_dir))
    subprocess.run([sys.executable, "manage.py", *args], cwd=PROJECT_ROOT, env=env, check=True,
                   capture_output=True, timeout=120)


def backups(data_dir):
    return sorted(p.name for p in (data_dir / "backups").glob("*.tar.gz")) if (data_dir / "backups").exists() else []


@pytest.mark.django_db
def test_a_new_install_is_migrated_without_a_backup(tmp_path):
    result = start(tmp_path)

    assert result.returncode == 0, result.stderr
    assert (tmp_path / "db.sqlite3").exists() and backups(tmp_path) == []


@pytest.mark.django_db
def test_a_start_with_nothing_to_migrate_makes_no_backup(tmp_path):
    manage(tmp_path, "migrate")

    result = start(tmp_path)

    assert result.returncode == 0, result.stderr
    assert backups(tmp_path) == []


@pytest.mark.django_db
def test_a_start_with_migrations_to_apply_backs_up_first(tmp_path):
    manage(tmp_path, "migrate")
    manage(tmp_path, "migrate", "gear", "0005")  # as if the new version brought gear 0006

    result = start(tmp_path)

    assert result.returncode == 0, result.stderr
    [backup] = backups(tmp_path)
    assert backup.startswith("before-migrating-")
    manage(tmp_path, "migrate", "--check")  # and then migrated
