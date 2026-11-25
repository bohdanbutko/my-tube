# auth

Identity service: sign-up, login, refresh/logout, JWT issuing, JWKS, and later email/password change and password reset (epic E3). Principles are in `.claude/`; this file holds only what is specific to `auth`.

## Status

Done: sign-up, login, token refresh, logout, and the JWKS (epic E3-S1…S5), and the change of the password and of the email (E3-S6). and the reset of a forgotten password (E3-S7, E3-S8: a link by email, one use, 30 minutes). Decisions: 0020, 0029, 0030, 0032, 0034. Moved to `common` 0.7.0: the outbox has the column `traceparent` (migration `f1e2d3c4b5a6`), so an event made in a request keeps the trace of the request, and the publisher and the consumers continue it; the publisher sends metrics too (the backlog of the outbox).

## Run and test

From `backend/auth` (mise activates the `.venv`):

```sh
uv sync
uv run uvicorn --factory auth.bootstrap:create_app --reload
mise run test      # pytest (the integration tests start Postgres in a container, so Docker must run)
mise run openapi   # write openapi.json (the client is generated from it; a test fails when it is stale)
mise run keys      # create the local signing key in .secrets/ (git ignores it; stack:up does it too)
mise run migrate   # apply the Alembic migrations to the database of AUTH_DATABASE_URL
mise run check     # static checks CI runs: ruff check, ruff format --check, ty check, lint-imports (changes nothing)
mise run format    # ruff check --fix and ruff format (changes files)
```

The same tasks run from the repository root for one project or for all of them: `mise run test auth`, `mise run check`, `mise run format`.

Docker: the build fetches the common library from the private repository, so it needs a token as a build secret: `export GITHUB_TOKEN=$(gh auth token)`, then `docker build --secret id=github_token,env=GITHUB_TOKEN -t auth:dev .` and `docker run --rm -p 127.0.0.1:8000:8000 --env-file .env auth:dev`.

## Details

They live in `.claude/rules/` and load by themselves when you open the files they describe:

| Rule                     | About                                                                        |
| ------------------------ | ---------------------------------------------------------------------------- |
| `rules/api.md`           | the endpoints: sign-up, login, refresh, logout, JWKS, health                 |
| `rules/events.md`        | `UserRegistered`, the outbox publisher, the topics                           |
| `rules/configuration.md` | the variables, the signing key, OpenTelemetry, the settings of the publisher |

## Local specifics

- `bootstrap.py` is the composition root: it creates `Settings` and wires adapters. `domain` and `application` never read the environment.
- HTTP routers live in `adapters/inbound/http/`; tests of adapters, settings, and CORS are in `tests/integration/` and pass an explicit `Settings`.
- `tests/architecture/` checks that the dependency rule really fails: it copies the project, adds a module that breaks the rule, and expects `lint-imports` to fail.
- The service uses the common library `mytube-common`, pinned to a tag in `pyproject.toml` (`[tool.uv.sources]`). To move to a new version change the tag, then run `uv lock --upgrade-package mytube-common`.
- The Python version is pinned in three places: `mise.toml`, `Dockerfile`, and `requires-python` in `pyproject.toml`. Change them together.
- `auth` has grown past the skeleton (database, signing key, outbox publisher), so it is no longer the template for a new service: copy `user` (still the skeleton) and take the database, migrations, and outbox parts from here when the new service needs them. Rename the package, `env_prefix`, `root_package` and layers in the import-linter contracts, then run `uv lock`. The `test`, `check`, and `format` tasks in `mise.toml` are copied with it: they are how the root tasks find the project. Also add a workflow for the new service like `.github/workflows/user.yml` (its paths, its folder, and its compose service name; the steps are in the reusable `.github/workflows/python-service.yml`) and its CI badge in the root `README.md`.
