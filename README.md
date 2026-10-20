# my-tube

[![auth](https://github.com/bohdanbutko/my-tube/actions/workflows/auth.yml/badge.svg?branch=main)](https://github.com/bohdanbutko/my-tube/actions/workflows/auth.yml)
[![user](https://github.com/bohdanbutko/my-tube/actions/workflows/user.yml/badge.svg?branch=main)](https://github.com/bohdanbutko/my-tube/actions/workflows/user.yml)
[![video-uploading](https://github.com/bohdanbutko/my-tube/actions/workflows/video-uploading.yml/badge.svg?branch=main)](https://github.com/bohdanbutko/my-tube/actions/workflows/video-uploading.yml)
[![video-processing](https://github.com/bohdanbutko/my-tube/actions/workflows/video-processing.yml/badge.svg?branch=main)](https://github.com/bohdanbutko/my-tube/actions/workflows/video-processing.yml)
[![video-catalog](https://github.com/bohdanbutko/my-tube/actions/workflows/video-catalog.yml/badge.svg?branch=main)](https://github.com/bohdanbutko/my-tube/actions/workflows/video-catalog.yml)
[![notification](https://github.com/bohdanbutko/my-tube/actions/workflows/notification.yml/badge.svg?branch=main)](https://github.com/bohdanbutko/my-tube/actions/workflows/notification.yml)
[![common](https://github.com/bohdanbutko/my-tube/actions/workflows/common.yml/badge.svg?branch=main)](https://github.com/bohdanbutko/my-tube/actions/workflows/common.yml)
[![infra](https://github.com/bohdanbutko/my-tube/actions/workflows/infra.yml/badge.svg?branch=main)](https://github.com/bohdanbutko/my-tube/actions/workflows/infra.yml)
[![license](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

A simplified YouTube clone built as microservices.
A learning project: the product is deliberately simple, the practices mirror real-world projects
(event-driven architecture, hexagonal architecture, observability, TDD, Kubernetes later).

Goals, stack, and services: [`.claude/architecture/overview.md`](.claude/architecture/overview.md). Plan: [`.claude/backlog.md`](.claude/backlog.md).

## Repository layout

- `backend/` — services (Python, plus one in Rust)
- `frontend/web/` — the web client
- `libs/common/` — shared Python library
- `infra/` — configuration of the shared infrastructure (Kafka topics, storage buckets, observability)
- `tests/e2e/` — end-to-end tests across services
- `bruno/` — API request collection
- `.mise/tasks/` — the `mise run` tasks

## Requirements

Install these yourself:

- [Git](https://git-scm.com/) with an SSH key for GitHub (the services fetch the common library from this private repository)
- [mise](https://mise.jdx.dev/getting-started.html): installs and pins Python, uv, Node, Rust, and the GitHub CLI (log in once with `gh auth login`)
- [Docker](https://docs.docker.com/get-docker/) (Engine 25 or newer, Compose 2.24 or newer): runs the infrastructure and the services
- [Bruno](https://www.usebruno.com/downloads): optional, for manual API requests

## Setup

All tools (Python, uv, Node, Rust) are installed and pinned by mise.

1. Install mise (see Requirements).
2. From the repository root:

   ```sh
   mise trust
   mise install
   ```

3. Check the versions:

   ```sh
   mise ls
   ```

Tool versions are defined in [`mise.toml`](mise.toml).

## Running locally

1. Create the environment file and fill in the values:

   ```sh
   cp .env.example .env
   ```

2. Start the whole stack (storage and its buckets, the signing key of `auth`, the services, the Kafka topics and event schemas):

   ```sh
   mise run stack:up
   ```

Stop it with `mise run stack:down` (the data is kept). `mise run stack:reset` deletes all the data and asks first.

## Tests and checks

```sh
mise run test              # the tests of every project
mise run test auth         # the tests of one project
mise run check             # static checks CI runs: lint, format, types, the dependency rule (changes nothing)
mise run check auth
mise run format            # fixes what can be fixed: lint fixes and formatting (changes files)
mise run format auth
```

Every project (a backend service, later the frontend or a mobile client) defines its own `test`, `check`, and `format` tasks in its `mise.toml`; the root tasks find and run them.

## API testing

Manual API requests live in a [Bruno](https://www.usebruno.com/) collection in [`bruno/`](bruno/), stored as plain YAML files and grouped like the repository: `backend/` has a folder per service, `infra/` one per infrastructure component.

1. In Bruno, open the `bruno/` folder as a collection.
2. Select the `local` environment: it holds the service URLs (`auth_url`, `storage_url`, `schema_registry_url`, ...).
3. Secret variables (`storage_access_key`, `storage_secret_key`) are not stored in the repository: enter the same values as in `.env`.
4. Start the project first (see Running locally), then send the requests.

Requests to the storage are signed with AWS Signature V4; the settings are in the `storage` folder. The `schema-registry` folder lists the registered subjects and shows the compatibility mode.
