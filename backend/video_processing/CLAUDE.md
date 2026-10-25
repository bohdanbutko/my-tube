# video-processing

Media processing service: consumes `VideoUploaded`, queues transcoding jobs in its own RabbitMQ queue, and runs ffmpeg workers that produce HLS renditions and a preview (epic E5). Principles are in `.claude/`; this file holds only what is specific to `video-processing`.

## Status

The foundation of E5: `/health`, `/ready`, `Settings`, CORS, observability (as in `auth`: traces, JSON logs with `trace_id`), its own Postgres (`video-processing-db`, 0029), and the RabbitMQ of the stack (the root Compose file, decision 0003). `/ready` answers 503 until **both** the database and the broker accept a connection with the credentials of the service. No domain, no migrations, no events yet: the consumer of `VideoUploaded` and the queue are E5-S1, the worker is E5-S2…S4. Uses `common-v0.6.0`. Created from the skeleton that `auth` was before E3; how to copy a skeleton is in `backend/auth/CLAUDE.md`.

## Run and test

From `backend/video_processing` (mise activates the `.venv`):

```sh
uv sync
uv run uvicorn --factory video_processing.bootstrap:create_app --reload
mise run test      # pytest (the integration tests start Postgres and RabbitMQ in containers, so Docker must run)
mise run check     # static checks CI runs: ruff check, ruff format --check, ty check, lint-imports (changes nothing)
mise run format    # ruff check --fix and ruff format (changes files)
```

The same tasks run from the repository root for one project or for all of them: `mise run test video_processing`, `mise run check`, `mise run format`.

Docker: the build fetches the common library from the private repository, so it needs a token as a build secret: `export GITHUB_TOKEN=$(gh auth token)`, then `docker build --secret id=github_token,env=GITHUB_TOKEN -t video-processing:dev .` and `docker run --rm -p 127.0.0.1:8003:8000 --env-file .env video-processing:dev`. In Compose the service listens on host port 8003.

## Configuration

Environment variables with the `VIDEO_PROCESSING_` prefix, read once into `Settings` (`src/video_processing/settings.py`). Locally mise loads `.env` (git-ignored); `.env.example` lists every variable. Put a JSON value in single quotes (`VIDEO_PROCESSING_CORS_ORIGINS='["http://localhost:5173"]'`): mise removes the double quotes inside an unquoted value, and the JSON breaks.

| Variable                        | Meaning                                                    | Default  |
| ------------------------------- | ---------------------------------------------------------- | -------- |
| `VIDEO_PROCESSING_CORS_ORIGINS` | Allowed browser origins, JSON list                         | `[]`     |
| `VIDEO_PROCESSING_DATABASE_URL` | SQLAlchemy URL of the service's Postgres, driver psycopg   | required |
| `VIDEO_PROCESSING_RABBITMQ_URL` | AMQP URL of the broker (`amqp://user:password@host:5672/`) | required |

The password of the database is `VIDEO_PROCESSING_DB_PASSWORD`, and the login of the broker is `RABBITMQ_USER` and `RABBITMQ_PASSWORD`, all in the `.env` at the root of the repository (Compose reads them). The Postgres is published on `localhost:5434`; RabbitMQ on `localhost:5672` (AMQP) and `localhost:15672` (the management console, with the same login). RabbitMQ has a fixed host name in Compose: its data directory is named after it, and the queues must outlive the container.

## Topics

Publishes (planned, through the outbox): `video-processing` (`VideoReady`, `VideoFailed`). Consumes `video-uploads` (`VideoUploaded`).

## Local specifics

- `bootstrap.py` is the composition root: it creates `Settings` and wires adapters. `domain` and `application` never read the environment.
- HTTP routers live in `adapters/inbound/http/`; tests of adapters, settings, and CORS are in `tests/integration/` and pass an explicit `Settings`.
- `tests/architecture/` checks that the dependency rule really fails: it copies the project, adds a module that breaks the rule, and expects `lint-imports` to fail.
- The service uses the common library `mytube-common`, pinned to a tag in `pyproject.toml` (`[tool.uv.sources]`). To move to a new version change the tag, then run `uv lock --upgrade-package mytube-common`.
- The Python version is pinned in three places: `mise.toml`, `Dockerfile`, and `requires-python` in `pyproject.toml`. Change them together.
