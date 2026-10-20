# common

The shared infrastructure library (epic E2): infrastructure code only, no business logic, no domain or event models (those stay in each service, as tolerant readers). Principles are in `.claude/` (`architecture/shared-library.md`, decisions 0008 and 0027); this file holds only what is specific to the library.

## Status

Done: the event envelope (`events`), the outbox with its publisher (`outbox`), Kafka with Avro through Schema Registry (`kafka`). Observability (`observability`): `setup_observability(app)` and `setup_logging()`; the outbox publisher process (`run_outbox_publisher`, the main of a service's `<service>-outbox-publisher` container); test plugins (`testing`). Verification of access tokens (`auth`, E2-S6). `common-v0.2.0` is the first release a service uses (auth).

## Run and test

From `libs/common` (mise activates the `.venv`):

```sh
uv sync
mise run test      # pytest
mise run check     # static checks CI runs: ruff check, ruff format --check, ty check (changes nothing)
mise run format    # ruff check --fix and ruff format (changes files)
```

The same tasks run from the repository root: `mise run test common`, `mise run check`, `mise run format`.

## Releasing

1. Change the code and raise `version` in `pyproject.toml` (a change inside a minor version must stay backward compatible; a breaking change needs a new major version).
2. Merge the pull request after the checks pass.
3. Tag the merge commit `common-vX.Y.Z` (the same number as `version`) and push the tag. The release workflow checks that the tag equals `version` and that the commit is on `main`, runs the checks, and creates a GitHub Release.

Services upgrade on their own schedule: change the tag in the service's `pyproject.toml`, then `uv lock --upgrade-package mytube-common`.

To try an unreleased change in a service without touching its lock: `uv run --with-editable ../../libs/common <command>` from the service folder.

## Test plugins for services

`mytube_common.testing` holds pytest plugins with real infrastructure in containers: `postgres` (fixture `postgres_url`) and `kafka` (fixtures `kafka_stack`, with Kafka and Schema Registry, and `topic`). A service installs `mytube-common[testing]` in its dev group and switches a plugin on in its top-level `tests/conftest.py`: `pytest_plugins = ["mytube_common.testing.postgres"]`. The tests of `common` use the same plugins.

## Verifying access tokens

`mytube_common.auth` has no web framework in it. A service builds one `JwtVerifier(JwksClient(url, http_client), issuer)` at start (the URL is `<auth>/.well-known/jwks.json`, the issuer is the `AUTH_JWT_ISSUER` of `auth`) and calls `await verifier.verify(bearer_token(authorization_header))`, which returns a `Principal(account_id)`. Turning the errors into HTTP is the job of the service's inbound adapter (a FastAPI dependency in `adapters/inbound/http`):

- `InvalidToken` (a missing, expired, forged, or foreign token) is a **401** with `WWW-Authenticate: Bearer`;
- `JwksUnavailable` (auth cannot be reached and no key is known yet) is a **503**: it is not the fault of the token.

Rules the code keeps, each with a test that fails without it: the algorithm is fixed to ES256 and never read from the token; `exp`, `iss`, and `sub` are required; the keys are cached (TTL 300 s, like the `Cache-Control` of the endpoint) and fetched again for an unknown `kid` at most every 30 s, so made-up key ids cannot make a service hammer `auth`; requests that arrive together share one fetch; when `auth` is down the known keys stay in use. The audience claim comes with E14-S1.

## Local specifics

- The package is `src/mytube_common/`; tests are in `tests/unit/` and (against real infrastructure in containers, so Docker must run) `tests/integration/`.
- The Python version is pinned in two places: `mise.toml` and `requires-python` in `pyproject.toml`.
