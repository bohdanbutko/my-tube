# my-tube

[![auth](https://github.com/bohdanbutko/my-tube/actions/workflows/auth.yml/badge.svg?branch=main)](https://github.com/bohdanbutko/my-tube/actions/workflows/auth.yml)
[![user](https://github.com/bohdanbutko/my-tube/actions/workflows/user.yml/badge.svg?branch=main)](https://github.com/bohdanbutko/my-tube/actions/workflows/user.yml)
[![video-uploading](https://github.com/bohdanbutko/my-tube/actions/workflows/video-uploading.yml/badge.svg?branch=main)](https://github.com/bohdanbutko/my-tube/actions/workflows/video-uploading.yml)
[![video-processing](https://github.com/bohdanbutko/my-tube/actions/workflows/video-processing.yml/badge.svg?branch=main)](https://github.com/bohdanbutko/my-tube/actions/workflows/video-processing.yml)
[![video-catalog](https://github.com/bohdanbutko/my-tube/actions/workflows/video-catalog.yml/badge.svg?branch=main)](https://github.com/bohdanbutko/my-tube/actions/workflows/video-catalog.yml)
[![video-streaming](https://github.com/bohdanbutko/my-tube/actions/workflows/video-streaming.yml/badge.svg?branch=main)](https://github.com/bohdanbutko/my-tube/actions/workflows/video-streaming.yml)
[![notification](https://github.com/bohdanbutko/my-tube/actions/workflows/notification.yml/badge.svg?branch=main)](https://github.com/bohdanbutko/my-tube/actions/workflows/notification.yml)

[![common](https://github.com/bohdanbutko/my-tube/actions/workflows/common.yml/badge.svg?branch=main)](https://github.com/bohdanbutko/my-tube/actions/workflows/common.yml)
[![infra](https://github.com/bohdanbutko/my-tube/actions/workflows/infra.yml/badge.svg?branch=main)](https://github.com/bohdanbutko/my-tube/actions/workflows/infra.yml)
[![deploy](https://github.com/bohdanbutko/my-tube/actions/workflows/deploy.yml/badge.svg?branch=main)](https://github.com/bohdanbutko/my-tube/actions/workflows/deploy.yml)

[![web](https://github.com/bohdanbutko/my-tube/actions/workflows/web.yml/badge.svg?branch=main)](https://github.com/bohdanbutko/my-tube/actions/workflows/web.yml)

[![license](https://img.shields.io/badge/license-MIT-blue)](LICENSE)

A simplified YouTube clone built as microservices.
A learning project: the product is deliberately simple, the practices mirror real-world projects
(event-driven architecture, hexagonal architecture, observability, TDD, Kubernetes).

Goals, stack, and services: [`.claude/architecture/overview.md`](.claude/architecture/overview.md). Plan: [`.claude/backlog.md`](.claude/backlog.md).

## Repository layout

- `backend/` — services (Python, plus one in Rust)
- `frontend/web/` — the web client (not started yet)
- `libs/common/` — shared Python library
- `infra/` — configuration of the shared infrastructure (Kafka topics, storage buckets, observability)
- `tests/e2e/` — end-to-end tests across services (Playwright, against the running stack)
- `bruno/` — API request collection
- `.mise/tasks/` — the `mise run` tasks

## Requirements

Install these yourself:

- [Git](https://git-scm.com/) with an SSH key for GitHub (the services fetch the common library from this private repository)
- [mise](https://mise.jdx.dev/getting-started.html): installs and pins Python, uv, Node, Rust, and the GitHub CLI (log in once with `gh auth login`)
- [Docker](https://docs.docker.com/get-docker/) (Engine 25 or newer, Compose 2.24 or newer): runs the infrastructure and the services, and the integration tests (they start Postgres and Kafka in containers)
- `openssl` (preinstalled on macOS and Linux): creates the signing key of `auth` for local development
- [Bruno](https://www.usebruno.com/downloads): optional, for manual API requests

## Setup

All tools (Python, uv, Node, Rust) are installed and pinned by mise. Each project lists its own tools in its `mise.toml` (0049), and the root only those of its own tasks.
1. Install mise (see Requirements).
2. From the repository root:

   ```sh
   mise trust
   mise run install   # the tools of the root and of every project
   ```

3. Check the versions:

   ```sh
   mise ls
   ```

Tool versions are defined in [`mise.toml`](mise.toml).

## Running locally

1. Create the environment file:

   ```sh
   cp .env.example .env
   ```

   Fill in every key. You choose the values (storage keys, the passwords of Grafana and of the `auth` database): they only protect your local stack.

2. Start Docker, then the whole stack (storage and its buckets, the signing key of `auth`, the services, the Kafka topics and event schemas):

   ```sh
   mise run stack:up
   ```

   The first run builds the images and takes a few minutes. The build needs the GitHub CLI to be logged in (`gh auth login`): it gives the token that fetches the common library.

3. Optional: run the web client (it is not part of the stack yet):

   ```sh
   cd frontend/web
   cp .env.example .env
   mise run dev
   ```

Stop it with `mise run stack:down` (the data is kept). `mise run stack:reset` deletes all the data and asks first.

Kubernetes (P6, decision 0043): `mise run cluster:up` makes the local cluster `my-tube` with kind (it does nothing when the cluster is there), `mise run cluster:down` deletes it. `kind`, `kubectl`, and `helm` are installed by mise. The services are put in it by `cluster:secrets`, `cluster:images`, and `cluster:deploy`; how it works is in [`deploy/CLAUDE.md`](deploy/CLAUDE.md).

### What runs where

Everything listens on `127.0.0.1` only.

| What                                                                                                         | Address                                            |
| ------------------------------------------------------------------------------------------------------------ | -------------------------------------------------- |
| `auth` (API docs at `/docs`), `user`, `video-uploading`, `video-processing`, `video-catalog`, `notification` | `localhost:8000` … `localhost:8005`, in this order |
| `video-streaming` (Rust)                                                                                     | `localhost:8006`                                   |
| Grafana (traces, logs, metrics; login `admin` and `GRAFANA_ADMIN_PASSWORD`)                                  | `localhost:3000`                                   |
| Prometheus, Loki, Tempo                                                                                      | `localhost:9090`, `3100`, `3200`                   |
| OpenTelemetry Collector (OTLP gRPC, HTTP)                                                                    | `localhost:4317`, `4318`                           |
| Kafka, Schema Registry, Kafka REST proxy                                                                     | `localhost:9092`, `8081`, `8082`                   |
| RabbitMQ (AMQP, management console; login `RABBITMQ_USER` and `RABBITMQ_PASSWORD`)                           | `localhost:5672`, `15672`                          |
| Object storage (S3 API, web console)                                                                         | `localhost:9000`, `9001`                           |
| Postgres of `auth`, of `video-uploading`, of `video-processing`, of `video-catalog`                          | `localhost:5432`, `5433`, `5434`, `5435`           |
| Web client (dev server)                                                                                      | `localhost:5173`                                   |

To run a service on the host instead of in a container, see the `CLAUDE.md` of the service (for example [`backend/auth/CLAUDE.md`](backend/auth/CLAUDE.md)).

## Tests and checks

```sh
mise run test              # the tests of every project
mise run test auth         # the tests of one project
mise run e2e               # the end-to-end tests (the stack must be running: mise run stack up)
mise run check             # static checks CI runs: lint, format, types, the dependency rule (changes nothing)
mise run check auth
mise run format            # fixes what can be fixed: lint fixes and formatting (changes files)
mise run format auth
```

The integration tests start their own Postgres, Kafka, and Schema Registry in containers (Docker must run; the stack does not have to). Every project (a backend service, later the frontend or a mobile client) defines its own `test`, `check`, and `format` tasks in its `mise.toml`; the root tasks find and run them.

## Editor (VS Code)

Open `my-tube.code-workspace` (File > Open Workspace from File), not the folder. Every project (each service, `common`, the web client, the e2e tests) is a folder of its own in it, so each has its own interpreter, tests in the Testing panel, and language servers. After the first opening run `mise run install` in `frontend/web` (the linter of the client needs it) and reload the window once. The recommended extensions are listed in the file. To add a project (for example a mobile client): add a folder to the file; a Python project also gets a `.vscode/settings.json` like the ones in `backend/*/`.

## API testing

Manual API requests live in a [Bruno](https://www.usebruno.com/) collection in [`bruno/`](bruno/), stored as plain YAML files and grouped like the repository: `backend/` has a folder per service, `infra/` one per infrastructure component.

1. In Bruno, open the `bruno/` folder as a collection.
2. Select the `local` environment: it holds the service URLs (`auth_url`, `storage_url`, `schema_registry_url`, ...) and the test user (`user_email`).
3. Secret variables are not stored in the repository: enter `storage_access_key` and `storage_secret_key` (the same values as in `.env`) and `user_password` (any password of 8 to 128 characters).
4. Start the project first (see Running locally), then send the requests.

The requests of `auth` go in this order: `sign-up`, `login`, `refresh`, `logout`, and `jwks` any time. Scripts pass the data between them (`sign-up` makes a new user on every send and keeps `user_id`; `login` and `refresh` keep `access_token`), and Bruno keeps the refresh cookie itself. The same sequence runs from a terminal:

```sh
cd bruno
npx @usebruno/cli run backend/auth/sign-up.yml backend/auth/login.yml backend/auth/refresh.yml backend/auth/logout.yml --env local --env-var "user_password=..."
```

The other services work with the token that `login` keeps (their folders send it): `user` has the profile (`get-profile`, `put-profile`) and the avatar (`start-avatar-upload` gives a URL; send the file to it with the `curl` line in the script of that request, then `confirm-avatar`); `video-catalog` has `my-videos` and `change-details`; `notification` has the `stream`; `auth` has `change-password`, `change-email`, and the reset of a forgotten password (`request-password-reset` sends the email to Mailpit, `localhost:8025`; put the secret of its link in `reset_token`, then `confirm-password-reset`). `change-password` ends every session, so log in again after it. The secrets `new_password`, and the variables `new_email` and `reset_token`, are in the `local` environment.

Requests to the storage are signed with AWS Signature V4; the settings are in the `storage` folder. The `schema-registry` folder lists the registered subjects and shows the compatibility mode.

## Working on the repository

- **Branches and pull requests.** Every change is a branch off `main` and a pull request, merged with a merge commit (no squash) once CI is green. While the repository is private this is an agreement, not a mechanism (decision 0026).
- **Commit messages** are `type(scope): short imperative message` with the types `feat`, `fix`, `chore`, `refactor`, `docs`, `test`, `build`, `ci`, `perf`, `style`, `revert` (decision 0021).
- **The common library** is released by a git tag: raise `version` in `libs/common/pyproject.toml`, merge, tag the merge commit `common-vX.Y.Z`, push the tag. A service moves to a new version only on purpose: change the tag in its `pyproject.toml`, then `uv lock --upgrade-package mytube-common` (see [`libs/common/CLAUDE.md`](libs/common/CLAUDE.md)).
- **Documentation** is Markdown formatted by oxfmt: `mise run docs-format` (add `-- --check` to only check). The code of each project has its own `format` task.
- **Decisions and architecture** are in [`.claude/decisions/`](.claude/decisions/README.md) and [`.claude/architecture/`](.claude/architecture/overview.md). A deliberate change of either gets a new decision record first.
- **A change of an HTTP API.** `mise run openapi` in the service rewrites its `openapi.json`, `mise run generate` in `frontend/web` regenerates the types of the client, and the TypeScript compiler lists what must follow; both steps are checked in CI.
- **Migrations and schemas.** Each service owns its Alembic migrations, and its Avro schemas live in `schemas/<topic>/` (`mise run schemas-register`). A schema change follows the expand/contract rule (decision 0031).
