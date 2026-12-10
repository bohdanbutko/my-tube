# The `common` library

Lives in `libs/common`. Used by every Python service.

## What goes in

Only infrastructure code — stable and free of business logic:

- the event envelope (id, type, timestamp);
- pytest plugins with real infrastructure for the integration tests (`mytube_common.testing`, the extra `testing`);
- the transactional outbox mechanism (the table definition and the publisher process; each service migrates its own database, 0029);
- publishing and consuming events with Avro serialization via Schema Registry;
- OpenTelemetry and structured logging setup (with `trace_id` on every line);
- trace context propagation through Kafka and RabbitMQ message headers;
- JWT verification via JWKS with key caching;
- helpers every HTTP service had copied from another (`mytube_common.http`, 0.8.0): the check of the database for `/ready`, the FastAPI dependency that turns a token into a `Principal` (401 or 503), the 422 helpers, and the collector of events of a unit of work, and the fake `auth` of the tests (`mytube_common.testing.auth`). **Endpoints stay in the services** (`/health`, `/ready`, ...): an endpoint is the API of a service, and `common` holds utilities, helpers, and types only;
- retries and DLQs for consumers (idempotency is each consumer's own, by its data).

## What stays out

**Domain code.** Models, validation, and business rules belong to each service, even at the cost of duplication. Consumers describe other services' events locally, with only the fields they need (tolerant reader), instead of importing the publisher's classes.

## Versioning

- The library is versioned with git tags (for example, `common-v0.3.0`). The tag must equal `version` in `libs/common/pyproject.toml`; a release workflow checks it.
- The folder is `libs/common`, the distribution `mytube-common`, the import `mytube_common` (decision 0027).
- Each service depends on it as a uv git dependency pinned to a tag and subdirectory, and upgrades when it chooses to: change the tag, then `uv lock --upgrade-package mytube-common`. The lock records the commit, so a new tag changes nothing by itself.
- Building a service image needs `git` and a token (the repository is private): `gh auth token` locally, the workflow token in CI, passed as a BuildKit secret (decision 0028). The service Dockerfile is multi-stage, so `git` never reaches the final image.
- No path dependency: it would give every service the current version and break independence.
- Changes within a minor version must be backward compatible. Breaking changes require a new major version.

## Rust

`common` is a Python library. The Rust service implements JWT verification and OpenTelemetry setup itself.
