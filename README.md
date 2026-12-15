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

   Set `DOGER_BASE_URL` to the public address of Doger, for example `https://doger.example.org`, and fill in the three `DOGER_OIDC_*` values from authentik (next section).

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

### Connect authentik

Doger has no passwords of its own: everyone signs in through authentik, and a Doger account is created automatically the first time someone signs in. Who may use Doger is decided in authentik.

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

#### Emergency admin

If authentik is down or a setting is wrong, you can still reach Django's admin pages with a local account made from the command line:

```sh
docker compose exec doger python manage.py createsuperuser
```

Then sign in at `https://doger.example.org/admin/`. The normal pages never offer a password form.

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
| `DOGER_OIDC_DISCOVERY_URL` | yes | — | authentik's OpenID configuration URL for the Doger application. |
| `DOGER_OIDC_CLIENT_ID` | yes | — | Client ID of the authentik provider. |
| `DOGER_OIDC_CLIENT_SECRET` | yes | — | Client Secret of the authentik provider. |
| `DOGER_OIDC_SCOPES` | no | `openid email profile` | Scopes requested at sign-in. |
| `DOGER_TIME_ZONE` | no | `UTC` | Time zone, e.g. `Europe/Brussels`. |
| `DOGER_UID` / `DOGER_GID` | no | `1000` | User and group the container runs as. |
| `DOGER_LOG_LEVEL` | no | `INFO` | Log level. |
| `DOGER_DATA_DIR` | no | `/data` | Where state is stored. Leave as is in Docker. |

## Develop

Requires [uv](https://docs.astral.sh/uv/) and Python 3.15 (uv installs it if needed).

```sh
uv sync
export DOGER_SECRET_KEY=dev DOGER_DATA_DIR=./data DOGER_DEBUG=true
export DOGER_OIDC_DISCOVERY_URL=... DOGER_OIDC_CLIENT_ID=... DOGER_OIDC_CLIENT_SECRET=...   # a dev provider in authentik
uv run python manage.py migrate
uv run python manage.py runserver
```

Run the tests:

```sh
uv run pytest
```

The tests use their own settings (`doger/test_settings.py`) and need no environment variables; authentik is mocked.
