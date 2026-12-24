# Install Doger

Doger runs as a single container that serves plain HTTP on port 8000. Put it behind the reverse proxy you already use (Traefik, Caddy, Nginx Proxy Manager…), which handles the domain name and HTTPS. Port 8000 is reachable only from the same machine (`127.0.0.1`), so nobody can bypass the proxy; if your proxy runs on another machine, or reaches Doger through the host's network address, set `DOGER_LISTEN=8000` in `.env`.

Port 8000 must only ever be reached by your proxy. Doger serves plain HTTP there and believes the `X-Forwarded-Proto` header the proxy adds to say a request came over HTTPS, which anyone reaching port 8000 directly could send too. So with `DOGER_LISTEN=8000`, let only the proxy's machine through a firewall, and give browsers the proxy's HTTPS address alone.

## Run it with Docker

Get [compose.yaml](../compose.yaml) and [.env.example](../.env.example) from this repository (or clone it), then:

1. Copy the example settings and fill them in:

   ```sh
   cp .env.example .env
   python -c "import secrets; print(secrets.token_urlsafe(50))"   # paste as DOGER_SECRET_KEY
   ```

   Set `DOGER_BASE_URL` to the public address of Doger, for example `https://doger.example.org`. The three `DOGER_OIDC_*` values connect authentik (see below); leave them empty if you do not use it, or at first.

2. Fetch the image and start:

   ```sh
   docker compose pull && docker compose up -d
   ```

   This runs the latest release, published to `ghcr.io/amof/doger`; the page footer (on phones, the end of the Profile) shows its version, for example "v0.1.0". To stay on one release, set `DOGER_VERSION=0.1.0` in `.env`.

   To build from a checkout of this repository instead, run `bin/build && docker compose up -d`. `bin/build` runs `docker compose build` with the current git commit, which the footer then shows next to the version (for example "v0.1.0 · 855279c"); a clean checkout of a version tag shows just the version. A plain `docker compose build` works too; the footer then says "dev".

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

