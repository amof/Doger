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

Run the tests:

```sh
uv run pytest
```

The tests use their own settings (`doger/test_settings.py`) and need no environment variables; authentik is mocked.

## Continuous integration and releases

GitHub Actions ([.github/workflows/ci.yml](../.github/workflows/ci.yml)) runs the tests on every push and pull request, then publishes the image to `ghcr.io/amof/doger`:

- every push to `main` publishes `main` and `sha-<commit>`, a development build whose footer shows "v0.1.0 · <commit>";
- a version tag publishes a release: `v0.1.0` gives `0.1.0`, `0.1` and `latest`, whose footer shows just "v0.1.0", then creates the GitHub Release with the notes in `docs/releases/v0.1.0.md`.

To release, set the new version in `pyproject.toml`, move the changes under `[Unreleased]` in [CHANGELOG.md](../CHANGELOG.md) to a new version heading, write the release notes in `docs/releases/v<version>.md` (see [v0.1.0](releases/v0.1.0.md)), commit, then tag that commit and push the tag:

```sh
git tag -a v0.2.0 -m "Doger 0.2.0" && git push origin v0.2.0
```

The workflow refuses a tag that is not `v` followed by the version in `pyproject.toml`, or that has no release notes.

The words used in the code and the interface are defined in [GLOSSARY.md](../GLOSSARY.md); decisions that are hard to reverse are recorded in [docs/adr/](adr/).
