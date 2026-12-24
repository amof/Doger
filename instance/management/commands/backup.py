"""Ticket 18: a consistent backup of everything Doger stores."""

import shutil
import sqlite3
import tarfile
import tempfile
import time
from datetime import UTC, datetime
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection

from gear.images import forget_old_tmp_images

PREFIX = "doger-"
# Written by docker-entrypoint.sh when a new version brings migrations; a series of its own, so a container
# restarting after a failed migration, and backing up each time, never prunes the regular backups.
BEFORE_MIGRATING_PREFIX = "before-migrating-"
BEFORE_MIGRATING_KEEP = 3
SNAPSHOT_PREFIX = f"{PREFIX}snapshot-"  # the folder holding the database copy while the backup is written
# A .partial file or snapshot folder older than this belongs to a backup that was killed: one that could not
# clean up after itself.
LEFTOVER_MAX_AGE = 24 * 3600


def snapshot_sqlite(source, dest_path):
    """Copy a live SQLite database with the online backup API: consistent even while others write."""
    dest = sqlite3.connect(dest_path)
    try:
        source.backup(dest)
    finally:
        dest.close()


def add_folder(tar, path, arcname):
    """tar.add(), for a folder in use: a photo deleted since the folder was listed is left out."""
    try:
        tar.add(path, arcname=arcname, recursive=False)
        inside = sorted(path.iterdir()) if path.is_dir() else []
    except FileNotFoundError:
        return
    for child in inside:
        add_folder(tar, child, f"{arcname}/{child.name}")


class Command(BaseCommand):
    help = "Write the database (online SQLite backup) and stored images to <data>/backups/, keeping the newest N."

    def add_arguments(self, parser):
        parser.add_argument("--keep", type=int, default=int(getattr(settings, "BACKUP_KEEP", 7)),
                            help="How many backups to keep (default: DOGER_BACKUP_KEEP or 7).")
        parser.add_argument("--before-migrating", action="store_true",
                            help=f"Name it {BEFORE_MIGRATING_PREFIX}<date>-<time>.tar.gz and keep the newest "
                                 f"{BEFORE_MIGRATING_KEEP} such backups, apart from the others.")

    def handle(self, *args, keep, before_migrating=False, **options):
        if keep < 1:
            raise CommandError("--keep must be at least 1.")
        prefix = BEFORE_MIGRATING_PREFIX if before_migrating else PREFIX
        keep = BEFORE_MIGRATING_KEEP if before_migrating else keep
        backup_dir = Path(settings.DATA_DIR) / "backups"
        try:
            backup_dir.mkdir(parents=True, exist_ok=True)
            forget_old_tmp_images()  # images fetched for forms never saved: not worth keeping
            target = self._write(backup_dir, prefix)
        except (OSError, sqlite3.Error, tarfile.TarError) as exc:
            raise CommandError(f"Backup failed: {exc}") from exc
        removed = self._prune(backup_dir, prefix, keep)
        self.stdout.write(f"Backup written: {target}" + (f" (removed {len(removed)} older)" if removed else ""))
        return None

    def _write(self, backup_dir, prefix):
        stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
        target = backup_dir / f"{prefix}{stamp}.tar.gz"
        partial = target.with_suffix(".partial")
        try:
            with tempfile.TemporaryDirectory(dir=backup_dir, prefix=SNAPSHOT_PREFIX) as tmp:
                snapshot = Path(tmp) / "db.sqlite3"
                connection.ensure_connection()
                snapshot_sqlite(connection.connection, snapshot)
                with tarfile.open(partial, "w:gz") as tar:
                    tar.add(snapshot, arcname="db.sqlite3")
                    media = Path(settings.MEDIA_ROOT)
                    if media.is_dir():
                        add_folder(tar, media, "media")
            partial.replace(target)
        except BaseException:
            partial.unlink(missing_ok=True)  # half a backup, on what may be a full disk
            raise
        return target

    def _prune(self, backup_dir, prefix, keep):
        backups = sorted(backup_dir.glob(f"{prefix}*.tar.gz"))
        old = backups[:-keep]
        for path in old:
            path.unlink()
        leftovers = [*backup_dir.glob(f"{PREFIX}*.partial"), *backup_dir.glob(f"{BEFORE_MIGRATING_PREFIX}*.partial"),
                     *backup_dir.glob(f"{SNAPSHOT_PREFIX}*")]
        for path in leftovers:
            if time.time() - path.stat().st_mtime > LEFTOVER_MAX_AGE:
                if path.is_dir():
                    shutil.rmtree(path, ignore_errors=True)
                else:
                    path.unlink(missing_ok=True)
        return old
