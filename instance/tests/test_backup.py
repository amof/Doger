"""Ticket 18: the backup command."""

import sqlite3
import tarfile

import pytest
from django.core.management import CommandError, call_command

from instance.management.commands.backup import snapshot_sqlite


@pytest.fixture
def data_dir(settings, tmp_path):
    settings.DATA_DIR = tmp_path
    settings.MEDIA_ROOT = tmp_path / "media"
    (tmp_path / "media" / "gear").mkdir(parents=True)
    (tmp_path / "media" / "gear" / "x-mid.jpg").write_bytes(b"\xff\xd8 fake jpeg")
    return tmp_path


def backups(data_dir):
    return sorted((data_dir / "backups").glob("doger-*.tar.gz"))


@pytest.mark.django_db(transaction=True)
def test_backup_contains_the_database_and_images_and_restores(data_dir, django_user_model, tmp_path_factory):
    user = django_user_model.objects.create(username="hiker")
    user.gear_items.create(name="X-Mid 1", category=user.categories.get(name="Shelter"), weight_grams=794)

    call_command("backup")

    [archive] = backups(data_dir)
    restore = tmp_path_factory.mktemp("restore")
    with tarfile.open(archive) as tar:
        tar.extractall(restore, filter="data")
    assert (restore / "media" / "gear" / "x-mid.jpg").read_bytes() == b"\xff\xd8 fake jpeg"
    db = sqlite3.connect(restore / "db.sqlite3")
    assert db.execute("PRAGMA integrity_check").fetchone() == ("ok",)
    assert db.execute("SELECT name, weight_grams FROM gear_gearitem").fetchall() == [("X-Mid 1", 794)]
    db.close()


def test_snapshot_is_consistent_while_another_connection_is_writing(tmp_path):
    live = tmp_path / "live.sqlite3"
    setup = sqlite3.connect(live)
    setup.execute("PRAGMA journal_mode=WAL")
    setup.execute("CREATE TABLE gear (name TEXT)")
    setup.execute("INSERT INTO gear VALUES ('committed')")
    setup.commit()
    setup.close()

    writer = sqlite3.connect(live)
    writer.execute("BEGIN IMMEDIATE")
    writer.execute("INSERT INTO gear VALUES ('not yet committed')")
    reader = sqlite3.connect(live)
    try:
        snapshot_sqlite(reader, tmp_path / "snap.sqlite3")
    finally:
        writer.rollback()
        writer.close()
        reader.close()

    snap = sqlite3.connect(tmp_path / "snap.sqlite3")
    assert snap.execute("SELECT name FROM gear").fetchall() == [("committed",)]
    snap.close()


@pytest.mark.django_db(transaction=True)
def test_keeps_only_the_newest_backups(data_dir):
    folder = data_dir / "backups"
    folder.mkdir()
    for day in range(1, 6):
        (folder / f"doger-2026120{day}-120000.tar.gz").write_bytes(b"old")
    (folder / "notes.txt").write_text("not a backup")

    call_command("backup", keep=3)

    names = [p.name for p in backups(data_dir)]
    assert len(names) == 3
    assert names[:2] == ["doger-20261204-120000.tar.gz", "doger-20261205-120000.tar.gz"]
    assert (folder / "notes.txt").exists()


@pytest.mark.django_db(transaction=True)
def test_keep_comes_from_settings_by_default(data_dir, settings):
    settings.BACKUP_KEEP = 1
    folder = data_dir / "backups"
    folder.mkdir()
    (folder / "doger-20260101-000000.tar.gz").write_bytes(b"old")

    call_command("backup")

    assert len(backups(data_dir)) == 1


@pytest.mark.django_db(transaction=True)
def test_failure_raises_a_command_error(settings, tmp_path):
    blocker = tmp_path / "not-a-folder"
    blocker.write_text("x")
    settings.DATA_DIR = blocker  # backups/ cannot be created inside a file

    with pytest.raises(CommandError, match="Backup failed"):
        call_command("backup")


def test_keep_must_be_positive():
    with pytest.raises(CommandError):
        call_command("backup", keep=0)


