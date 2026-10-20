# auth

Identity service: sign-up, login, refresh/logout, JWT issuing, JWKS, and later email/password change and password reset (epic E3). Principles are in `.claude/`; this file holds only what is specific to `auth`.

## Status

Done: sign-up, login, token refresh, logout, and the JWKS (epic E3-S1…S5). Not yet: the email and password change and the password reset (E3-S6…S8).

| Endpoint                     | What it does                                                                                                                                          |
| ---------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------- |
| `POST /accounts`             | Sign-up. 201 with the id, 409 for a taken email, 422 for invalid input (the password is never echoed)                                                 |
| `POST /login`                | Checks the password. Access token (ES256 JWT) in the body, refresh token in an httpOnly `SameSite=Strict` cookie (0034). One 401 for every wrong pair |
| `POST /refresh`              | The refresh cookie gives a new access token; 401 and the cookie dropped if the token is unknown, expired, or revoked                                  |
| `POST /logout`               | Revokes the refresh token and drops the cookie; 204 whether or not there was a token                                                                  |
| `GET /.well-known/jwks.json` | The public key (a JWKS with the `kid` of the tokens), cacheable for 5 minutes, for the services that verify tokens                                    |
| `GET /health`, `GET /ready`  | Liveness; readiness (answers 503 while the database is down)                                                                                          |

A sign-up writes `UserRegistered` to the outbox in the same transaction. The container `auth-outbox-publisher` (`python -m auth.outbox_publisher`) publishes it to `identity-events` with the Avro schema in `schemas/identity-events/`. Decisions: 0020, 0029, 0030, 0032, 0034.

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

## Configuration

Environment variables with the `AUTH_` prefix, read once into `Settings` (`src/auth/settings.py`). Locally mise loads `.env` (git-ignored); `.env.example` lists every variable. Put a JSON value in single quotes (`AUTH_CORS_ORIGINS='["http://localhost:5173"]'`): mise removes the double quotes inside an unquoted value, and the JSON breaks.

| Variable                      | Meaning                                                                      | Default       |
| ----------------------------- | ---------------------------------------------------------------------------- | ------------- |
| `AUTH_CORS_ORIGINS`           | Allowed browser origins, JSON list                                           | `[]`          |
| `AUTH_DATABASE_URL`           | SQLAlchemy URL of the service's Postgres, driver psycopg                     | required      |
| `AUTH_JWT_PRIVATE_KEY_FILE`   | PEM file with the ES256 (P-256) signing key; in Compose a file secret        | required      |
| `AUTH_JWT_ISSUER`             | `iss` of the access tokens                                                   | `mytube-auth` |
| `AUTH_ACCESS_TOKEN_LIFETIME`  | Access token lifetime (seconds or ISO 8601)                                  | 15 minutes    |
| `AUTH_REFRESH_TOKEN_LIFETIME` | Refresh token and cookie lifetime                                            | 30 days       |
| `AUTH_COOKIE_SECURE`          | `Secure` flag of the refresh cookie; `false` only for plain-HTTP development | `true`        |

OpenTelemetry is configured by the standard variables, read by the SDK and not by `Settings`: `OTEL_SERVICE_NAME` (`auth`) and `OTEL_EXPORTER_OTLP_ENDPOINT` (the collector: `http://localhost:4318` when run on the host, `http://otel-collector:4318` in Compose, set in `compose.yml`). The tests set `OTEL_SDK_DISABLED=true`.

The outbox publisher has its own settings, read in `PublisherSettings`: `AUTH_DATABASE_URL`, `AUTH_KAFKA_BOOTSTRAP_SERVERS`, `AUTH_SCHEMA_REGISTRY_URL`, and `AUTH_SCHEMAS_DIR` (default `schemas`). The schemas of the events are registered by `mise run schemas-register` from the repository root (done by `stack:up`).

## Topics

Publishes through the outbox: `identity-events` (`UserRegistered` now, `UserEmailChanged` planned), `password-resets` (`PasswordResetRequested`). Consumes nothing.

## Local specifics

- `bootstrap.py` is the composition root: it creates `Settings` and wires adapters. `domain` and `application` never read the environment.
- HTTP routers live in `adapters/inbound/http/`; tests of adapters, settings, and CORS are in `tests/integration/` and pass an explicit `Settings`.
- `tests/architecture/` checks that the dependency rule really fails: it copies the project, adds a module that breaks the rule, and expects `lint-imports` to fail.
- The service uses the common library `mytube-common`, pinned to a tag in `pyproject.toml` (`[tool.uv.sources]`). To move to a new version change the tag, then run `uv lock --upgrade-package mytube-common`.
- The Python version is pinned in three places: `mise.toml`, `Dockerfile`, and `requires-python` in `pyproject.toml`. Change them together.
- `auth` has grown past the skeleton (database, signing key, outbox publisher), so it is no longer the template for a new service: copy `user` (still the skeleton) and take the database, migrations, and outbox parts from here when the new service needs them. Rename the package, `env_prefix`, `root_package` and layers in the import-linter contracts, then run `uv lock`. The `test`, `check`, and `format` tasks in `mise.toml` are copied with it: they are how the root tasks find the project. Also add a workflow for the new service like `.github/workflows/user.yml` (its paths, its folder, and its compose service name; the steps are in the reusable `.github/workflows/python-service.yml`) and its CI badge in the root `README.md`.
