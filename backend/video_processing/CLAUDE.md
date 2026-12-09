# video-processing

Media processing service: consumes `VideoUploaded`, queues transcoding jobs in its own RabbitMQ queue, and runs ffmpeg workers that produce HLS renditions and a preview (epic E5). Principles are in `.claude/`; this file holds only what is specific to `video-processing`.

## Status

E5 is done: an uploaded video gets a transcoding job, once, however many times the event arrives, and a worker turns it into HLS renditions and a preview and tells `VideoReady` or `VideoFailed`; a job that fails is tried again after a delay and, after the last attempt, fails for good (E5-S5, 0037). `/health`, `/ready` (503 until the database **and** the broker accept a connection), CORS, and observability as in `auth`. Uses `mytube-common` (the tag is in `pyproject.toml`): the consumer of `video-uploads` has a retry policy (an event it cannot handle goes to `video-uploads.dlq`; a queue or a database that is down stops it instead), the trace of an upload goes on through the job (the header `traceparent` of the RabbitMQ message, the span `transcoding process` of the worker, the same trace in `VideoReady`), the outbox has the column `traceparent` (migration `b8c9d0e1f2a3`), the worker measures the time of each job (`mytube.transcoding.duration{outcome}`), and the mains of the consumer and the worker are `mytube_common.process` (the service no longer has its own `supervision.py`).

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

## Details

They live in `.claude/rules/` and load by themselves when you open the files they describe:

| Rule                       | About                                                                                   |
| -------------------------- | --------------------------------------------------------------------------------------- |
| `rules/events.md`          | the consumer of `video-uploads`, the outbox, the topics, `VideoReady` and `VideoFailed` |
| `rules/job-processing.md`  | how a worker takes and does a job, the states, a stop                                   |
| `rules/retries-and-dlq.md` | attempts, the retry queue, the dead letter queue (0037)                                 |
| `rules/ffmpeg.md`          | `FfmpegToolkit`: probe, the ladder, safety, the tests                                   |
| `rules/configuration.md`   | the variables of every process, the ports, the password variables                       |

## Local specifics

- `bootstrap.py` is the composition root: it creates `Settings` and wires adapters. `domain` and `application` never read the environment.
- HTTP routers live in `adapters/inbound/http/`; tests of adapters, settings, and CORS are in `tests/integration/` and pass an explicit `Settings`.
- `tests/architecture/` checks that the dependency rule really fails: it copies the project, adds a module that breaks the rule, and expects `lint-imports` to fail.
- The service uses the common library `mytube-common`, pinned to a tag in `pyproject.toml` (`[tool.uv.sources]`). To move to a new version change the tag, then run `uv lock --upgrade-package mytube-common`.
- The Python version is pinned in three places: `mise.toml`, `Dockerfile`, and `requires-python` in `pyproject.toml`. Change them together.
