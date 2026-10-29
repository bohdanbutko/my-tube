# video-catalog

Catalog service: the event-sourced `Video` aggregate, the feed, the video page, and the processing status (epic E6). Principles are in `.claude/`; this file holds only what is specific to `video-catalog`.

## Status

E6-S1 is half done. The layers of decision 0038 are in place (`domain`, `application`, `infrastructure`, `presentation`), with the `Video` aggregate and three commands (`RegisterUploadedVideo`, `MarkVideoReady`, `MarkVideoFailed`) tested with in-memory fakes. There is no database and no consumer yet (the second half of E6-S1), so the service still only answers `/health`, with `Settings` and CORS. Created from the skeleton that `auth` was before E3; how to copy a skeleton is in `backend/auth/CLAUDE.md`.

## How the catalog takes events

`VideoUploaded` comes from `video-uploads`, `VideoReady` and `VideoFailed` from `video-processing`: two topics, read independently, so the events of one video may come in any order (and a replay of the topics mixes them).

- The first event that mentions a video creates it; each event fills only its own part (`register_upload` the author, the title, and the description; `mark_ready` the player data; `mark_failed` the reason). The result is the same in any order, and an event that comes twice does what it does once.
- The status goes forward: `uploaded` → `ready` or `failed`, and `failed` → `ready` (processed again). A ready video never goes back to `uploaded`, and `mark_failed` on a ready video raises `InvalidTransition`; the command handler logs it and acknowledges the event, so the video stays playable.
- `ready_at` is the time of the `VideoReady` event, not the time it was read, and the first one stays: it orders the feed, and a replay must not move a video.
- A video is shown in the feed only when it is ready **and** its upload event has been read (it has an author and a title); until then it is hidden.

## Run and test

From `backend/video_catalog` (mise activates the `.venv`):

```sh
uv sync
uv run uvicorn --factory video_catalog.bootstrap:create_app --reload
mise run test      # pytest
mise run check     # static checks CI runs: ruff check, ruff format --check, ty check, lint-imports (changes nothing)
mise run format    # ruff check --fix and ruff format (changes files)
```

The same tasks run from the repository root for one project or for all of them: `mise run test video_catalog`, `mise run check`, `mise run format`.

Docker: the build fetches the common library from the private repository, so it needs a token as a build secret: `export GITHUB_TOKEN=$(gh auth token)`, then `docker build --secret id=github_token,env=GITHUB_TOKEN -t video-catalog:dev .` and `docker run --rm -p 127.0.0.1:8004:8000 --env-file .env video-catalog:dev`. In Compose the service listens on host port 8004.

## Configuration

Environment variables with the `VIDEO_CATALOG_` prefix, read once into `Settings` (`src/video_catalog/settings.py`). Locally mise loads `.env` (git-ignored); `.env.example` lists every variable. Put a JSON value in single quotes (`VIDEO_CATALOG_CORS_ORIGINS='["http://localhost:5173"]'`): mise removes the double quotes inside an unquoted value, and the JSON breaks.

| Variable                     | Meaning                            | Default |
| ---------------------------- | ---------------------------------- | ------- |
| `VIDEO_CATALOG_CORS_ORIGINS` | Allowed browser origins, JSON list | `[]`    |

## Topics

Publishes nothing. Consumes `video-uploads` (`VideoUploaded`) and `video-processing` (`VideoReady`, `VideoFailed`).

## Local specifics

- `bootstrap.py` is the composition root: it creates `Settings` and wires the layers. `domain` and `application` never read the environment.
- HTTP routers live in `presentation/http/`; tests of adapters, settings, and CORS are in `tests/integration/` and pass an explicit `Settings`.
- `tests/architecture/` checks that the dependency rules of the layers really fail: it copies the project, adds a module that breaks the rule, and expects `lint-imports` to fail.
- The service uses the common library `mytube-common`, pinned to a tag in `pyproject.toml` (`[tool.uv.sources]`). To move to a new version change the tag, then run `uv lock --upgrade-package mytube-common`.
- The Python version is pinned in three places: `mise.toml`, `Dockerfile`, and `requires-python` in `pyproject.toml`. Change them together.
