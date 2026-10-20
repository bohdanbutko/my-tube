# notification

Notification service: a local email directory fed by events, emails (to Mailpit locally), and real-time notifications (epic E8). Principles are in `.claude/`; this file holds only what is specific to `notification`.

## Status

Skeleton only: `/health`, `/ready`, `Settings`, CORS. No domain, no database, no events yet. Created from the skeleton that `auth` was before E3; how to copy a skeleton is in `backend/auth/CLAUDE.md`.

## Run and test

From `backend/notification` (mise activates the `.venv`):

```sh
uv sync
uv run uvicorn --factory notification.bootstrap:create_app --reload
mise run test      # pytest
mise run check     # static checks CI runs: ruff check, ruff format --check, ty check, lint-imports (changes nothing)
mise run format    # ruff check --fix and ruff format (changes files)
```

The same tasks run from the repository root for one project or for all of them: `mise run test notification`, `mise run check`, `mise run format`.

Docker: the build fetches the common library from the private repository, so it needs a token as a build secret: `export GITHUB_TOKEN=$(gh auth token)`, then `docker build --secret id=github_token,env=GITHUB_TOKEN -t notification:dev .` and `docker run --rm -p 127.0.0.1:8005:8000 --env-file .env notification:dev`. In Compose the service listens on host port 8005.

## Configuration

Environment variables with the `NOTIFICATION_` prefix, read once into `Settings` (`src/notification/settings.py`). Locally mise loads `.env` (git-ignored); `.env.example` lists every variable. Put a JSON value in single quotes (`NOTIFICATION_CORS_ORIGINS='["http://localhost:5173"]'`): mise removes the double quotes inside an unquoted value, and the JSON breaks.

| Variable                    | Meaning                            | Default |
| --------------------------- | ---------------------------------- | ------- |
| `NOTIFICATION_CORS_ORIGINS` | Allowed browser origins, JSON list | `[]`    |

## Topics

Publishes nothing. Consumes `identity-events` (`UserRegistered`, `UserEmailChanged`), `password-resets` (`PasswordResetRequested`), and `video-processing` (`VideoReady`, `VideoFailed`).

## Local specifics

- `bootstrap.py` is the composition root: it creates `Settings` and wires adapters. `domain` and `application` never read the environment.
- HTTP routers live in `adapters/inbound/http/`; tests of adapters, settings, and CORS are in `tests/integration/` and pass an explicit `Settings`.
- `tests/architecture/` checks that the dependency rule really fails: it copies the project, adds a module that breaks the rule, and expects `lint-imports` to fail.
- The service uses the common library `mytube-common`, pinned to a tag in `pyproject.toml` (`[tool.uv.sources]`). To move to a new version change the tag, then run `uv lock --upgrade-package mytube-common`.
- The Python version is pinned in three places: `mise.toml`, `Dockerfile`, and `requires-python` in `pyproject.toml`. Change them together.
