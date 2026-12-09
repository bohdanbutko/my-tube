# user

Profile service: profiles, avatars, and later subscriptions (epics E6 and E8 of the backlog). Principles are in `.claude/`; this file holds only what is specific to `user`.

## Status

E9-S1…S3 are done: the container `user-consumer` makes a profile for every `UserRegistered` (from the first event of the topic), `GET /profiles/{user_id}` is public, `PUT /profile` changes the name and the bio of the profile of the access token. The avatar (E9-S3, 0042) is done: `POST /profile/avatar` gives a URL for one `PUT` straight to the storage, `POST /profile/avatar/confirm` sets it. Own Postgres (port 5437), `mytube-common` (the tag is in `pyproject.toml`). Created from the skeleton that `auth` was before E3; how to copy a skeleton is in `backend/auth/CLAUDE.md`.

Publishes nothing. Consumes `identity-events` (`UserRegistered` creates the profile).

## Run and test

From `backend/user` (mise activates the `.venv`):

```sh
uv sync
uv run uvicorn --factory user.bootstrap:create_app --reload
mise run test      # pytest
mise run check     # static checks CI runs: ruff check, ruff format --check, ty check, lint-imports (changes nothing)
mise run format    # ruff check --fix and ruff format (changes files)
```

The same tasks run from the repository root for one project or for all of them: `mise run test user`, `mise run check`, `mise run format`.

Docker: the build fetches the common library from the private repository, so it needs a token as a build secret: `export GITHUB_TOKEN=$(gh auth token)`, then `docker build --secret id=github_token,env=GITHUB_TOKEN -t user:dev .` and `docker run --rm -p 127.0.0.1:8001:8000 --env-file .env user:dev`. In Compose the service listens on host port 8001.

## Details

They live in `.claude/rules/` and load by themselves when you open the files they describe:

| Rule                     | About                                               |
| ------------------------ | --------------------------------------------------- |
| `rules/profiles.md`      | the profile, how it is made from the event, the API |
| `rules/configuration.md` | the variables of the service                        |

## Local specifics

- `bootstrap.py` is the composition root: it creates `Settings` and wires adapters. `domain` and `application` never read the environment.
- HTTP routers live in `adapters/inbound/http/`; tests of adapters, settings, and CORS are in `tests/integration/` and pass an explicit `Settings`.
- `tests/architecture/` checks that the dependency rule really fails: it copies the project, adds a module that breaks the rule, and expects `lint-imports` to fail.
- The service uses the common library `mytube-common`, pinned to a tag in `pyproject.toml` (`[tool.uv.sources]`). To move to a new version change the tag, then run `uv lock --upgrade-package mytube-common`.
- The Python version is pinned in three places: `mise.toml`, `Dockerfile`, and `requires-python` in `pyproject.toml`. Change them together.
