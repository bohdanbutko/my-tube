# my-tube

[![auth](https://github.com/bohdanbutko/my-tube/actions/workflows/auth.yml/badge.svg?branch=main)](https://github.com/bohdanbutko/my-tube/actions/workflows/auth.yml)
[![infra](https://github.com/bohdanbutko/my-tube/actions/workflows/infra.yml/badge.svg?branch=main)](https://github.com/bohdanbutko/my-tube/actions/workflows/infra.yml)
[![license](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

A simplified YouTube clone built as microservices.
A learning project: the product is deliberately simple, the practices mirror real-world projects
(event-driven architecture, hexagonal architecture, observability, TDD, Kubernetes later).

Goals, stack, and services: [`.claude/architecture/overview.md`](.claude/architecture/overview.md). Plan: [`.claude/backlog.md`](.claude/backlog.md).

## Repository layout

- `backend/` — services (Python, plus one in Rust)
- `frontend/` — the web client
- `libs/common/` — shared Python library

## Requirements

Install these yourself:

- [Git](https://git-scm.com/)
- [mise](https://mise.jdx.dev/getting-started.html): installs and pins Python, uv, Node, and Rust
- [Docker](https://docs.docker.com/get-docker/) with Docker Compose 2.24 or newer: runs the infrastructure and the services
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

2. Start the storage and create its buckets (the services that keep data in it do not start without them):

   ```sh
   docker compose up -d --wait storage
   mise run storage-buckets
   ```

3. Start the rest of the project:

   ```sh
   docker compose up -d --wait
   ```

4. Create the Kafka topics:

   ```sh
   mise run kafka-topics
   ```

## API testing

Manual API requests live in a [Bruno](https://www.usebruno.com/) collection in [`bruno/`](bruno/), stored as plain YAML files with one folder per service.

1. In Bruno, open the `bruno/` folder as a collection.
2. Select the `local` environment: it holds the service URLs (`auth_url`, `storage_url`, `schema_registry_url`, ...).
3. Secret variables (`storage_access_key`, `storage_secret_key`) are not stored in the repository: enter the same values as in `.env`.
4. Start the project first (see Running locally), then send the requests.

Requests to the storage are signed with AWS Signature V4; the settings are in the `storage` folder. The `schema-registry` folder lists the registered subjects and shows the compatibility mode.