Database migrations run automatically every time the container starts: see [Upgrade](#upgrade).

## Compress pages at the reverse proxy

Doger's pages are plain HTML that compresses to a tenth of its size or less: an inventory of 150 Gear Items is 133 KB, 9 KB compressed. That matters most on a phone with a weak signal, where the Trek checklist is used. Doger compresses its scripts and styles itself, but leaves pages to the reverse proxy, which can use better methods (zstd, Brotli) and knows not to compress photos, which already are. Not every proxy does it by default:

- **Caddy**: add `encode zstd gzip` to the site block, next to `reverse_proxy`.
- **Traefik**: add a `compress` middleware to Doger's router, for example with the labels `traefik.http.middlewares.doger-compress.compress=true` and `traefik.http.routers.doger.middlewares=doger-compress`.
- **nginx**, including Nginx Proxy Manager (in the proxy host's **Advanced** tab): `gzip on;` compresses HTML.

## Let others in

People use Doger with a password it keeps, through [authentik](#connect-authentik), or both. For passwords there is nothing to configure: as the local admin, open **Profile → Users**.

- **Invite someone** makes a link that works once, for 7 days. Send it yourself, as Doger sends no email: whoever opens it chooses a username and a password. Copy it at once, it is not shown again.
- **Anyone can register**, off by default, lets whoever reaches the sign-in page create an account and use it at once. Leave it off if you want to choose who comes in. At most 20 people an hour can register, for the whole installation.
- **Photos of each User** limits the space everyone's photos take, 500 MB each by default; you have no limit. It counts photos only, not what people type.
- **Reset password**, under **⋯**, makes a link that works once, for 24 hours, for someone who forgot theirs.
- **Disable** signs someone out, refuses every way in and stops their Share Links, until you enable them again. **Delete** removes them with everything they have.

The page shows who there is, how they sign in and when they last did, and nothing of their gear. Everyone changes their own password on their Profile.

## Connect authentik

Someone who signs in through authentik gets a Doger account automatically the first time. authentik decides who may sign in through it, and Doger who may with a password: someone who has both must be removed from both. Without the `DOGER_OIDC_*` settings, everyone signs in with a password.

Someone who already has a password in Doger can choose **Link authentik** on their Profile, and then signs in either way. Someone who came through authentik cannot add a password.

1. In authentik, go to **Applications → Providers → Create**, choose **OAuth2/OpenID Provider**, and set:
   - **Name**: `Doger`
   - **Authorization flow**: your usual one (for example *default-provider-authorization-implicit-consent*)
   - **Client type**: *Confidential*
   - **Redirect URIs**: *Strict*, `https://doger.example.org/auth/callback/` (your `DOGER_BASE_URL` followed by `/auth/callback/`, with the trailing slash)
   - **Signing key**: any certificate, for example *authentik Self-signed Certificate*
   - **Scopes**: keep `openid`, `email` and `profile`

   Copy the **Client ID** and **Client Secret** into `DOGER_OIDC_CLIENT_ID` and `DOGER_OIDC_CLIENT_SECRET`.
2. Go to **Applications → Applications → Create**: name `Doger`, slug `doger`, provider `Doger`, launch URL your `DOGER_BASE_URL`.
3. Set `DOGER_OIDC_DISCOVERY_URL` to `https://<your authentik>/application/o/doger/.well-known/openid-configuration` (replace `doger` if you chose another slug). If the provider's **Issuer mode** is *Same identifier is used for all providers*, also set `DOGER_OIDC_ISSUER` to the `issuer` shown at that address, exactly as written there, usually `https://<your authentik>/`. Do not change the mode once people use Doger: it knows them by the issuer, and would give each a new, empty account.
4. To limit who can use Doger, open the application's **Policy / Group / User Bindings** tab and bind the group (or users) allowed in. Without a binding, every authentik user can sign in.

Restart Doger (`docker compose up -d`) after changing `.env`.

Doger asks authentik again 12 hours after each sign-in through it, however much the person used Doger since: someone you disable or remove in authentik loses that way into Doger within 12 hours. A password they also have in Doger still works, until you disable them on the **Users** page. While they may still sign in to authentik, this goes there and back to the same page, usually without asking anything.

Signing out of Doger ends Doger's session; the page that follows offers to sign out of authentik too, which matters on a computer others use. For that to end the authentik sign-in itself, set the provider's **Invalidation flow** to *default-invalidation-flow* (the provider's default ends only Doger's session in authentik). To come back to Doger's page afterwards, add `https://doger.example.org/auth/signed-out/` to the provider's **Redirect URIs**, as a logout URI where your authentik version asks for its type.

### When authentik is down

Everyone who has a password signs in with it, the local admin created on the setup page among them. The admin can also reach Django's admin pages at `/admin/`, for example to change the time zone (**Instance settings**). To reset the local admin's password:

```sh
docker compose exec doger python manage.py changepassword admin
```

After 5 wrong passwords for one account within 15 minutes, that account cannot sign in with a password, on either sign-in page, until those 15 minutes have passed. To lift the lock at once, restart the container: `docker compose restart doger`.

## Your data

Everything Doger stores (the SQLite database and images) is in the `doger-data` volume, mounted at `/data` in the container. That volume is the only thing to back up or move.

Each User can also take their own data with them: on the Profile, **Download all my data** gives one file (an Archive) with their Gear Items and photos, Pack Lists and Treks, and **Import** brings such a file into any Doger, adding only what that User does not have yet. An Archive can be as large as **Photos of each User** (500 MB unless you change it) and 20 MB more, and yours has no limit; if your reverse proxy limits upload sizes, allow that much on `/auth/me/import/`.

The container runs as user and group `1000:1000` by default. To use another user, set `DOGER_UID` and `DOGER_GID` in `.env`. If you replace the named volume with a folder on the host, make sure that user can write to it:

```sh
sudo chown -R 1000:1000 /srv/doger-data
```

## Backups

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

## Upgrade

Read the [release notes](https://github.com/amof/Doger/releases) of the new version, then:

```sh
docker compose pull && docker compose up -d
```

(or `git pull && bin/build && docker compose up -d` when you build it yourself). When the new version changes the database, Doger first backs it up, with the images, to `/data/backups/before-migrating-<date>-<time>.tar.gz`, then migrates it. It keeps the 3 newest such backups, apart from the others. If that backup fails, on a full disk for example, Doger does not start rather than change the database without a copy: free some space and run `docker compose up -d` again.

To go back to the version you had, with the data as it was just before the upgrade (changes made since are lost):

```sh
docker compose exec doger ls /data/backups          # find the before-migrating backup of the upgrade
docker compose stop doger
docker compose run --rm --no-deps --entrypoint sh doger \
  -c 'rm -rf /data/db.sqlite3* /data/media && tar -xzf /data/backups/before-migrating-20270110-090000.tar.gz -C /data'
```

Then set `DOGER_VERSION` in `.env` to that version, for example `DOGER_VERSION=0.1.0`, and run `docker compose up -d`. When the new version did not change the database, no backup is needed: setting `DOGER_VERSION` back is enough.


Every setting is listed in [Configuration](configuration.md).
