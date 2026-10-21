# video-uploading

Ingestion service: issues presigned URLs for direct uploads, confirms an upload, and publishes `VideoUploaded` (epic E4). Principles are in `.claude/`; this file holds only what is specific to `video-uploading`.

## Status

The foundation of E4: `/health`, `/ready` (503 while the database is down), `Settings`, CORS, its own Postgres (`video-uploading-db`, 0029), and the dependency that tells who a request is from (`adapters/inbound/http/authentication.py`, built on `mytube_common.auth`, `common-v0.6.0`). No domain, no migrations, no events yet: the upload itself is E4-S1 and E4-S2 (decision 0036). Created from the skeleton that `auth` was before E3; how to copy a skeleton is in `backend/auth/CLAUDE.md`.

The dependency `create_current_account(verifier)` gives an endpoint the `Principal` of the access token: a missing, expired, or forged token is a **401** with `WWW-Authenticate: Bearer`; when the keys of `auth` cannot be had at all it is a **503** (the token may be fine, and logging in again would not help).

## Run and test

From `backend/video_uploading` (mise activates the `.venv`):

```sh
uv sync
uv run uvicorn --factory video_uploading.bootstrap:create_app --reload
mise run test      # pytest (the integration tests start Postgres in a container, so Docker must run)
mise run check     # static checks CI runs: ruff check, ruff format --check, ty check, lint-imports (changes nothing)
mise run format    # ruff check --fix and ruff format (changes files)
```

The same tasks run from the repository root for one project or for all of them: `mise run test video_uploading`, `mise run check`, `mise run format`.

Docker: the build fetches the common library from the private repository, so it needs a token as a build secret: `export GITHUB_TOKEN=$(gh auth token)`, then `docker build --secret id=github_token,env=GITHUB_TOKEN -t video-uploading:dev .` and `docker run --rm -p 127.0.0.1:8002:8000 --env-file .env video-uploading:dev`. In Compose the service listens on host port 8002.

## Configuration

Environment variables with the `VIDEO_UPLOADING_` prefix, read once into `Settings` (`src/video_uploading/settings.py`). Locally mise loads `.env` (git-ignored); `.env.example` lists every variable. Put a JSON value in single quotes (`VIDEO_UPLOADING_CORS_ORIGINS='["http://localhost:5173"]'`): mise removes the double quotes inside an unquoted value, and the JSON breaks.

| Variable                       | Meaning                                                  | Default  |
| ------------------------------ | -------------------------------------------------------- | -------- |
| `VIDEO_UPLOADING_CORS_ORIGINS` | Allowed browser origins, JSON list                       | `[]`     |
| `VIDEO_UPLOADING_DATABASE_URL` | SQLAlchemy URL of the service's Postgres, driver psycopg | required |

The password of the database is `VIDEO_UPLOADING_DB_PASSWORD` in the `.env` at the root of the repository (Compose reads it); the Postgres is published on `localhost:5433` (`auth` has 5432).

## Topics

Publishes (planned, through the outbox): `video-uploads` (`VideoUploaded`). Consumes nothing.

## Local specifics

- `bootstrap.py` is the composition root: it creates `Settings` and wires adapters. `domain` and `application` never read the environment.
- HTTP routers live in `adapters/inbound/http/`; tests of adapters, settings, and CORS are in `tests/integration/` and pass an explicit `Settings`.
- `tests/architecture/` checks that the dependency rule really fails: it copies the project, adds a module that breaks the rule, and expects `lint-imports` to fail.
- The service uses the common library `mytube-common`, pinned to a tag in `pyproject.toml` (`[tool.uv.sources]`). To move to a new version change the tag, then run `uv lock --upgrade-package mytube-common`.
- The Python version is pinned in three places: `mise.toml`, `Dockerfile`, and `requires-python` in `pyproject.toml`. Change them together.
