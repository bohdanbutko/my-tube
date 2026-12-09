# video-catalog

Catalog service: the event-sourced `Video` aggregate, the feed, the video page, and the processing status (epic E6). Principles are in `.claude/`; this file holds only what is specific to `video-catalog`.

## Status

E6-S6 is done: the `Video` aggregate is event-sourced (decision 0040): domain events, the event store `video_events`, optimistic concurrency, and the table `videos` as the projection; the table `videos` can be rebuilt from the events (E6-S7, `mise run rebuild`); the evolution of events (E6-S9) is done: records have a `schema_version` and old ones are read through upcasters, the first being `retryable` of `ProcessingFailed`. E6-S1 is done: the layers of decision 0038 (`domain`, `application`, `infrastructure`, `presentation`), the `Video` aggregate and three commands (`RegisterUploadedVideo`, `MarkVideoReady`, `MarkVideoFailed`), the `videos` table in the database of the service (Postgres, Alembic), and the container `video-catalog-consumer` (`python -m video_catalog.consumer`, the same image), which turns the events of the other services into those commands. The feed (E6-S2, `GET /videos`) and the page of a video (E6-S3, `GET /videos/{video_id}`) are done: queries on the read side. "My videos" (E6-S4, `GET /me/videos`, the only endpoint that needs an access token) is done too. The editing of the title and the description by the author (E6-S5, `PUT /videos/{video_id}/details`) is done. `/health` and `/ready` (503 while the database is down) are the other endpoints. Created from the skeleton that `auth` was before E3; how to copy a skeleton is in `backend/auth/CLAUDE.md`.

Uses `mytube-common` (the tag is in `pyproject.toml`; E2-S8, E2-S9, E11-S2): dead letters, the trace of an event, metrics, and the main of the consumer (`mytube_common.process`; the service no longer has its own `supervision.py`). Publishes nothing. Consumes `video-uploads` (`VideoUploaded`, and `ProcessingRetryRequested`: the author asked for a failed video to be processed again, I-34) and `video-processing` (`VideoReady`, `VideoFailed`).

## Run and test

From `backend/video_catalog` (mise activates the `.venv`):

```sh
uv sync
uv run uvicorn --factory video_catalog.bootstrap:create_app --reload
mise run test      # pytest (the integration tests start Postgres and Kafka in containers, so Docker must run)
mise run openapi   # write openapi.json (the web client is generated from it; a test fails when it is stale)
mise run migrate   # apply the Alembic migrations to the database of VIDEO_CATALOG_DATABASE_URL
mise run rebuild   # make the table `videos` again from the event store (E6-S7)
mise run check     # static checks CI runs: ruff check, ruff format --check, ty check, lint-imports (changes nothing)
mise run format    # ruff check --fix and ruff format (changes files)
```

The same tasks run from the repository root for one project or for all of them: `mise run test video_catalog`, `mise run check`, `mise run format`.

Docker: the build fetches the common library from the private repository, so it needs a token as a build secret: `export GITHUB_TOKEN=$(gh auth token)`, then `docker build --secret id=github_token,env=GITHUB_TOKEN -t video-catalog:dev .` and `docker run --rm -p 127.0.0.1:8004:8000 --env-file .env video-catalog:dev`. In Compose the service listens on host port 8004.

## Details

They live in `.claude/rules/` and load by themselves when you open the files they describe:

| Rule                      | About                                                                    |
| ------------------------- | ------------------------------------------------------------------------ |
| `rules/event-handling.md` | the order of the events, the status, `ready_at`, what the feed shows     |
| `rules/feed.md`           | the feed and the page of a video: the queries, the cursor, what is shown |
| `rules/configuration.md`  | the variables of the service                                             |

## Local specifics

- `bootstrap.py` is the composition root: it creates `Settings` and wires the layers. `domain` and `application` never read the environment.
- HTTP routers live in `presentation/http/`; tests of adapters, settings, and CORS are in `tests/integration/` and pass an explicit `Settings`.
- `tests/architecture/` checks that the dependency rules of the layers really fail: it copies the project, adds a module that breaks the rule, and expects `lint-imports` to fail.
- The service uses the common library `mytube-common`, pinned to a tag in `pyproject.toml` (`[tool.uv.sources]`). To move to a new version change the tag, then run `uv lock --upgrade-package mytube-common`.
- The Python version is pinned in three places: `mise.toml`, `Dockerfile`, and `requires-python` in `pyproject.toml`. Change them together.
