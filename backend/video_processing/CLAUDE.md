# video-processing

Media processing service: consumes `VideoUploaded`, queues transcoding jobs in its own RabbitMQ queue, and runs ffmpeg workers that produce HLS renditions and a preview (epic E5). Principles are in `.claude/`; this file holds only what is specific to `video-processing`.

## Status

E5-S1 is done: an uploaded video gets a transcoding job, once, however many times the event arrives. The worker that takes the jobs (ffmpeg, HLS, the preview, `VideoReady` and `VideoFailed`) is E5-S2…S4. `/health`, `/ready` (503 until the database **and** the broker accept a connection), CORS, and observability as in `auth`. Uses `common-v0.6.0`.

How E5-S1 works (`flows/video-processing.md`):

- The container `video-processing-consumer` (`python -m video_processing.consumer`, the same image) reads `video-uploads` with its own consumer group, `video-processing`. It reads `VideoUploaded` with a **schema of its own** that has only the five fields it uses (`adapters/inbound/kafka/video_uploaded.py`), a tolerant reader; that schema is not registered anywhere, the schema of the event belongs to `video_uploading`.
- `EnqueueTranscoding` saves the job in `processing_jobs` (the **id of the video is the key**: `INSERT ... ON CONFLICT DO NOTHING`, so two events at the same moment make one job), then puts the id in the durable queue `transcoding` of RabbitMQ (a persistent message, returned only when the broker has confirmed it), then writes down `enqueued_at`. The same event again changes nothing: the job exists and `enqueued_at` is set.
- The database and the queue are two places, so the order is the whole guarantee: the job is saved first, the message second. A stop between them is healed by the next delivery of the event (the offset is committed only after the handler succeeded). A stop between the message and `enqueued_at` puts a **second message** in the queue; it is harmless because a worker skips a job that is already taken (E5-S2). A message that is lost would not be.
- When the queue or the database is down the handler fails, the consumer stops, waits 5 seconds, and starts again; the event is delivered again. A broken event (a poison message) would stop the consumer for good until the retries and the DLQ of the Kafka consumers are done (E2-S8).
- The job statuses are `queued`, `processing`, `ready`, `failed`; only `queued` is used yet.

## Run and test

From `backend/video_processing` (mise activates the `.venv`):

```sh
uv sync
uv run uvicorn --factory video_processing.bootstrap:create_app --reload
mise run test      # pytest (the integration tests start Postgres, RabbitMQ, and Kafka in containers, so Docker must run)
mise run migrate   # apply the Alembic migrations to the database of VIDEO_PROCESSING_DATABASE_URL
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

The consumer has its own settings, `ConsumerSettings`: `VIDEO_PROCESSING_DATABASE_URL`, `VIDEO_PROCESSING_RABBITMQ_URL`, `VIDEO_PROCESSING_KAFKA_BOOTSTRAP_SERVERS`, `VIDEO_PROCESSING_SCHEMA_REGISTRY_URL`, and `VIDEO_PROCESSING_CONSUMER_GROUP` (default `video-processing`).

The password of the database is `VIDEO_PROCESSING_DB_PASSWORD`, and the login of the broker is `RABBITMQ_USER` and `RABBITMQ_PASSWORD`, all in the `.env` at the root of the repository (Compose reads them). The Postgres is published on `localhost:5434`; RabbitMQ on `localhost:5672` (AMQP) and `localhost:15672` (the management console, with the same login). RabbitMQ has a fixed host name in Compose: its data directory is named after it, and the queues must outlive the container.

## Topics

Publishes (planned, through the outbox): `video-processing` (`VideoReady`, `VideoFailed`). Consumes `video-uploads` (`VideoUploaded`).

## Local specifics

- `bootstrap.py` is the composition root: it creates `Settings` and wires adapters. `domain` and `application` never read the environment.
- HTTP routers live in `adapters/inbound/http/`; tests of adapters, settings, and CORS are in `tests/integration/` and pass an explicit `Settings`.
- `tests/architecture/` checks that the dependency rule really fails: it copies the project, adds a module that breaks the rule, and expects `lint-imports` to fail.
- The service uses the common library `mytube-common`, pinned to a tag in `pyproject.toml` (`[tool.uv.sources]`). To move to a new version change the tag, then run `uv lock --upgrade-package mytube-common`.
- The Python version is pinned in three places: `mise.toml`, `Dockerfile`, and `requires-python` in `pyproject.toml`. Change them together.
