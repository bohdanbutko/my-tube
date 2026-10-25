---
paths:
  - "backend/*/tests/**"
  - "libs/*/tests/**"
  - "frontend/web/tests/**"
  - "tests/e2e/**"
---

# Tests

- `tests/unit/` — domain and application only. No database, no brokers, no mocks of them: outbound ports are replaced with in-memory implementations.
- `tests/integration/` — adapters against real Postgres, RustFS, Kafka, and RabbitMQ in containers.
- Event-sourced aggregates are tested in the given / when / then form.
- Cover the core behavior, not every line. A test is written for behavior that can break and matters; do not add a second test for what another test already proves, and do not test the framework or a trivial getter.
- Tests import the service's own package, never another service's code.
- The id of a test does not change between runs: no `uuid4()`, time, or random values in the parameters of `parametrize` (use fixed values or `ids=`). VS Code and `pytest-xdist` run the tests they found by their ids, and a test with a new id is "not found": the whole run fails.
- `tests/e2e/` tests go only through public interfaces (HTTP APIs and the client) against the running Docker Compose stack.

More: `.claude/architecture/testing.md`.
