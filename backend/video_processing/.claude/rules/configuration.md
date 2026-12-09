---
paths:
  - "src/video_processing/settings.py"
  - "compose.yml"
  - ".env.example"
  - "Dockerfile"
---

# Configuration

Environment variables with the `VIDEO_PROCESSING_` prefix, read once into `Settings` (`src/video_processing/settings.py`). Locally mise loads `.env` (git-ignored); `.env.example` lists every variable. Put a JSON value in single quotes (`VIDEO_PROCESSING_CORS_ORIGINS='["http://localhost:5173"]'`): mise removes the double quotes inside an unquoted value, and the JSON breaks.

| Variable                        | Meaning                                                    | Default  |
| ------------------------------- | ---------------------------------------------------------- | -------- |
| `VIDEO_PROCESSING_CORS_ORIGINS` | Allowed browser origins, JSON list                         | `[]`     |
| `VIDEO_PROCESSING_DATABASE_URL` | SQLAlchemy URL of the service's Postgres, driver psycopg   | required |
| `VIDEO_PROCESSING_RABBITMQ_URL` | AMQP URL of the broker (`amqp://user:password@host:5672/`) | required |

The worker has its own settings, `WorkerSettings`: `VIDEO_PROCESSING_DATABASE_URL`, `VIDEO_PROCESSING_RABBITMQ_URL`, `VIDEO_PROCESSING_STORAGE_ENDPOINT`, `VIDEO_PROCESSING_STORAGE_ACCESS_KEY`, `VIDEO_PROCESSING_STORAGE_SECRET_KEY`, `VIDEO_PROCESSING_PROCESSED_BUCKET` (default `processed-videos`), `VIDEO_PROCESSING_MAX_DURATION_MINUTES` (30), `VIDEO_PROCESSING_MAX_PIXELS` (8294400, 3840x2160: a picture with more pixels fails with `too_large`), `VIDEO_PROCESSING_MAX_FRAME_RATE` (60), `VIDEO_PROCESSING_GRACE_SECONDS` (25), `VIDEO_PROCESSING_MAX_ATTEMPTS` (3), `VIDEO_PROCESSING_JOB_TIMEOUT_MINUTES` (60), `VIDEO_PROCESSING_RETRY_DELAY_SECONDS`, `VIDEO_PROCESSING_REQUEUE_PAUSE_SECONDS` (5: how long a job whose state is not known waits before it goes back to the queue, so a database that is down does not make a worker try it again and again) (30), and `VIDEO_PROCESSING_WORK_DIR` (the temp folder if not set). The outbox publisher has `PublisherSettings`: `VIDEO_PROCESSING_DATABASE_URL`, `VIDEO_PROCESSING_KAFKA_BOOTSTRAP_SERVERS`, `VIDEO_PROCESSING_SCHEMA_REGISTRY_URL`, and `VIDEO_PROCESSING_SCHEMAS_DIR`.

The consumer has its own settings, `ConsumerSettings`: `VIDEO_PROCESSING_DATABASE_URL`, `VIDEO_PROCESSING_RABBITMQ_URL`, `VIDEO_PROCESSING_KAFKA_BOOTSTRAP_SERVERS`, `VIDEO_PROCESSING_SCHEMA_REGISTRY_URL`, `VIDEO_PROCESSING_CONSUMER_GROUP` (default `video-processing`), `VIDEO_PROCESSING_REQUEUE_AFTER_MINUTES` (30) and `VIDEO_PROCESSING_REQUEUE_EVERY_SECONDS` (300): how long a job may be `queued` before its message is put in the queue again, and how often that is looked at (I-03).

The password of the database is `VIDEO_PROCESSING_DB_PASSWORD`, and the login of the broker is `RABBITMQ_USER` and `RABBITMQ_PASSWORD`, all in the `.env` at the root of the repository (Compose reads them). The Postgres is published on `localhost:5434`; RabbitMQ on `localhost:5672` (AMQP) and `localhost:15672` (the management console, with the same login). RabbitMQ has a fixed host name in Compose: its data directory is named after it, and the queues must outlive the container.
