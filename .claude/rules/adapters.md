---
paths:
  - "backend/*/src/*/adapters/**"
---

# Adapters

- `inbound` calls use cases from `application` and contains no business logic. An HTTP endpoint and a broker consumer call the same use cases.
- `outbound` implements ports from `application`.
- Integration events are published only through the outbox from `common`, never directly to Kafka from a request handler.
- Consumers are idempotent and use the retry and DLQ helpers from `common`.
- Adapters are covered by integration tests against real Postgres, RustFS, Kafka, and RabbitMQ in containers. No database or broker mocks.
- Models of other services' events are defined here, with only the needed fields (tolerant reader). Publisher code is never imported.

More: `.claude/architecture/event-driven.md`, `.claude/architecture/testing.md`.
