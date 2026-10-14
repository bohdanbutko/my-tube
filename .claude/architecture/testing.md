# Testing

## The pyramid

- **Domain logic — TDD.** Test first, then implementation, then refactoring. Tests are fast, with no database and no mocks.
- **Event-sourced aggregates** are tested in a given / when / then form: given past events, when a command runs, then expect new events.
- **Application use cases** are tested with in-memory port implementations.
- **Adapters — integration tests** against real Postgres, RustFS, Kafka, and RabbitMQ in containers. No database or broker mocks.
- **Contract tests** for integration events: schema compatibility checks through Schema Registry in CI, plus tests that the publisher produces and consumers read messages using the registered schemas.
- **A few e2e tests:** key scenarios end to end (sign-up → upload → processing → watching) on a running Docker Compose stack.
- **The Rust service** is tested with the built-in `cargo test`.

## Where tests live

| Tests                             | Location                                                                          |
| --------------------------------- | --------------------------------------------------------------------------------- |
| Python unit (domain, application) | `backend/<service>/tests/unit/`, `libs/common/tests/unit/`                        |
| Python integration (adapters)     | `backend/<service>/tests/integration/`, `libs/common/tests/integration/`          |
| Rust integration                  | `backend/video_streaming/tests/` (cargo convention); unit tests inline in modules |
| Client                            | `frontend/web/tests/`                                                             |
| e2e                               | `tests/e2e/` — a separate project; it defines the task `e2e`, not `test`          |

Tests run in the environment of the project they belong to. There is no shared test tree mirroring the code.

## Must be verified

- Idempotency: redelivering an event does not change state.
- Outbox: the event is delivered after the service crashes between commit and publish.
- Worker graceful shutdown: a job is not lost when a worker stops.

## CI

Each service and `common` are tested by their own GitHub Actions workflow, triggered only by changes in their folder.
