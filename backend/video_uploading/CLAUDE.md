# video-uploading

Ingestion service: issues presigned URLs for direct uploads, confirms an upload, and publishes `VideoUploaded` (epic E4). Principles are in `.claude/`; this file holds only what is specific to `video-uploading`.

## Status

E4-S1 is done: an upload in parts (decision 0036). E4-S2, the confirmation and the `VideoUploaded` event, comes next. The flow is in `flows/video-upload.md`. Every endpoint needs an access token (`Authorization: Bearer`): a missing, expired, or forged one is a **401** with `WWW-Authenticate: Bearer`; when the keys of `auth` cannot be had at all it is a **503** (`adapters/inbound/http/authentication.py`, built on `mytube_common.auth`).

| Endpoint                    | What it does                                                                                                                                                                         |
| --------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `POST /uploads`             | `{title, description, content_type, size}` -> 201 `{video_id, part_size, parts_count}`. Starts the multipart upload in the storage and keeps the record. 422 names the field         |
| `POST /uploads/{id}/parts`  | `{numbers}` -> the presigned URLs of those parts (at most 100 at a time), each made for the exact length of its part, and the time they expire. 404 for an unknown or foreign upload |
| `GET /uploads/{id}`         | The status and the parts the storage already has (`ListParts` is the source of truth): how an interrupted upload continues                                                           |
| `GET /health`, `GET /ready` | Liveness; readiness (503 while the database is down)                                                                                                                                 |

How it works:

- The service chooses the size of a part (16 MiB, larger when a file would need more than 10,000 parts) and the client follows it. The client `PUT`s the bytes of a part to its URL; the storage refuses a part of any other length than the one signed.
- The object is `raw-videos/{video_id}/source`; no name from the user is used in a key. The storage is told the content type when the upload starts.
- The storage is started first and the record second: if the database fails in between, what is left is an upload nobody uses, which the lifecycle rule of the bucket aborts after a day (`mise run storage-buckets` at the root sets the rule and the CORS of the bucket).
- The URLs are signed for `STORAGE_PUBLIC_ENDPOINT`, the address of the browser (a signature covers the host); the calls of the service go to `STORAGE_ENDPOINT`. In Compose that is `localhost:9000` and `storage:9000`.
- `boto3` runs in threads (`asyncio.to_thread`) in one adapter, `adapters/outbound/s3/storage.py` (`aioboto3` was measured and rejected, 0036).
- Not here yet: the confirmation, the event, a key of the storage that is limited to one bucket (E14), and cleaning the records of uploads that were never completed (E14).

## Run and test

From `backend/video_uploading` (mise activates the `.venv`):

```sh
uv sync
uv run uvicorn --factory video_uploading.bootstrap:create_app --reload
mise run test      # pytest (the integration tests start Postgres and RustFS in containers, so Docker must run)
mise run migrate   # apply the Alembic migrations to the database of VIDEO_UPLOADING_DATABASE_URL
mise run check     # static checks CI runs: ruff check, ruff format --check, ty check, lint-imports (changes nothing)
mise run format    # ruff check --fix and ruff format (changes files)
```

The same tasks run from the repository root for one project or for all of them: `mise run test video_uploading`, `mise run check`, `mise run format`.

Docker: the build fetches the common library from the private repository, so it needs a token as a build secret: `export GITHUB_TOKEN=$(gh auth token)`, then `docker build --secret id=github_token,env=GITHUB_TOKEN -t video-uploading:dev .` and `docker run --rm -p 127.0.0.1:8002:8000 --env-file .env video-uploading:dev`. In Compose the service listens on host port 8002.

## Configuration

Environment variables with the `VIDEO_UPLOADING_` prefix, read once into `Settings` (`src/video_uploading/settings.py`). Locally mise loads `.env` (git-ignored); `.env.example` lists every variable. Put a JSON value in single quotes (`VIDEO_UPLOADING_CORS_ORIGINS='["http://localhost:5173"]'`): mise removes the double quotes inside an unquoted value, and the JSON breaks.

| Variable                                  | Meaning                                                               | Default                                      |
| ----------------------------------------- | --------------------------------------------------------------------- | -------------------------------------------- |
| `VIDEO_UPLOADING_CORS_ORIGINS`            | Allowed browser origins, JSON list                                    | `[]`                                         |
| `VIDEO_UPLOADING_DATABASE_URL`            | SQLAlchemy URL of the service's Postgres, driver psycopg              | required                                     |
| `VIDEO_UPLOADING_JWKS_URL`                | The JWKS of `auth` (`<auth>/.well-known/jwks.json`)                   | required                                     |
| `VIDEO_UPLOADING_JWT_ISSUER`              | The `iss` that the tokens must have (the `AUTH_JWT_ISSUER` of `auth`) | `mytube-auth`                                |
| `VIDEO_UPLOADING_STORAGE_ENDPOINT`        | The object storage as the service reaches it                          | required                                     |
| `VIDEO_UPLOADING_STORAGE_PUBLIC_ENDPOINT` | The storage as the browser reaches it (the URLs are signed for it)    | the storage endpoint                         |
| `VIDEO_UPLOADING_STORAGE_ACCESS_KEY`      | Access key of the storage                                             | required                                     |
| `VIDEO_UPLOADING_STORAGE_SECRET_KEY`      | Secret key of the storage                                             | required                                     |
| `VIDEO_UPLOADING_STORAGE_BUCKET`          | Bucket of the raw files                                               | `raw-videos`                                 |
| `VIDEO_UPLOADING_MAX_UPLOAD_SIZE`         | The largest file, in bytes                                            | 20 GiB                                       |
| `VIDEO_UPLOADING_PART_SIZE`               | The size of a part, in bytes (at least 5 MiB, the rule of S3)         | 16 MiB                                       |
| `VIDEO_UPLOADING_CONTENT_TYPES`           | The accepted types of file, JSON list                                 | `video/mp4`, `video/webm`, `video/quicktime` |
| `VIDEO_UPLOADING_MAX_PARTS_PER_REQUEST`   | How many URLs of parts one request may ask for                        | 100                                          |
| `VIDEO_UPLOADING_PART_URL_LIFETIME`       | How long a URL of a part works                                        | 1 hour                                       |

The password of the database is `VIDEO_UPLOADING_DB_PASSWORD` in the `.env` at the root of the repository (Compose reads it); the Postgres is published on `localhost:5433` (`auth` has 5432).

## Topics

Publishes (planned with E4-S2, through the outbox): `video-uploads` (`VideoUploaded`). Consumes nothing.

## Local specifics

- `bootstrap.py` is the composition root: it creates `Settings` and wires adapters (`create_app(settings, jwks_http=None)`: the tests give an HTTP client with a fake `auth` behind it). `domain` and `application` never read the environment.
- HTTP routers live in `adapters/inbound/http/`; tests of adapters, settings, and CORS are in `tests/integration/` and pass an explicit `Settings`.
- `tests/architecture/` checks that the dependency rule really fails: it copies the project, adds a module that breaks the rule, and expects `lint-imports` to fail.
- The service uses the common library `mytube-common`, pinned to a tag in `pyproject.toml` (`[tool.uv.sources]`). To move to a new version change the tag, then run `uv lock --upgrade-package mytube-common`.
- The Python version is pinned in three places: `mise.toml`, `Dockerfile`, and `requires-python` in `pyproject.toml`. Change them together.
