# Doger

A self-hosted gear tracker for trekking: what you own, what you pack for an outing, and how much each piece gets used. A self-hosted alternative to LighterPack, and the successor of the original Doger desktop app.

The vocabulary used everywhere (Gear Item, Pack List, Trek, Base Weight…) is defined in [GLOSSARY.md](GLOSSARY.md). Design decisions are recorded in [docs/adr/](docs/adr/). Static design mockups live in [mockups/](mockups/index.html).

## Run it with Docker

Doger runs as a single container that serves plain HTTP on port 8000. Put it behind the reverse proxy you already use (Traefik, Caddy, Nginx Proxy Manager…), which handles the domain name and HTTPS.

1. Copy the example settings and fill them in:

   ```sh
   cp .env.example .env
   python -c "import secrets; print(secrets.token_urlsafe(50))"   # paste as DOGER_SECRET_KEY
   ```

   Set `DOGER_BASE_URL` to the public address of Doger, for example `https://doger.example.org`.

2. Build and start:

   ```sh
   docker compose up -d --build
   ```

3. Check it is healthy:

   ```sh
   docker compose ps          # STATUS shows "healthy"
   curl http://localhost:8000/healthz
   ```

Database migrations run automatically every time the container starts, so upgrading is `git pull && docker compose up -d --build`.

### Your data

Everything Doger stores (the SQLite database and images) is in the `doger-data` volume, mounted at `/data` in the container. That volume is the only thing to back up or move.

The container runs as user and group `1000:1000` by default. To use another user, set `DOGER_UID` and `DOGER_GID` in `.env`. If you replace the named volume with a folder on the host, make sure that user can write to it:

```sh
sudo chown -R 1000:1000 /srv/doger-data
```

### Settings

All settings are environment variables starting with `DOGER_`; see [.env.example](.env.example).

| Variable | Required | Default | Meaning |
|---|---|---|---|
| `DOGER_SECRET_KEY` | yes | — | Long random string used to sign sessions. Doger refuses to start without it. |
| `DOGER_BASE_URL` | yes | `http://localhost:8000` | Public address of Doger, as reached through your reverse proxy. |
| `DOGER_TIME_ZONE` | no | `UTC` | Time zone, e.g. `Europe/Brussels`. |
| `DOGER_UID` / `DOGER_GID` | no | `1000` | User and group the container runs as. |
| `DOGER_LOG_LEVEL` | no | `INFO` | Log level. |
| `DOGER_DATA_DIR` | no | `/data` | Where state is stored. Leave as is in Docker. |

## Develop

Requires [uv](https://docs.astral.sh/uv/) and Python 3.14.

```sh
uv sync
export DOGER_SECRET_KEY=dev DOGER_DATA_DIR=./data DOGER_DEBUG=true
uv run python manage.py migrate
uv run python manage.py runserver
```

Run the tests:

```sh
uv run pytest
```

The tests use their own settings (`doger/test_settings.py`) and need no environment variables.
