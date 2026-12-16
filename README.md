<img src="static/doger/logo.svg" alt="Doger logo: a gear tag with a D" width="54" height="72">

# Doger

A self-hosted gear tracker for trekking: what you own, what you pack for an outing, and how much each piece gets used. A self-hosted alternative to LighterPack, and the successor of the original Doger desktop app.

The vocabulary used everywhere (Gear Item, Pack List, Trek, Base Weight…) is defined in [GLOSSARY.md](GLOSSARY.md). What changed in each version is in [CHANGELOG.md](CHANGELOG.md).

| | |
|---|---|
| ![The Gear inventory: Gear Items by Category, with weight, Usage and price](docs/screenshots/inventory.png) | ![A Pack List in the editor, with its Base Weight and Target](docs/screenshots/pack-list.png) |
| **Gear**: everything you own, with how much each piece gets used. | **Pack Lists**: what you bring for a kind of outing, and what it weighs. |
| ![The statistics of a Pack List: Swaps, what Treks did, heaviest Entries](docs/screenshots/statistics.png) | ![A Planned Trek's packing checklist](docs/screenshots/trek.png) |
| **Statistics**: lighter Swaps, what your Treks really carried, where the weight is. | **Treks**: a packing checklist, then a record of what was carried. |

<sub>Screenshots use made-up data.</sub>

## Run it with Docker

Doger runs as a single container that serves plain HTTP on port 8000. Put it behind the reverse proxy you already use (Traefik, Caddy, Nginx Proxy Manager…), which handles the domain name and HTTPS. Port 8000 is reachable only from the same machine (`127.0.0.1`), so nobody can bypass the proxy; if your proxy runs on another machine, or reaches Doger through the host's network address, set `DOGER_LISTEN=8000` in `.env`.

1. Copy the example settings and fill them in:

   ```sh
   cp .env.example .env
   python -c "import secrets; print(secrets.token_urlsafe(50))"   # paste as DOGER_SECRET_KEY
   ```

   Set `DOGER_BASE_URL` to the public address of Doger, for example `https://doger.example.org`. The three `DOGER_OIDC_*` values connect authentik (see below); you can leave them empty at first.

2. Fetch the image and start:

   ```sh
   docker compose pull && docker compose up -d
   ```

   This runs the latest release, published to `ghcr.io/amof/doger`; the page footer shows its version, for example "v0.1.0". To stay on one release, set `DOGER_VERSION=0.1.0` in `.env`.

   To build from this checkout instead, run `bin/build && docker compose up -d`. `bin/build` runs `docker compose build` with the current git commit, which the footer then shows next to the version (for example "v0.1.0 · 855279c"); a clean checkout of a version tag shows just the version. A plain `docker compose build` works too; the footer then says "dev".

3. Check it is healthy:

   ```sh
   docker compose ps          # STATUS shows "healthy"
   curl http://localhost:8000/healthz
   ```

4. Open Doger in your browser. It shows the **setup page**: enter the setup code from the logs, create the local admin account (username and password) and choose the time zone.

   ```sh
   docker compose logs doger | grep -A2 "setup code"
   # or a fresh code:
   docker compose exec doger python manage.py setup_code
   ```

   The setup code makes sure only someone with access to the server can finish the setup. Once done, the setup page is gone.

Database migrations run automatically every time the container starts, so upgrading is `docker compose pull && docker compose up -d` (or `git pull && bin/build && docker compose up -d` when you build it yourself).

### Connect authentik

Apart from the local admin, everyone signs in through authentik, and a Doger account is created automatically the first time someone signs in. Who may use Doger is decided in authentik. Without the `DOGER_OIDC_*` settings, only the local admin can sign in.

1. In authentik, go to **Applications → Providers → Create**, choose **OAuth2/OpenID Provider**, and set:
   - **Name**: `Doger`
   - **Authorization flow**: your usual one (for example *default-provider-authorization-implicit-consent*)
   - **Client type**: *Confidential*
   - **Redirect URIs**: *Strict*, `https://doger.example.org/auth/callback/` (your `DOGER_BASE_URL` followed by `/auth/callback/`, with the trailing slash)
   - **Signing key**: any certificate, for example *authentik Self-signed Certificate*
   - **Scopes**: keep `openid`, `email` and `profile`

   Copy the **Client ID** and **Client Secret** into `DOGER_OIDC_CLIENT_ID` and `DOGER_OIDC_CLIENT_SECRET`.
2. Go to **Applications → Applications → Create**: name `Doger`, slug `doger`, provider `Doger`, launch URL your `DOGER_BASE_URL`.
3. Set `DOGER_OIDC_DISCOVERY_URL` to `https://<your authentik>/application/o/doger/.well-known/openid-configuration` (replace `doger` if you chose another slug).
4. To limit who can use Doger, open the application's **Policy / Group / User Bindings** tab and bind the group (or users) allowed in. Without a binding, every authentik user can sign in.

Restart Doger (`docker compose up -d`) after changing `.env`.

#### When authentik is down

The local admin created on the setup page signs in with a password: on the sign-in page, open **Local admin**. The admin can also reach Django's admin pages at `/admin/`, for example to change the time zone (**Instance settings**). To reset its password:

```sh
docker compose exec doger python manage.py changepassword admin
```

After 5 wrong passwords for one account within 15 minutes, that account cannot sign in with a password, on either sign-in page, until those 15 minutes have passed. To lift the lock at once, restart the container: `docker compose restart doger`.

### Your data

Everything Doger stores (the SQLite database and images) is in the `doger-data` volume, mounted at `/data` in the container. That volume is the only thing to back up or move.

Each User can also take their own data with them: on the Profile, **Download all my data** gives one file (an Archive) with their Gear Items and photos, Pack Lists and Treks, and **Import** brings such a file into any Doger, adding only what that User does not have yet. An Archive can be up to 200 MB; if your reverse proxy limits upload sizes, allow that much on `/auth/me/import/`.

The container runs as user and group `1000:1000` by default. To use another user, set `DOGER_UID` and `DOGER_GID` in `.env`. If you replace the named volume with a folder on the host, make sure that user can write to it:

```sh
sudo chown -R 1000:1000 /srv/doger-data
```

### Backups

Copying the SQLite file while Doger runs can produce a broken copy, so use the backup command. It writes the database (with SQLite's online backup, safe while Doger is in use) and all images to `/data/backups/doger-<date>-<time>.tar.gz`, and keeps the newest 7 (`DOGER_BACKUP_KEEP`, or `--keep N`):

```sh
docker compose exec doger backup
```

Run it from the host's cron, for example every night at 03:00 (adapt the path to your compose folder):

```cron
0 3 * * * cd /srv/doger && docker compose exec -T doger backup >> /var/log/doger-backup.log 2>&1
```

It exits with an error when the backup fails, so cron can alert you. Copy `/data/backups` somewhere else too (another disk or machine): a backup on the same volume does not survive losing the volume.

To restore a backup:

```sh
docker compose stop doger
docker compose run --rm --no-deps --entrypoint sh -v "$PWD/doger-20261215-030000.tar.gz:/restore.tar.gz:ro" doger \
  -c 'rm -rf /data/db.sqlite3* /data/media && tar -xzf /restore.tar.gz -C /data'
docker compose start doger
```

### Settings

All settings are environment variables starting with `DOGER_`; see [.env.example](.env.example).

| Variable | Required | Default | Meaning |
|---|---|---|---|
| `DOGER_SECRET_KEY` | yes | — | Long random string used to sign sessions. Doger refuses to start without it. |
| `DOGER_BASE_URL` | yes | `http://localhost:8000` | Public address of Doger, as reached through your reverse proxy. |
| `DOGER_OIDC_DISCOVERY_URL` | no¹ | — | authentik's OpenID configuration URL for the Doger application. |
| `DOGER_OIDC_CLIENT_ID` | no¹ | — | Client ID of the authentik provider. |
| `DOGER_OIDC_CLIENT_SECRET` | no¹ | — | Client Secret of the authentik provider. |
| `DOGER_OIDC_SCOPES` | no | `openid email profile` | Scopes requested at sign-in. |
| `DOGER_TIME_ZONE` | no | `UTC` | Time zone pre-selected on the setup page; afterwards the one chosen there applies. |
| `DOGER_DEFAULT_UNITS` | no | `metric` | Units for new Users: `metric` or `imperial`. Each User can change theirs. |
| `DOGER_DEFAULT_CURRENCY` | no | `EUR` | Currency for new Users' prices (EUR, USD, GBP, CHF, CAD, AUD, SEK, NOK). |
| `DOGER_BACKUP_KEEP` | no | `7` | How many backups the `backup` command keeps. |
| `DOGER_VERSION` | no | `latest` | Which published image `compose.yaml` runs: `latest`, a release such as `0.1.0`, or `main` for the development build. |
| `DOGER_LISTEN` | no | `127.0.0.1:8000` | Where Doger listens on the host (read by `compose.yaml`). `8000` listens on every address. |
| `DOGER_UID` / `DOGER_GID` | no | `1000` | User and group the container runs as. |
| `DOGER_LOG_LEVEL` | no | `INFO` | Log level. |
| `DOGER_DATA_DIR` | no | `/data` | Where state is stored. Leave as is in Docker. |

¹ Set all three to enable sign-in with authentik, or none of them for a local-admin-only install.

## Develop

Requires [uv](https://docs.astral.sh/uv/) and Python 3.15 (uv installs it if needed).

```sh
uv sync
export DOGER_SECRET_KEY=dev DOGER_DATA_DIR=./data DOGER_DEBUG=true
# optional: DOGER_OIDC_DISCOVERY_URL, DOGER_OIDC_CLIENT_ID, DOGER_OIDC_CLIENT_SECRET for a dev provider in authentik
uv run python manage.py migrate
uv run python manage.py setup_code   # the code for the setup page
uv run python manage.py runserver
```

Run the tests:

```sh
uv run pytest
```

The tests use their own settings (`doger/test_settings.py`) and need no environment variables; authentik is mocked.

### Continuous integration and releases

GitHub Actions ([.github/workflows/ci.yml](.github/workflows/ci.yml)) runs the tests on every push and pull request, then publishes the image to `ghcr.io/amof/doger`:

- every push to `main` publishes `main` and `sha-<commit>`, a development build whose footer shows "v0.1.0 · <commit>";
- a version tag publishes a release: `v0.1.0` gives `0.1.0`, `0.1` and `latest`, and its footer shows just "v0.1.0".

To release, set the new version in `pyproject.toml`, move the changes under `[Unreleased]` in [CHANGELOG.md](CHANGELOG.md) to a new version heading, commit, then tag that commit and push the tag:

```sh
git tag -a v0.2.0 -m "Doger 0.2.0" && git push origin v0.2.0
```

The workflow refuses a tag that is not `v` followed by the version in `pyproject.toml`.
