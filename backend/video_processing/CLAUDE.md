# video-processing

Media processing service: consumes `VideoUploaded`, queues transcoding jobs in its own RabbitMQ queue, and runs ffmpeg workers that produce HLS renditions and a preview (epic E5). Principles are in `.claude/`; this file holds only what is specific to `video-processing`.

## Status

E5 is done: an uploaded video gets a transcoding job, once, however many times the event arrives, and a worker turns it into HLS renditions and a preview and tells `VideoReady` or `VideoFailed`; a job that fails is tried again after a delay and, after the last attempt, fails for good (E5-S5, 0037). `/health`, `/ready` (503 until the database **and** the broker accept a connection), CORS, and observability as in `auth`. Uses `common-v0.6.0`.

How E5-S1 works (`flows/video-processing.md`):

- The container `video-processing-consumer` (`python -m video_processing.consumer`, the same image) reads `video-uploads` with its own consumer group, `video-processing`. It reads `VideoUploaded` with a **schema of its own** that has only the five fields it uses (`adapters/inbound/kafka/video_uploaded.py`), a tolerant reader; that schema is not registered anywhere, the schema of the event belongs to `video_uploading`.
- `EnqueueTranscoding` saves the job in `processing_jobs` (the **id of the video is the key**: `INSERT ... ON CONFLICT DO NOTHING`, so two events at the same moment make one job), then puts the id in the durable queue `transcoding` of RabbitMQ (a persistent message, returned only when the broker has confirmed it), then writes down `enqueued_at`. The same event again changes nothing: the job exists and `enqueued_at` is set.
- The database and the queue are two places, so the order is the whole guarantee: the job is saved first, the message second. A stop between them is healed by the next delivery of the event (the offset is committed only after the handler succeeded). A stop between the message and `enqueued_at` puts a **second message** in the queue; it is harmless because a worker skips a job that is already taken (E5-S2). A message that is lost would not be.
- When the queue or the database is down the handler fails, the consumer stops, waits 5 seconds, and starts again; the event is delivered again. A broken event (a poison message) would stop the consumer for good until the retries and the DLQ of the Kafka consumers are done (E2-S8).
- The job statuses are `queued`, `processing`, `ready`, `failed`; only `queued` is used yet.

E5-S2…S4, the worker, are done: the container `video-processing-worker` (`python -m video_processing.worker`, the same image, which has ffmpeg). Its work with ffmpeg is `FfmpegToolkit` (`adapters/outbound/ffmpeg/toolkit.py`), behind the port `MediaToolkit`:

- **`probe`** runs ffprobe. The file must be in a container of an allow-list (mp4/mov, matroska/webm, avi, mpegts, flv, asf, ogg…), have a video stream (not a cover picture), and a duration; otherwise `not_a_video`. The allow-list is on purpose: a playlist or a list of files to join makes ffmpeg read other files, and the file is from a stranger. Both binaries also run with `-protocol_whitelist file`.
- **`transcode`** runs ffmpeg once per rendition (H.264 + AAC, 6 s segments): the ladder is 1080p, 720p, 480p, 360p **without upscaling** (a video smaller than 360p gets one rendition of its own size). The output is `hls/master.m3u8`, `hls/{name}/index.m3u8` with the segments, and `preview.jpg` (a frame at 10% of the duration). A failed ffmpeg is `transcoding_failed`. A cancelled task kills the process of ffmpeg and waits for it.
- One ffmpeg per rendition is slower than one run with all of them, but the audio may be absent, the master playlist is written by the toolkit itself, and a failed rendition is easy to name.
- The tests make their videos with ffmpeg itself (`lavfi` test sources), so ffmpeg must be there to run them: mise installs it (`conda:ffmpeg` in `mise.toml`, the `mise_tools` input of `python-service.yml` in CI; apt was too slow on the runners), and a plain `pytest` outside mise (the VS Code Testing view) uses the `ffmpeg` of your `PATH`. A stand-in script plays the failed and the endless ffmpeg.

How a job is done (`application/process_video.py`, `adapters/inbound/rabbitmq/worker.py`):

