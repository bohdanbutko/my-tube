# Architecture decisions

Short records of significant decisions: context, options, decision, consequences. They exist to remember _why_ things are the way they are and to avoid revisiting rejected options.

## How to maintain

The rules for keeping decisions (one per file, never rewritten, superseded by a new record) are in the author's personal `~/.claude/CLAUDE.md`. Here are the template, the index, and the file names: `NNNN-short-title.md`.

## Template

```
# NNNN. Title

**Status:** proposed | accepted | superseded by NNNN · **Date:** YYYY-MM-DD

## Context
## Options
## Decision
## Consequences
```

## Index

| #                                                      | Decision                                                                                              | Status                                 |
| ------------------------------------------------------ | ----------------------------------------------------------------------------------------------------- | -------------------------------------- |
| [0001](0001-monorepo-independent-services.md)          | Monorepo with services behaving as separate repositories                                              | accepted                               |
| [0002](0002-hybrid-event-driven-choreography.md)       | Hybrid event-driven architecture with choreography                                                    | accepted                               |
| [0003](0003-two-brokers.md)                            | Two brokers: Kafka for events, RabbitMQ for jobs                                                      | accepted                               |
| [0004](0004-transactional-outbox.md)                   | Transactional outbox and at-least-once delivery                                                       | accepted                               |
| [0005](0005-schema-registry-avro.md)                   | Event contracts: Schema Registry, Avro, FULL_TRANSITIVE                                               | accepted                               |
| [0006](0006-topic-layout.md)                           | Kafka topic layout                                                                                    | accepted                               |
| [0007](0007-hexagonal-architecture.md)                 | Hexagonal architecture in every Python service                                                        | accepted                               |
| [0008](0008-shared-library.md)                         | A shared library for infrastructure code only                                                         | accepted                               |
| [0009](0009-event-sourcing-video-only.md)              | Event sourcing only for the Video aggregate                                                           | accepted                               |
| [0010](0010-separate-auth-and-user.md)                 | Separate auth and user services                                                                       | accepted                               |
| [0011](0011-rust-for-streaming.md)                     | Rust for the streaming service                                                                        | accepted                               |
| [0012](0012-auth-and-access.md)                        | Asymmetric JWT and the video access model                                                             | accepted                               |
| [0013](0013-notification-email-directory.md)           | An event-fed email directory in notification                                                          | accepted                               |
| [0014](0014-observability-opentelemetry.md)            | Observability with OpenTelemetry                                                                      | accepted                               |
| [0015](0015-cloud-ready-kubernetes-gcp.md)             | Cloud-ready now, Kubernetes later, GCP as the target cloud                                            | accepted                               |
| [0016](0016-mise-and-uv.md)                            | mise for tools, uv for Python                                                                         | accepted                               |
| [0017](0017-repository-layout.md)                      | Repository layout: backend, frontend, libs, with src and tests per project                            | superseded by 0025                     |
| [0018](0018-ruff-and-ty-per-service.md)                | ruff and ty as per-service dev dependencies                                                           | accepted                               |
| [0019](0019-client-state-and-service-frameworks.md)    | TanStack Query and Zustand on the client; FastAPI for all HTTP services                               | accepted                               |
| [0020](0020-per-service-compose-and-postgres.md)       | Per-service Compose files and a Postgres per service                                                  | accepted                               |
| [0021](0021-conventional-commit-prefixes.md)           | Conventional commit prefixes                                                                          | accepted                               |
| [0022](0022-rustfs-instead-of-minio.md)                | RustFS instead of MinIO for local object storage                                                      | accepted                               |
| [0023](0023-scripts-as-mise-tasks.md)                  | Scripts are mise tasks                                                                                | accepted                               |
| [0024](0024-observability-stack-local.md)              | Local observability stack: separate Grafana components with data in RustFS                            | accepted                               |
| [0025](0025-clients-and-cross-service-tests-layout.md) | Layout: clients under frontend, cross-service tests under tests                                       | accepted                               |
| [0026](0026-merge-gate-by-agreement.md)                | The merge gate is an agreement while the repository is private                                        | accepted                               |
| [0027](0027-common-package-and-distribution.md)        | The common library: package name and how services get it                                              | accepted; credentials replaced by 0028 |
| [0028](0028-build-token-for-the-common-library.md)     | One build token for the private common library, locally and in CI                                     | accepted                               |
| [0029](0029-database-access-and-migrations.md)         | Database access and migrations: SQLAlchemy 2 async, psycopg 3, Alembic per service                    | accepted                               |
| [0030](0030-outbox-publisher.md)                       | The outbox publisher: polling, a separate container, one instance                                     | accepted                               |
| [0031](0031-expand-contract-for-schema-changes.md)     | Schema changes are made in expand/contract steps                                                      | accepted                               |
| [0032](0032-kafka-client-and-avro.md)                  | Kafka client and Avro: confluent-kafka                                                                | accepted                               |
| [0033](0033-observability-in-common.md)                | Observability in common: explicit OpenTelemetry setup, structlog to stdout                            | accepted                               |
| [0034](0034-auth-tokens.md)                            | Auth tokens: ES256 access JWT, opaque refresh token in an httpOnly cookie, the key from a file        | accepted                               |
| [0035](0035-web-client-stack.md)                       | The web client: Vite, React, TypeScript, oxlint, shadcn/ui                                            | accepted                               |
| [0036](0036-multipart-video-upload.md)                 | Video upload in parts: S3 multipart with presigned part URLs                                          | accepted                               |
| [0037](0037-job-retries-and-dead-letter-queue.md)      | Job retries: attempts in the database, a retry queue, a dead letter queue                             | accepted                               |
| [0038](0038-video-catalog-layers-and-cqrs.md)          | `video_catalog`: classic DDD layers and a read side apart from the write side                         | accepted                               |
| [0039](0039-video-streaming-service.md)                | `video_streaming`: one route for the files, the token on every request, the S3 SDK                    | accepted                               |
| [0040](0040-video-catalog-event-sourcing.md)           | `video_catalog`: the `Video` aggregate as events, with optimistic concurrency                         | accepted                               |
| [0041](0041-real-time-notifications-sse.md)            | Real-time notifications: SSE read with `fetch`, a token in the header, a table between processes      | accepted                               |
| [0042](0042-avatars-presigned-put.md)                  | Avatars: one presigned PUT with the length signed, a confirmation, files served by `video_streaming`  | accepted                               |
| [0043](0043-kubernetes-kind-and-helm.md)               | Kubernetes (P6): kind, Helm with one chart for our services, ready-made charts for the infrastructure | accepted                               |
| [0044](0044-attempt-limits-in-postgres.md)             | Limits on login, sign-up, and refresh: counters in the Postgres of `auth`, `429` with `Retry-After`   | accepted                               |
| [0045](0045-service-tokens.md)                         | Service tokens: a service asks `auth` for an email with a JWT that has a scope                        | accepted                               |
| [0046](0046-checks-run-locally.md)                     | Checks run locally while GitHub Actions is off (the free minutes are used up)                         | superseded                               |
| [0047](0047-notification-wake-by-listen-notify.md)     | The stream of notifications is woken by Postgres `LISTEN/NOTIFY`, and old entries are deleted         | accepted                               |
| [0048](0048-storage-key-per-service.md)                | A storage key for each service, limited to its buckets (RustFS users and policies)                    | accepted                               |
| [0049](0049-each-project-lists-its-own-tools.md)       | Each project lists its own tools in its `mise.toml`; the root has only what its tasks use              | accepted                               |
