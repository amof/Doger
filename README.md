<div align="center">

<img src="static/doger/logo.svg" alt="Doger logo: a gear tag with a D" width="54" height="72">

# Doger

**A self-hosted gear tracker for trekking**

[![CI](https://github.com/amof/Doger/actions/workflows/ci.yml/badge.svg)](https://github.com/amof/Doger/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/tag/amof/Doger?sort=semver&filter=!*-RC*&label=release)](CHANGELOG.md)
[![License: Apache 2.0](https://img.shields.io/badge/license-Apache%202.0-blue)](LICENSE)
[![Docker image](https://img.shields.io/badge/image-ghcr.io%2Famof%2Fdoger-blue?logo=docker&logoColor=white)](https://github.com/amof/Doger/pkgs/container/doger)

![A Pack List in Doger, with its Base Weight, its Target and the weight by Category](docs/screenshots/pack-list.png)

<sub>More in the [screenshots](docs/screenshots.md), all with made-up data.</sub>

</div>

## What is Doger?

Doger keeps track of what you own, what you pack for an outing, and how much each piece gets used. It is a self-hosted alternative to LighterPack and the successor of the original Doger desktop app.

- **Gear**: every Gear Item with its weight, price, photo and Labels, and how many Treks and nights it has done.
- **Pack Lists**: your reference for each kind of outing, split into Base Weight, Worn and Consumable, with a Target Base Weight. You keep improving it and take it out again.
- **Statistics**: lighter Swaps with their cost, what you carried but did not use, the heaviest Entries.
- **Treks**: each time you took a list out: a packing checklist before you leave, then a record of what was carried, and how the list evolved from one to the next.
- **In your language**: English, French, Spanish, German, Italian, Dutch and Portuguese.
- **Your data stays yours**: LighterPack import and export, read-only Share Links, and one Archive with everything you have.
- **Passwords or SSO**: invite people with a link, open registration, connect authentik, or all of them.

The words used everywhere (Gear Item, Pack List, Trek, Base Weight…) are defined in the [glossary](GLOSSARY.md).

## Getting started

Doger runs as one Docker container behind your reverse proxy. With [compose.yaml](compose.yaml) and [.env.example](.env.example):

```sh
cp .env.example .env        # set DOGER_SECRET_KEY and DOGER_BASE_URL
docker compose pull && docker compose up -d
```

Then open Doger and follow the setup page. The [install guide](docs/install.md) covers inviting others, authentik, backups and upgrades.

## Documentation

- [Install](docs/install.md): run it with Docker, connect authentik, keep your data safe
- [Configuration](docs/configuration.md): every `DOGER_` setting
- [Development](docs/development.md): run it locally, tests, CI and releases
- [Translations](docs/translations.md): correct a translation or add a language
- [Changelog](CHANGELOG.md): what changed in each version

## License

Doger is released under the [Apache License 2.0](LICENSE): you may use it, change it and share it, commercially too, as long as you keep the copyright notice and the [NOTICE](NOTICE) file that credits Doger.
