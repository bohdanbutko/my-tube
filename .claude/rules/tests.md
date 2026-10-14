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
- Tests import the service's own package, never another service's code.
- `tests/e2e/` tests go only through public interfaces (HTTP APIs and the client) against the running Docker Compose stack.

More: `.claude/architecture/testing.md`.
