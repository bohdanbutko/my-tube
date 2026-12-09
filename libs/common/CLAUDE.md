# common

The shared infrastructure library (epic E2): infrastructure code only, no business logic, no domain or event models (those stay in each service, as tolerant readers). Principles are in `.claude/` (`architecture/shared-library.md`, decisions 0008 and 0027); this file holds only what is specific to the library.

## Status

Done: the event envelope (`events`), the outbox with its publisher (`outbox`), Kafka with Avro through Schema Registry (`kafka`). Observability (`observability`): `setup_observability(app)` and `setup_logging()`; the outbox publisher process (`run_outbox_publisher`, the main of a service's `<service>-outbox-publisher` container); test plugins (`testing`). Verification of access tokens (`auth`, E2-S6). Retries and dead-letter topics for the consumer (`kafka.RetryPolicy`, E2-S8), the trace context of an event (`tracing`, E2-S9), `setup_tracing`, and the main of a process without HTTP (`process.run_process`, `keep_running`). Metrics (E11-S2): the requests of an HTTP service, the events a consumer handled, retried, or sent to the dead letters, and the size of the outbox backlog (`setup_metrics`). The helpers every HTTP service had copied (the check of the database, the token dependency, the 422 helpers, the collected events of a unit of work, and a fake `auth` for tests) are in `mytube_common.http` and `testing.auth` (0.8.0, `rules/http.md`); the endpoints themselves (`/health`, `/ready`) stay in each service, as 0.9.0 has it. The login of a Kafka client with a user and a password (`kafka.client_config`, from `KAFKA_SASL_*` of the environment) is 0.10.0 (E12-S7, `rules/events-and-traces.md`). `JwtVerifier` takes the audience of the tokens (0.11.0, E14-S1), and the outbox publisher measures its own liveness (the age of the oldest event, the time since the last run, a heartbeat file; 0.11.0, E14-S4). `AuthClient` asks `auth` for the email of a user with a service token (0.12.0, E14-S2, 0045). The requests are measured by route template too, and `process.run_every` runs a periodic job of a service (0.13.0, I-46, I-05). The outbox publisher deletes the events it published more than `retention` (7 days) ago, and `JwksClient` does not ask `auth` again before the minimum interval while it is down and no key is known (0.14.0, review fixes). `RetryPolicy` refuses, when it is made, a number of attempts or a delay that cannot work, and pauses that add up to more than two minutes (the consumer does not poll while it sleeps; 0.14.1). This is version 0.14.1. `common-v0.2.0` is the first release a service uses (auth).

## Run and test

From `libs/common` (mise activates the `.venv`):

```sh
uv sync
mise run test      # pytest
mise run check     # static checks CI runs: ruff check, ruff format --check, ty check (changes nothing)
mise run format    # ruff check --fix and ruff format (changes files)
```

The same tasks run from the repository root: `mise run test common`, `mise run check`, `mise run format`.

## Details

They live in `.claude/rules/` and load by themselves when you open the files they describe:

| Rule                         | About                                                                     |
| ---------------------------- | ------------------------------------------------------------------------- |
| `rules/releasing.md`         | how a version is released and how services upgrade                        |
| `rules/testing-plugins.md`   | the pytest plugins with real infrastructure in containers                 |
| `rules/auth-verification.md` | `JwtVerifier`, `JwksClient`, 401 and 503                                  |
| `rules/http.md`              | the database check, the token dependency, 422 helpers, `OutboxEvents`     |
| `rules/events-and-traces.md` | retries and dead letters, the trace context of an event, the process main |

## Local specifics

- The package is `src/mytube_common/`; tests are in `tests/unit/` and (against real infrastructure in containers, so Docker must run) `tests/integration/`.
- The Python version is pinned in two places: `mise.toml` and `requires-python` in `pyproject.toml`.
