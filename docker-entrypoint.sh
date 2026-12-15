#!/bin/sh
# Apply database migrations on every start, then hand over to the server.
set -eu
python manage.py migrate --noinput
exec "$@"
