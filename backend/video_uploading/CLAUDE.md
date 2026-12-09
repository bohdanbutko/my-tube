# video-uploading

Ingestion service: issues presigned URLs for direct uploads, confirms an upload, and publishes `VideoUploaded` (epic E4). Principles are in `.claude/`; this file holds only what is specific to `video-uploading`.

## Status

E4 is done: an upload in parts (E4-S1) and its confirmation with the `VideoUploaded` event (E4-S2), decision 0036. The flow is in `flows/video-upload.md`.

The key of the storage opens `raw-videos` only (decision 0048). The records of uploads that were never confirmed are deleted by a task of the service (I-05).

Uses `mytube-common` (the tag is in `pyproject.toml`): the outbox has the column `traceparent` (migration `a7b8c9d0e1f2`), so `VideoUploaded` keeps the trace of the request that confirmed the upload, and the processing, the catalog, and the notification continue it; the publisher sends metrics too (the backlog of the outbox).

## Run and test

From `backend/video_uploading` (mise activates the `.venv`):

```sh
uv sync
uv run uvicorn --factory video_uploading.bootstrap:create_app --reload
mise run test      # pytest (the integration tests start Postgres and RustFS in containers, so Docker must run)
mise run migrate   # apply the Alembic migrations to the database of VIDEO_UPLOADING_DATABASE_URL
mise run openapi   # write openapi.json (the web client is generated from it; a test fails when it is stale)
mise run check     # static checks CI runs: ruff check, ruff format --check, ty check, lint-imports (changes nothing)
mise run format    # ruff check --fix and ruff format (changes files)
```

The same tasks run from the repository root for one project or for all of them: `mise run test video_uploading`, `mise run check`, `mise run format`.

Docker: the build fetches the common library from the private repository, so it needs a token as a build secret: `export GITHUB_TOKEN=$(gh auth token)`, then `docker build --secret id=github_token,env=GITHUB_TOKEN -t video-uploading:dev .` and `docker run --rm -p 127.0.0.1:8002:8000 --env-file .env video-uploading:dev`. In Compose the service listens on host port 8002.

## Details

They live in `.claude/rules/` and load by themselves when you open the files they describe:

| Rule                        | About                                                                                         |
| --------------------------- | --------------------------------------------------------------------------------------------- |
| `rules/api.md`              | the endpoints, the access token, the OpenAPI file and the Bruno requests                      |
| `rules/multipart-upload.md` | the parts, the key of the object, the storage and the record, how a confirmation is made safe |
| `rules/events.md`           | `VideoUploaded`, the outbox, the publisher container                                          |
| `rules/configuration.md`    | the variables, the ports, observability                                                       |

## Local specifics

- `bootstrap.py` is the composition root: it creates `Settings` and wires adapters (`create_app(settings, jwks_http=None)`: the tests give an HTTP client with a fake `auth` behind it). `domain` and `application` never read the environment.
- HTTP routers live in `adapters/inbound/http/`; tests of adapters, settings, and CORS are in `tests/integration/` and pass an explicit `Settings`.
- `tests/architecture/` checks that the dependency rule really fails: it copies the project, adds a module that breaks the rule, and expects `lint-imports` to fail.
- The service uses the common library `mytube-common`, pinned to a tag in `pyproject.toml` (`[tool.uv.sources]`). To move to a new version change the tag, then run `uv lock --upgrade-package mytube-common`.
- The Python version is pinned in three places: `mise.toml`, `Dockerfile`, and `requires-python` in `pyproject.toml`. Change them together.
