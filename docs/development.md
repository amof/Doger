# Develop Doger

## Run it locally

Requires [uv](https://docs.astral.sh/uv/) and Python 3.15 (uv installs it if needed).

```sh
uv sync
export DOGER_SECRET_KEY=dev DOGER_DATA_DIR=./data DOGER_DEBUG=true
# optional: DOGER_OIDC_DISCOVERY_URL, DOGER_OIDC_CLIENT_ID, DOGER_OIDC_CLIENT_SECRET for a dev provider in authentik
uv run python manage.py migrate
uv run python manage.py setup_code   # the code for the setup page
uv run python manage.py runserver
```

Run the tests, and the linter CI also runs:

```sh
uv run pytest
uv run ruff check
```

One test checks the translations with GNU gettext (`xgettext`) and is skipped without it. The tests use their own settings (`doger/test_settings.py`) and need no environment variables; authentik is mocked. Fixtures every app's tests use (`hiker`, `other`, `signed_in`, `make_item`) are in the root `conftest.py`, the fake authentik in `accounts/tests/conftest.py`: tests use them without importing them.

## Where code goes

The apps follow [GLOSSARY.md](../GLOSSARY.md): `gear` (Gear Items, Categories, Labels), `packing` (Pack Lists, Treks, Entries, Share Links), `accounts` (Users, sign-in, Profile, Archive) and `instance` (setup, backup). Tools every app uses are in `doger/`: weights and money (`units.py`), the guarded URL fetcher (`fetch.py`) and the template tags. Each piece of logic lives in the app whose data it reads, and what a Pack List or Trek holds is changed only through `packing/contents.py`, which keeps the Planned Treks equal to their list (the tests refuse any other code that does). In every app HTTP code goes in `views/` (or `views.py` when small), forms in `forms.py` and routes in one `urls.py`. Decisions that would surprise a reader are explained in [docs/adr](adr/).

## Texts in several languages

Every text a User sees goes through Django's translations: `{% translate %}` or `{% blocktranslate trimmed %}` in templates, `gettext` in Python, `t("…")` in `doger.js` with the same text listed in `doger/js_texts.py`. The tests fail when a text is missing from the catalogues in `locale/` or has no translation: [translations.md](translations.md) says how to update them. A number inside a `style` attribute needs `|unlocalize`, or French writes it with a comma.

## Keep transactions short

Keep `transaction.atomic()` blocks short: no image processing, password hashing or network calls inside them. With SQLite every transaction holds the single write lock from its first line (`transaction_mode` is `IMMEDIATE`), so any other User's write waits for it, and fails with "database is locked" after 5 seconds; Doger then answers 503, "Doger is busy". Do the slow work first, then write the rows. A test can check it with `pytest.mark.django_db(transaction=True)` and `assert not connection.in_atomic_block` in the slow function, as in `accounts/tests/test_archive.py`.

## Continuous integration and releases

GitHub Actions ([.github/workflows/ci.yml](../.github/workflows/ci.yml)) runs the tests on every push to `main` and every pull request. Every week, [Dependabot](../.github/dependabot.yml) opens a pull request for each ecosystem with updates (Python packages, GitHub Actions, the Docker base images), which CI tests, and the [Audit workflow](../.github/workflows/audit.yml) looks the locked Python packages up in the vulnerability databases: it fails as soon as one has a known vulnerability, also on pull requests that change `uv.lock`. Nothing is published automatically: the image `ghcr.io/amof/doger` is published only when you release a version tag by hand.

To release, set the new version in `pyproject.toml`, move the changes under `[Unreleased]` in [CHANGELOG.md](../CHANGELOG.md) to a new version heading, write the release notes in `docs/releases/v<version>.md` (see [v0.1.0](releases/v0.1.0.md)), commit and push. When you decide to release it, open **Actions → Release → Run workflow** on GitHub, keep the branch (`main`) and type the tag (`v0.2.0`). The [Release workflow](../.github/workflows/release.yml):

1. releases the commit the tag points to if it exists, otherwise the latest commit of the branch you picked;
2. refuses a tag that is not `v` followed by that commit's version in `pyproject.toml`, or that has no release notes;
3. runs the tests on that commit;
4. creates the tag if it did not exist, as "Doger 0.2.0", only now that the tests passed;
5. builds the image with the tag and checks that it shows the tag's version, "0.2.0" linking to the tag, as a release rather than a development build;
6. publishes `0.2.0`, `0.2` and, unless you untick **latest** (for a fix to an older version), `latest`;
7. creates the GitHub Release with the notes in `docs/releases/v0.2.0.md`.

You can still tag a commit yourself first (`git tag -a v0.2.0 -m "Doger 0.2.0" && git push origin v0.2.0`), for example to release an older commit; pushing a tag publishes nothing. Running the workflow again for the same tag publishes the image again and updates the GitHub Release.

From the command line, once `gh` is signed in: `gh workflow run release.yml -f tag=v0.2.0`.

The words used in the code and the interface are defined in [GLOSSARY.md](../GLOSSARY.md); decisions that are hard to reverse are recorded in [docs/adr/](adr/).
