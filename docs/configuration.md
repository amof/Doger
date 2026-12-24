# Configuration

All settings are environment variables starting with `DOGER_`; see [.env.example](../.env.example).

| Variable | Required | Default | Meaning |
|---|---|---|---|
| `DOGER_SECRET_KEY` | yes | — | Long random string used to sign sessions. Doger refuses to start without it. |
| `DOGER_BASE_URL` | yes | `http://localhost:8000` | Public address of Doger, as reached through your reverse proxy. |
| `DOGER_OIDC_DISCOVERY_URL` | no¹ | — | authentik's OpenID configuration URL for the Doger application. |
| `DOGER_OIDC_CLIENT_ID` | no¹ | — | Client ID of the authentik provider. |
| `DOGER_OIDC_CLIENT_SECRET` | no¹ | — | Client Secret of the authentik provider. |
| `DOGER_OIDC_SCOPES` | no | `openid email profile` | Scopes requested at sign-in. |
| `DOGER_OIDC_ISSUER` | no | — | The `issuer` in authentik's OpenID configuration. Needed only when the provider's Issuer mode is *Same identifier is used for all providers*. |
| `DOGER_TIME_ZONE` | no | `UTC` | Time zone pre-selected on the setup page; afterwards the one chosen there applies. |
| `DOGER_DEFAULT_UNITS` | no | `metric` | Units for new Users: `metric` or `imperial`. Each User can change theirs. |
| `DOGER_DEFAULT_CURRENCY` | no | `EUR` | Currency for new Users' prices (EUR, USD, GBP, CHF, CAD, AUD, SEK, NOK). |
| `DOGER_BACKUP_KEEP` | no | `7` | How many backups the `backup` command keeps. |
| `DOGER_VERSION` | no | `latest` | Which published image `compose.yaml` runs: `latest` (the newest release), or a release such as `0.1.0` or `0.1`. |
| `DOGER_LISTEN` | no | `127.0.0.1:8000` | Where Doger listens on the host (read by `compose.yaml`). `8000` listens on every address: then only your proxy may reach it (see [Install](install.md)). |
| `DOGER_UID` / `DOGER_GID` | no | `1000` | User and group the container runs as. |
| `DOGER_LOG_LEVEL` | no | `INFO` | Log level. |
| `DOGER_DATA_DIR` | no | `/data` | Where state is stored. Leave as is in Docker. |

¹ Set all three to enable sign-in with authentik, or none of them: then everyone signs in with a password.

Who may join without authentik, and how much space their photos may take, is set in Doger, on the **Users** page: see [Let others in](install.md#let-others-in).

Restart Doger (`docker compose up -d`) after changing `.env`.