- The worker takes **one job at a time** (prefetch 1) from the queue `transcoding`, so the other workers get the others. The state of the job is in the database: `queued -> processing -> ready | failed`, and the moves are the methods of the job (`start`, `take_over`, `finish`, `fail`, `release`); a job that is over stays over.
- **A job is taken once.** The row is read `FOR UPDATE`. A second message of a job that a worker is busy with is answered and left alone. A message that comes back (`redelivered` is the broker's own mark) for a job still in process means that the worker that had it died without answering: the job is **taken over**. The unanswered message is the lease; there is no heartbeat.
- The raw file is downloaded to a directory of its own, looked at (`probe`), transcoded, and the files are uploaded to the bucket `processed-videos` under `{video_id}/` (the playlists last). The directory is removed in every case.
- **The result** (`VideoReady` or `VideoFailed`) is written to the outbox in the same transaction as the state of the job, and the container `video-processing-outbox-publisher` publishes it to `video-processing` (the schemas are in `schemas/video-processing/`). Only the worker that finds the job still in process tells the result, so a slow worker that is taken over does not tell it twice.
- **A file that cannot be made into a video** (`not_a_video`, `transcoding_failed`, `too_long` over `VIDEO_PROCESSING_MAX_DURATION_MINUTES`, `source_missing`) fails the job with that reason and the message is acked: trying again would not help, and the job must not hang.
- **Anything else** (the storage, the database, an attempt that takes longer than `VIDEO_PROCESSING_JOB_TIMEOUT_MINUTES`) is not the fault of the video. It is a **failed attempt**: counted in `attempts` of the job, the job goes back to `queued`, and the worker puts the message in the queue `transcoding.retry`, from which it returns to `transcoding` after `VIDEO_PROCESSING_RETRY_DELAY_SECONDS` (the delay is the expiration of the message). The worker does not wait, it takes the next job. If the retry queue does not take the message, it goes back to `transcoding` at once.
- **The last attempt** (`VIDEO_PROCESSING_MAX_ATTEMPTS`, 3) fails the job with `retries_exhausted`, writes `VideoFailed` to the outbox in the same transaction, and the message is rejected into `transcoding.dlq`. The same happens to a message that is not a job. A worker that died is counted when the next one takes its job over (the message comes back marked `redelivered`); if that was the last attempt, the job is failed without being run again, as it may be what kills the workers. A job given back because the worker is stopping is not an attempt.
- **If even the state of the job cannot be written**, the job stays `processing` and the message goes back at once, as redelivered, and the next worker takes it over.
- **The queues** (`adapters/outbound/rabbitmq/topology.py`): `transcoding` dead-letters to `transcoding.dlq`; `transcoding.retry` dead-letters to `transcoding`. Every process declares the three with the same arguments, as RabbitMQ refuses a different declaration. A stack that has run before has `transcoding` without them: delete that queue once (the management console on `localhost:15672`), and the next start declares it anew. To try a job from the DLQ again, put its message back in `transcoding` and the job back to `queued` in the database.
- **On a stop** the worker takes no new job, lets the one in hand go on for `VIDEO_PROCESSING_GRACE_SECONDS` (it must be shorter than the `stop_grace_period` of the container), and then cancels it (which stops its ffmpeg and gives the job back) and puts the message back. A job is never lost.

## Run and test

From `backend/video_processing` (mise activates the `.venv`):

```sh
uv sync
uv run uvicorn --factory video_processing.bootstrap:create_app --reload
mise run test      # pytest (the integration tests start Postgres, RabbitMQ, RustFS, and Kafka in containers, so Docker must run; ffmpeg comes with mise)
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

The worker has its own settings, `WorkerSettings`: `VIDEO_PROCESSING_DATABASE_URL`, `VIDEO_PROCESSING_RABBITMQ_URL`, `VIDEO_PROCESSING_STORAGE_ENDPOINT`, `VIDEO_PROCESSING_STORAGE_ACCESS_KEY`, `VIDEO_PROCESSING_STORAGE_SECRET_KEY`, `VIDEO_PROCESSING_PROCESSED_BUCKET` (default `processed-videos`), `VIDEO_PROCESSING_MAX_DURATION_MINUTES` (30), `VIDEO_PROCESSING_GRACE_SECONDS` (25), `VIDEO_PROCESSING_MAX_ATTEMPTS` (3), `VIDEO_PROCESSING_JOB_TIMEOUT_MINUTES` (60), `VIDEO_PROCESSING_RETRY_DELAY_SECONDS` (30), and `VIDEO_PROCESSING_WORK_DIR` (the temp folder if not set). The outbox publisher has `PublisherSettings`: `VIDEO_PROCESSING_DATABASE_URL`, `VIDEO_PROCESSING_KAFKA_BOOTSTRAP_SERVERS`, `VIDEO_PROCESSING_SCHEMA_REGISTRY_URL`, and `VIDEO_PROCESSING_SCHEMAS_DIR`.

The consumer has its own settings, `ConsumerSettings`: `VIDEO_PROCESSING_DATABASE_URL`, `VIDEO_PROCESSING_RABBITMQ_URL`, `VIDEO_PROCESSING_KAFKA_BOOTSTRAP_SERVERS`, `VIDEO_PROCESSING_SCHEMA_REGISTRY_URL`, and `VIDEO_PROCESSING_CONSUMER_GROUP` (default `video-processing`).

The password of the database is `VIDEO_PROCESSING_DB_PASSWORD`, and the login of the broker is `RABBITMQ_USER` and `RABBITMQ_PASSWORD`, all in the `.env` at the root of the repository (Compose reads them). The Postgres is published on `localhost:5434`; RabbitMQ on `localhost:5672` (AMQP) and `localhost:15672` (the management console, with the same login). RabbitMQ has a fixed host name in Compose: its data directory is named after it, and the queues must outlive the container.

## Topics

Publishes through the outbox: `video-processing` (`VideoReady`, `VideoFailed`, key `video_id`; the schemas are `schemas/video-processing/*.avsc`, registered by `mise run schemas-register`). Consumes `video-uploads` (`VideoUploaded`).

## Local specifics

- `bootstrap.py` is the composition root: it creates `Settings` and wires adapters. `domain` and `application` never read the environment.
- HTTP routers live in `adapters/inbound/http/`; tests of adapters, settings, and CORS are in `tests/integration/` and pass an explicit `Settings`.
- `tests/architecture/` checks that the dependency rule really fails: it copies the project, adds a module that breaks the rule, and expects `lint-imports` to fail.
- The service uses the common library `mytube-common`, pinned to a tag in `pyproject.toml` (`[tool.uv.sources]`). To move to a new version change the tag, then run `uv lock --upgrade-package mytube-common`.
- The Python version is pinned in three places: `mise.toml`, `Dockerfile`, and `requires-python` in `pyproject.toml`. Change them together.
