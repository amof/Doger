#!/bin/sh
# Apply database migrations on every start, then hand over to the server.
set -eu
# A migration cannot be undone: when this version brings some, back up first, so going back to the previous
# version keeps the data. If the backup fails, Doger does not start rather than migrate without one.
# (Look for the database before asking Django: asking creates it.)
if [ -f "${DOGER_DATA_DIR:-/data}/db.sqlite3" ] && ! python manage.py migrate --check >/dev/null 2>&1; then
    echo "This version changes the database: backing it up first, to /data/backups/before-migrating-*.tar.gz."
    python manage.py backup --before-migrating
fi
python manage.py migrate --noinput
exec "$@"
