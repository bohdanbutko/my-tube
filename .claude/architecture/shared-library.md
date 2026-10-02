# The `common` library

Lives in `libs/common`. Used by every Python service.

## What goes in

Only infrastructure code — stable and free of business logic:

- the event envelope (id, type, timestamp);
- the transactional outbox mechanism;
- publishing and consuming events with Avro serialization via Schema Registry;
- OpenTelemetry and structured logging setup (with `trace_id` on every line);
- trace context propagation through Kafka and RabbitMQ message headers;
- JWT verification via JWKS with key caching;
- helpers for idempotent handling, retries, and DLQs.

## What stays out

**Domain code.** Models, validation, and business rules belong to each service, even at the cost of duplication. Consumers describe other services' events locally, with only the fields they need (tolerant reader), instead of importing the publisher's classes.

## Versioning

- The library is versioned with git tags (for example, `common-v0.3.0`).
- Each service depends on it as a uv git dependency pinned to a tag and subdirectory, and upgrades when it chooses to.
- No path dependency: it would give every service the current version and break independence.
- Changes within a minor version must be backward compatible. Breaking changes require a new major version.

## Rust

`common` is a Python library. The Rust service implements JWT verification and OpenTelemetry setup itself.
