# notification

Notification service: emails (to Mailpit locally), and real-time notifications (epic E8). Principles are in `.claude/`; this file holds only what is specific to `notification`.

## Status

E8-S1…S3 are done: the container `notification-consumer` (`python -m notification.consumer`, the same image) reads `password-resets`, `video-uploads`, and `video-processing`, keeps what it knows of each video in its own Postgres, and sends an email to the author (at the address it asks `auth` for at that moment since E14-S2, decision 0045; it keeps no addresses) when a video is ready or failed (to Mailpit locally). Moved to `common` 0.7.0: dead letters, traces (a handled event continues the trace of the event), metrics, and the main of the consumer (`mytube_common.process`). The real-time notifications (E8-S4, decision 0041) are done: the HTTP side serves `GET /notifications/stream`, server-sent events for the signed-in user (the only endpoint that needs an access token), next to `/health`, `/ready`, CORS; since I-45 (decision 0047) Postgres `LISTEN/NOTIFY` wakes the streams and the consumer deletes old entries. Created from the skeleton that `auth` was before E3; how to copy a skeleton is in `backend/auth/CLAUDE.md`.

Publishes nothing. Consumes `video-uploads` (`VideoUploaded`), `video-processing` (`VideoReady`, `VideoFailed`), and `password-resets` (`PasswordResetRequested`, E8-S6: the email with the link to set a new password).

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

## Details

They live in `.claude/rules/` and load by themselves when you open the files they describe:

| Rule                     | About                                                                   |
| ------------------------ | ----------------------------------------------------------------------- |
| `rules/emails.md`        | the address from `auth`, the order of the events, when an email is sent |
| `rules/realtime.md`      | the inbox, the stream of server-sent events, the token, reconnecting    |
| `rules/configuration.md` | the variables of the service                                            |

## Local specifics

- `bootstrap.py` is the composition root: it creates `Settings` and wires adapters. `domain` and `application` never read the environment.
- HTTP routers live in `adapters/inbound/http/`; tests of adapters, settings, and CORS are in `tests/integration/` and pass an explicit `Settings`.
- `tests/architecture/` checks that the dependency rule really fails: it copies the project, adds a module that breaks the rule, and expects `lint-imports` to fail.
- The service uses the common library `mytube-common`, pinned to a tag in `pyproject.toml` (`[tool.uv.sources]`). To move to a new version change the tag, then run `uv lock --upgrade-package mytube-common`.
- The Python version is pinned in three places: `mise.toml`, `Dockerfile`, and `requires-python` in `pyproject.toml`. Change them together.