@pytest.mark.django_db(transaction=True)
def test_backup_first_forgets_old_fetched_images(data_dir, tmp_path_factory):
    import os
    import time

    folder = data_dir / "media" / "tmp" / "7"
    folder.mkdir(parents=True)
    old, fresh = folder / ("a" * 32 + ".webp"), folder / ("b" * 32 + ".webp")
    for path, hours_old in ((old, 48), (fresh, 1)):
        path.write_bytes(b"webp")
        os.utime(path, (time.time() - hours_old * 3600,) * 2)

    call_command("backup")

    assert not old.exists() and fresh.exists()
    with tarfile.open(backups(data_dir)[0]) as tar:
        assert "media/tmp/7/" + old.name not in tar.getnames()


@pytest.mark.django_db(transaction=True)
def test_a_photo_deleted_while_the_backup_runs_is_left_out(data_dir, monkeypatch):
    # The whole backup failed for it.
    photos = data_dir / "media" / "gear"
    (photos / "a-first.jpg").write_bytes(b"first")
    (photos / "z-last.jpg").write_bytes(b"last")
    real_add = tarfile.TarFile.add

    def add(tar, name, arcname=None, *args, **kwargs):
        if str(arcname).endswith("a-first.jpg"):  # the folder was listed: the next one goes now
            (photos / "x-mid.jpg").unlink()
        return real_add(tar, name, arcname, *args, **kwargs)

    monkeypatch.setattr(tarfile.TarFile, "add", add)

    call_command("backup")

    with tarfile.open(backups(data_dir)[0]) as tar:
        assert tar.getnames() == ["db.sqlite3", "media", "media/gear", "media/gear/a-first.jpg", "media/gear/z-last.jpg"]
        assert tar.extractfile("media/gear/z-last.jpg").read() == b"last"


@pytest.mark.django_db(transaction=True)
def test_a_failed_backup_leaves_no_partial_file(data_dir, monkeypatch):
    real_add = tarfile.TarFile.add

    def disk_full(tar, name, arcname=None, **kwargs):
        if arcname == "media":
            raise OSError(28, "No space left on device")
        return real_add(tar, name, arcname, **kwargs)

    monkeypatch.setattr(tarfile.TarFile, "add", disk_full)

    with pytest.raises(CommandError, match="No space left"):
        call_command("backup")

    assert [p.name for p in (data_dir / "backups").iterdir()] == []


@pytest.mark.django_db(transaction=True)
def test_what_a_backup_killed_long_ago_left_is_pruned(data_dir):
    import os
    import time

    backup_dir = data_dir / "backups"
    backup_dir.mkdir()
    killed = backup_dir / "doger-20261201-030000.tar.partial"
    running = backup_dir / "doger-20261217-030000.tar.partial"  # another backup, still writing
    for path in (killed, running):
        path.write_bytes(b"half a backup")
    killed_snapshot = backup_dir / "doger-snapshot-abc123"  # the database copy it was archiving
    killed_snapshot.mkdir()
    (killed_snapshot / "db.sqlite3").write_bytes(b"a copy of the database")
    for path in (killed, killed_snapshot):
        os.utime(path, (time.time() - 2 * 24 * 3600,) * 2)

    call_command("backup")

    assert not killed.exists() and not killed_snapshot.exists()
    assert running.exists()


@pytest.mark.django_db(transaction=True)
def test_backups_before_migrating_are_a_series_of_their_own(data_dir):
    # A migration that fails makes the container restart and back up again: that must not prune the nightly ones.
    folder = data_dir / "backups"
    folder.mkdir()
    nightly = [folder / f"doger-2026120{day}-030000.tar.gz" for day in range(1, 8)]
    earlier = [folder / f"before-migrating-2026110{n}-100000.tar.gz" for n in range(1, 4)]
    for path in nightly + earlier:
        path.write_bytes(b"old")

    call_command("backup", before_migrating=True)

    assert all(path.exists() for path in nightly)
    kept = sorted(p.name for p in folder.glob("before-migrating-*.tar.gz"))
    assert len(kept) == 3 and kept[:2] == [earlier[1].name, earlier[2].name]
    with tarfile.open(folder / kept[2]) as tar:
        assert "db.sqlite3" in tar.getnames()
