# Backlog: YouTube clone learning project

Epics, stories, and the phase plan. Architecture and decisions live in `architecture/` and `decisions/`; scenarios live in `flows/`.

- Epics are grouped by service and by cross-cutting concern.
- Each story is tagged with its phase: **[P1]**…**[P7]**.
- Story format: what to build and the acceptance criterion.
- Domain logic is written with TDD; every story has tests at its level of the pyramid.

## Phase plan

1. **P1. Foundation:** Docker Compose, mise, the `common` library, Kafka + Schema Registry, the observability stack, `auth` built with TDD and the hexagonal structure.
2. **P2. Core:** upload → processing (Kafka + RabbitMQ) → streaming + a simple feed on regular tables. After this phase — a working mini-YouTube.
3. **P3. Event sourcing:** moving the `Video` aggregate in `video_catalog` to an event store and projections, compared with the P2 version.
4. **P4. Events and reliability:** notifications, processing status in the client, DLQs, end-to-end tracing, metrics.
5. **P5. Polish:** profiles, avatars, email and password change, password reset.
6. **P6. Kubernetes:** moving the finished application into a local cluster.
7. **P7. Hardening:** the gaps and risks found on the way, closed once every story above is done.

## Stories by phase

| Phase                      | Epics and stories                                       |
| -------------------------- | ------------------------------------------------------- |
| P1. Foundation             | E1, E2-S1…S5, E3-S1…S5, E10-S1…S2                       |
| P2. Core                   | E2-S6…S7, E4, E5-S1…S4, E6-S1…S3, E7-S1…S3, E10-S3…S5   |
| P3. Event sourcing         | E6-S6…S9                                                |
| P4. Events and reliability | E2-S8…S9, E5-S5, E6-S4, E7-S4, E8-S1…S4, E10-S6…S7, E11 |
| P5. Polish                 | E3-S6…S8, E6-S5, E8-S5…S6, E9, E10-S8…S9                |
| P6. Kubernetes             | E12                                                     |
| P7. Hardening              | E14                                                     |

---

## E1. Development platform

**Status:** done on 2026-10-14. `common` and its workflow come with E2-S1; the check of changed Avro schemas against `main` in CI is E14-S7 (done).

**E1-S1 [P1] Monorepo skeleton.** Folder structure from `architecture/overview.md`, a root `mise.toml` with Python, uv, Node, and Rust, a README with setup instructions.
Done when: on a clean machine, `mise install` installs every tool at the right version.

**E1-S2 [P1] Infrastructure in Docker Compose.** RustFS (S3), Kafka (KRaft), Schema Registry, and the Kafka REST Proxy for development. Postgres, RabbitMQ, and Mailpit are added together with the services that use them (decision 0020).
Done when: one command brings everything up and every container passes its health check.

**E1-S3 [P1] Observability stack.** OTel Collector, Loki, Tempo, Prometheus, and Grafana as separate containers in Docker Compose, with Loki and Tempo data in RustFS.
Done when: a test trace and log from a test application are visible in Grafana.

**E1-S4 [P1] Schema Registry configuration.** `FULL_TRANSITIVE` as the default compatibility mode.
Done when: registering an incompatible schema version is rejected by the registry.

**E1-S5 [P1] Kafka topics.** Creating the topics from `architecture/event-driven.md` with the right partition and retention settings (long for `identity-events`, short for `password-resets`) as a mise task.
Done when: the task is idempotent and rerunning it breaks nothing.

**E1-S6 [P1] Python service template.** src layout with the hexagonal structure (`src/<package>/domain`, `application`, `adapters/inbound`, `adapters/outbound`), `tests/unit` and `tests/integration`, its own `pyproject.toml` and `uv.lock`, ruff and ty as dev dependencies configured in `pyproject.toml`, a Dockerfile, env configuration, health and readiness endpoints, graceful shutdown, a dependency-rule linter, automatic venv activation through mise, and a service `CLAUDE.md` template (purpose, how to run and test, topics, local specifics).
Done when: an import from `adapters` into `domain` fails the linter check.

**E1-S7 [P1] Root mise tasks.** `stack:up`, `stack:down`, and `stack:reset` for the infrastructure; `test`, `check`, and `format` for one project or for all of them. A project defines these tasks in its own `mise.toml`, and the root tasks discover it, so a new service, the frontend, or a mobile client needs no change at the root.
Done when: the main developer actions run through `mise run`.

**E1-S8 [P1] CI on GitHub Actions.** A separate workflow for each service and for `common`, with path filters: tests, linters, dependency-rule check. Tools are installed with mise, as locally.
Done when: a PR with a failing test cannot be merged, and a change in one service does not trigger the others' CI. While the repository is private, "cannot be merged" is an agreement, not a mechanism (0026).

## E2. The `common` library

**E2-S1 [P1] Package and versioning.** A Python package in `libs/common`, releases via `common-vX.Y.Z` git tags, consumed by services as a uv git dependency pinned to a tag and subdirectory.
Done when: a service built from the template installs a specific version of `common`, and a new tag does not affect it until it is explicitly upgraded.
**Status:** done on 2026-10-14: `libs/common`, the release workflow, and the services pinned to a tag.

**E2-S2 [P1] Event envelope.** Id, type, creation time, and payload.
Done when: the envelope is built and parsed the same way in every service.
**Status:** done on 2026-10-15: `mytube_common.events`, used by `auth` since `common-v0.2.0`.

**E2-S3 [P1] Transactional outbox.** An outbox table, the event written in the same transaction as the data, a separate process publishing to Kafka.
Done when: an integration test shows the event is delivered after the service crashes between commit and publish.
**Status:** done on 2026-10-15: `mytube_common.outbox` (the table, `save_event`, `OutboxPublisher`, and the publisher process); used by `auth`.

**E2-S4 [P1] Publishing and consuming via Schema Registry.** A producer and consumer with Avro serialization and `TopicRecordNameStrategy`, skipping unneeded event types.
Done when: several event types in one topic are published and consumed correctly.
**Status:** done on 2026-10-15: `mytube_common.kafka`, used by `auth`.

**E2-S5 [P1] Basic observability.** OpenTelemetry setup, HTTP traces, structured logs to stdout with `trace_id` and `span_id`.
Done when: a request to a service appears in Grafana as a trace, and its logs can be found by `trace_id`.
**Status:** done on 2026-10-15. `setup_observability` is in `common` (released as `common-v0.2.0`) and wired into `auth`; the other services get the same call and variables when they start to do real work.

**E2-S6 [P2] JWT verification.** Fetching public keys from `auth`'s JWKS endpoint with caching, checking the signature and expiry.
Done when: a Python service accepts a valid token and rejects expired and forged ones without calling `auth` on every request.

**E2-S7 [P2] Idempotent handling.** A consumer helper that tracks already-processed event ids.
Done when: redelivering the same event does not change state.

**Status:** done differently, 2026-11-27: there is no shared helper in `common`; every consumer is idempotent by its own data, and each has a test of a redelivery (`.claude/test-audit-v1.md`).

**E2-S8 [P4] Retries and DLQ for Kafka consumers.** A few retries inside the handler, then sending to a DLQ topic with error details.
Done when: a poison message ends up in the DLQ and the consumer keeps processing the next ones.
**Status:** done on 2026-11-25: `RetryPolicy` of `common` 0.7.0 (retries, then `<topic>.dlq` with the error in the headers; an outage still stops the consumer); used by `video_catalog`, `notification`, and `video_processing`.

**E2-S9 [P4] Trace context propagation through brokers.** Passing the context in Kafka and RabbitMQ message headers.
Done when: publishing and handling an event appear in a single trace.
**Status:** done on 2026-11-25: `EventEnvelope.traceparent`, the column `traceparent` of the outbox, spans of the publisher and the consumer, and the header of the RabbitMQ job (`common` 0.7.0).

## E3. Identity: `auth`

**E3-S1 [P1] Sign-up.** Email and password, uniqueness check, hashing (argon2 or bcrypt), `UserRegistered` event through the outbox.
Done when: after sign-up the event appears in `identity-events`.
**Status:** done on 2026-10-15: sign-up over HTTP, the account and the event in one transaction, the Avro schema, and the `auth-outbox-publisher` container.

**E3-S2 [P1] Login.** Password check, issuing a short-lived access JWT with an asymmetric signature and a long-lived refresh token.
Done when: a wrong password and an unknown email return the same response.
**Status:** done on 2026-10-20: `POST /login` with an ES256 access token in the body and the refresh token in an httpOnly cookie (decision 0034). The JWKS endpoint (E3-S5) is next.

**E3-S3 [P1] Access token refresh.** Exchanging the refresh token for a new access token.
Done when: a revoked or expired refresh token is rejected.
**Status:** done on 2026-10-20: `POST /refresh`.

**E3-S4 [P1] Logout.** Revoking the refresh token.
Done when: after logout the refresh token no longer works.
**Status:** done on 2026-10-20: `POST /logout`.

**E3-S5 [P1] JWKS endpoint.** Publishing public keys so other services can verify JWTs.
Done when: a token issued by `auth` is verified by a third-party library using the JWKS keys.
**Status:** done on 2026-10-20: `GET /.well-known/jwks.json`; a test verifies an access token with the published keys using another library (joserfc) than the one that signs (PyJWT).

**E3-S6 [P5] Email and password change.** An email change publishes `UserEmailChanged` to `identity-events` through the outbox.
Done when: after a password change all refresh tokens are revoked, and after an email change the event appears in the topic.
**Status:** done on 2026-11-26: `POST /account/password` and `POST /account/email` (a wrong current password is 403, so the client does not take it for an expired token), `UserEmailChanged` through the outbox.

**E3-S7 [P5] Password reset request.** A single-use, short-lived token, only its hash is stored, `PasswordResetRequested` event in `password-resets`.
Done when: the response is the same for existing and unknown emails.
**Status:** done on 2026-11-26: `POST /password-reset`, 202 for every address; only the hash of the token is stored.

**E3-S8 [P5] Setting a new password with the token.**
Done when: the token cannot be reused or used after expiry, and all of the user's refresh tokens are revoked.
**Status:** done on 2026-11-26: `POST /password-reset/confirm`, the token is used by one atomic `UPDATE … RETURNING`.

## E4. Video upload: `video_uploading`

**E4-S1 [P2] Starting an upload.** Accepting the title, description, content type, and size, creating a `video_id` and a multipart upload in object storage (0036), signing the URLs of the parts on request, and telling which parts are already uploaded. Requires a valid JWT.
Done when: the client uploads a file in parts directly to object storage with the issued URLs, and an interrupted upload can be continued.

**E4-S2 [P2] Upload confirmation.** Listing the parts in storage, checking them against the declared size, completing the upload, `VideoUploaded` event through the outbox.
Done when: a confirmation without all the parts is rejected, and a repeated confirmation does not produce a second event.

## E5. Video processing: `video_processing`

**E5-S1 [P2] Consuming uploaded videos.** A `VideoUploaded` consumer enqueues a transcoding job in RabbitMQ.
Done when: redelivering `VideoUploaded` does not create a second job.

**E5-S2 [P2] Transcoding worker.** ffmpeg → HLS at several resolutions, results to object storage, ack after success, prefetch, graceful shutdown.
Done when: when a worker stops, the current job is either finished or returned to the queue, never lost.

**E5-S3 [P2] Preview.** Generating a preview during transcoding.
Done when: a ready video has a preview in storage.

**E5-S4 [P2] Processing result.** Publishing `VideoReady` or `VideoFailed` to `video-processing` through the outbox.
Done when: a corrupt file results in `VideoFailed`, not a hang.

**E5-S5 [P4] Job retries and DLQ.** Delayed retries and a DLQ through a RabbitMQ dead letter exchange.
Done when: a job that fails the configured number of times ends up in the DLQ, and the video gets `VideoFailed`.

## E6. Catalog: `video_catalog`

**E6-S1 [P2] Videos on regular tables.** Creating a record on `VideoUploaded`, updating the status on `VideoReady` and `VideoFailed`.
Done when: the video status matches the latest processing event.

**E6-S2 [P2] Feed.** A list of ready videos, newest first, paginated.
Done when: unprocessed and failed videos do not appear in the feed.

**E6-S3 [P2] Video page.** Metadata and player data.
Done when: given a `video_id`, the client gets everything needed to display and play the video.

**E6-S4 [P4] My videos.** The author's videos with processing status.
Done when: authors see their own videos in any status.
**Status:** done on 2026-11-25: `GET /me/videos` (decision of the layers 0038).

**E6-S5 [P5] Metadata editing.** The author changes the title and description.
Done when: only the author can edit.
**Status:** done on 2026-11-26: `PUT /videos/{video_id}/details` and the event `DetailsChanged`.

**E6-S6 [P3] Event-sourced `Video` aggregate.** Domain events, an append-only event store in Postgres, state rebuilt from the store, transition invariants. Tests in the given / when / then form.
Done when: invalid transitions (for example, a ready video becoming "uploaded" again) are rejected by the aggregate.

**E6-S7 [P3] Projections.** The feed and video page are built from the event store, and projections can be rebuilt from scratch.
Done when: after the projection tables are dropped, a rebuild restores the same data.

**E6-S8 [P3] Switch-over and comparison.** The catalog API runs on top of the event-sourced version. Conclusions from comparing it with the P2 version are written down.
Done when: the catalog's external behavior has not changed.

**E6-S9 [P3] Domain event evolution.** Exercise: change a domain event's structure and add upcasting for old stored records. Snapshots are optional.
Done when: the aggregate is rebuilt from a store containing a mix of old and new event versions.

## E7. Streaming: `video_streaming` (Rust)

**E7-S1 [P2] Rust service skeleton.** HTTP server, env configuration, health and readiness, graceful shutdown, Dockerfile, Rust in the service's `mise.toml`.
Done when: the service runs in Docker Compose alongside the others.

**E7-S2 [P2] JWT verification.** Keys from `auth`'s JWKS endpoint with caching, signature and expiry checks.
Done when: a request without a token or with an invalid token gets 401.

**E7-S3 [P2] Serving HLS.** Manifests and segments from object storage.
Done when: the video plays in hls.js with resolution switching.

**E7-S4 [P4] Observability.** Traces and logs through `tracing` with an OpenTelemetry exporter.
Done when: streaming requests appear in Grafana alongside traces from the Python services.
**Status:** done on 2026-11-25: spans over OTLP and JSON logs with the ids of the trace (`rules/observability.md`).

## E8. Notifications: `notification`

**E8-S1 [P4] Email directory.** A `UserRegistered` consumer fills a local `user_id → email` table. On first start the service replays `identity-events` from the beginning.
Done when: the directory contains the emails of all users who registered before the service existed.

**Replaced by E14-S2 (0045):** the service keeps no directory and asks `auth` for an address when it sends an email.
**Status:** done on 2026-11-25: the directory in the Postgres of `notification`, filled from `identity-events` read from the start.

**E8-S2 [P4] Video-ready email.** On `VideoReady`, an email to the author (to Mailpit), using the directory.
Done when: redelivering `VideoReady` does not send a second email, and `auth` being down does not prevent sending. (Since E14-S2 the second half is no longer true: with `auth` down the email waits and is sent when the event is delivered again.)
**Status:** done on 2026-11-25: the email goes to Mailpit; each result is told once (`rules/emails.md`).

**E8-S3 [P4] Processing failure notification.** On `VideoFailed`.
Done when: the author receives an email with a clear explanation.
**Status:** done on 2026-11-25: the email has the reason of the failure in words.

**E8-S4 [P4] Real-time notifications.** Delivery to the browser over WebSocket or SSE (choose during implementation), with JWT verification.
Done when: an open client tab receives the video-ready notification without a reload.
**Status:** done on 2026-11-25: server-sent events, `GET /notifications/stream` (decision 0041).

**E8-S5 [P5] Directory updates.** A `UserEmailChanged` consumer.
Done when: after an email change, the next notification goes to the new address.
**Status:** done on 2026-11-26: `UserEmailChanged` updates the directory and delivers the videos that waited for an address. (Replaced by E14-S2: the service keeps no directory.)

**E8-S6 [P5] Password reset email.** On `PasswordResetRequested`.
Done when: the link in the Mailpit email leads to setting a new password.
**Status:** done on 2026-11-26: topic `password-resets` (kept 1 hour), the email is sent once for each event.

## E9. Profiles: `user`

**E9-S1 [P5] Creating profiles.** A `UserRegistered` consumer. The service is built after `auth`, so on first start it replays `identity-events` from the beginning.
Done when: profiles exist for all users who registered before the service existed.
**Status:** done on 2026-11-26: the container `user-consumer` reads `identity-events` from its first event.

**E9-S2 [P5] Viewing and editing the profile.**
Done when: users can edit only their own profile.
**Status:** done on 2026-11-26: `GET /profiles/{user_id}` is public, `PUT /profile` changes the profile of the access token.

**E9-S3 [P5] Avatar.** Upload via a presigned URL, using the same pattern as video upload.
Done when: the avatar is shown in the client.
**Status:** done on 2026-11-26: `POST /profile/avatar` gives a presigned PUT with the length and the kind signed, `POST /profile/avatar/confirm` sets it (decision 0042).

## E10. Client: `frontend`

**E10-S1 [P1] Client skeleton.** React + TypeScript with `src/` and `tests/`, Node in `mise.toml`, a typed API client generated from the services' OpenAPI specs, TanStack Query for server state, Zustand for client state (added when there is real client state). Each service's base URL comes from the client's environment variables.
Done when: after regeneration, a change in a service API is caught by the TypeScript compiler.
**Status:** done on 2026-10-21: the skeleton, `auth` writing `openapi.json`, the generated types and the typed client of `auth`; checked by renaming a field of a response, regenerating, and reading the compiler errors.

**E10-S2 [P1] Sign-up, login, logout.** Token storage and automatic access token refresh.
Done when: access token expiry is invisible to the user.

**E10-S3 [P2] Video upload.** A form with title and description, upload in parts (0036) with common progress, parallel parts, a retry of a failed part, and a continuation after a reload.
Done when: after upload, the video goes into processing, and an upload interrupted in the middle is continued from the parts that are already there.

**E10-S4 [P2] Feed and video page.**
Done when: ready videos are shown with previews.

**E10-S5 [P2] Player.** hls.js sending the JWT with every request via `xhrSetup`.
Done when: the video plays and the resolution switches when network speed changes.

**E10-S6 [P4] My videos and processing status.**
Done when: the status updates without a page reload.
**Status:** done on 2026-11-25: `/my-videos`, asked again while a video is processing (idea I-44 for a push).

**E10-S7 [P4] Real-time notifications.**
Done when: the video-ready notification appears in the UI.
**Status:** done on 2026-11-25: a toast over the stream of `notification` (0041).

**E10-S8 [P5] Profile and avatar.**
**Status:** done on 2026-11-26: the name, the bio, and the picture on the account page, the picture in the header, the name of the author on the page of a video; no page of a user yet (idea in `improvements.md`).

**E10-S9 [P5] Password reset.** Requesting a reset and setting a new password from the link.
**Status:** done on 2026-11-26: `/forgot-password` and `/reset-password`, open to everyone.

## E11. Reliability and observability

**E11-S1 [P4] End-to-end tracing.** A video's path from upload to notification in a single trace.
Done when: Grafana shows the trace upload → `VideoUploaded` → transcoding job → `VideoReady` → catalog → notification.
**Status:** done on 2026-11-25: `tests/e2e/specs/trace.spec.ts` finds one trace through seven services.

**E11-S2 [P4] Metrics.** HTTP RED metrics, Kafka consumer lag, RabbitMQ queue depth, DLQ sizes, transcoding duration, unpublished outbox size.
Done when: all metrics are available in Prometheus.
**Status:** done on 2026-11-25: the requests, the events, the outbox backlog, and the time of a job from the services; the lag, the queues, and the dead letters from `kafka-exporter` and RabbitMQ.

**E11-S3 [P4] Grafana dashboard.** An overview of system health on one screen.
Done when: the dashboard shows where a video is stuck.
**Status:** done on 2026-11-25: the dashboard `my-tube: overview` (`infra/grafana/dashboards`).

**E11-S4 [P4] Resilience checks.** Scenarios: a service stopping mid-processing, Kafka unavailable, event redelivery.
Done when: after recovery, every video reaches a final status with no losses and no duplicates.
**Status:** done on 2026-11-25: `mise run resilience` (a worker down, Kafka down, events delivered again).

**E11-S5 [P4] Contract tests.** Schema compatibility checks through the Schema Registry API in CI.
Done when: a breaking schema change fails the build.
**Status:** done on 2026-11-25: the `smoke` job registers the schemas of `main`, then those of the branch.

**E11-S6 [P4] E2E test.** Sign-up → upload → processing → watching, as a separate project in `tests/e2e/`.
Done when: the test passes against a running Docker Compose stack.
**Status:** done on 2026-11-25: `tests/e2e/specs/feed.spec.ts` goes from the sign-up to the playing of the video.

## E12. Kubernetes

**E12-S1 [P6] Local cluster.** Choosing between kind, k3d, and minikube, a mise task to create the cluster.
**Status:** done on 2026-11-26: kind with one node (decision 0043), `mise run cluster:up` (idempotent) and `cluster:down`; `kind`, `kubectl`, and `helm` pinned in `mise.toml`.

**E12-S2 [P6] Service manifests or Helm charts.**
Done when: every service deploys to the cluster with one command.
**Status:** done on 2026-11-26: the chart and the tasks (`mise run check deploy` in CI); the 7 services deploy with `cluster:deploy`, the migrations first, and run in the cluster (the e2e scenarios pass against it, see E12-S3).

**E12-S3 [P6] Infrastructure in the cluster.** Postgres, RustFS, Kafka, Schema Registry, RabbitMQ, the observability stack.
**Status:** done on 2026-11-26: Postgres (CloudNativePG), Kafka (Strimzi), the registry, RabbitMQ, the storage, the mail server, and the observability stack (the collector, Tempo, Loki, Prometheus, Grafana, the Kafka exporter); `mise run cluster:install` does everything in order on an empty cluster, and all 7 e2e scenarios pass against it, the trace across 7 services in Tempo included.

**E12-S4 [P6] Configuration and secrets.** ConfigMaps and Secrets instead of `.env` files.
**Status:** done on 2026-11-26: the configuration of every workload is a ConfigMap, the passwords and keys are Secrets made by `cluster:secrets` from the `.env` (nothing of them is in a file of the repository, and `deploy/tools/check.sh` fails when a password is written in a manifest).

**E12-S5 [P6] Probes.** Liveness and readiness based on health endpoints.
Done when: a pod with an unready service receives no traffic.
**Status:** done on 2026-11-26: the HTTP workloads are alive on `/health` and take traffic on `/ready` (`mise run check deploy` fails without them); `mise run cluster:test probes.sh` stops Postgres and sees that `auth` gets no traffic, is not restarted for it, and takes traffic again when the database is back. The workloads without HTTP (consumers, workers, publishers) have no probe yet (E14-S4).

**E12-S6 [P6] Scaling transcoding workers.**
Done when: several workers process the queue in parallel, and stopping a pod does not lose a job.
**Status:** done on 2026-11-26: the worker runs as 2 pods (`replicas` in `deploy/services/video-processing.yaml`); `mise run cluster:test workers.py` uploads 4 videos of 90 seconds, sees 2 jobs in the hands of workers at the same moment, stops a busy worker pod, and expects all 4 videos to be ready.

**E12-S7 [P6] ACL for `password-resets`.** Topic access only for `auth` (write) and `notification` (read).
**Status:** done on 2026-11-26 (SCRAM users with ACLs for every process, `mise run cluster:test acl.py`, all 7 e2e scenarios pass against the authenticated Kafka). It needs `common` 0.10.0 (the login of the clients from the environment); the services use it.

## E13. Experiments (optional)

**E13-S1 Kafka share groups instead of RabbitMQ.** Replacing the job queue outbound adapter in `video_processing`, once the Python client leaves Preview.

**E13-S2 Anonymous viewing.** Streaming and the feed without login.

## E14. Hardening (after everything above)

Gaps and risks found while building `auth` (E3). They are deliberately left to the end: none of them blocks the product, and the work above comes first.

**E14-S1 [P7] Audience of the access token.** An `aud` claim in the access tokens, checked by the services that verify them (E2-S6), so that a token is meant for the services of this application only.
Done when: a token with another audience is rejected.

**Status:** done on 2026-11-27: `auth` issues `aud` (`AUTH_JWT_AUDIENCE`, default `mytube`); `JwtVerifier` of `common` 0.11.0 and `video_streaming` require it, and the four services that verify tokens read `<SERVICE>_JWT_AUDIENCE`.

**E14-S2 [P7] Personal data in `identity-events`.** The email is in `UserRegistered`, and the topic keeps its messages without a limit, which conflicts with deleting a user's data. Decide and implement: events without the email (the consumers ask `auth`), or compaction with tombstones, or another way.
Done when: a deleted user's email is no longer readable from the topic.

**Status:** done on 2026-11-27 (decision 0045): `auth` gives services a service token (`POST /service-token`, clients in `AUTH_SERVICE_CLIENTS`) and an email lookup for it (`GET /accounts/{id}/email`, scope `email:read`); `common` 0.12.0 has `AuthClient`; `notification` asks `auth` when it sends an email and keeps no addresses (the table `emails` is gone); the field `email` was removed from `UserRegistered` and `UserEmailChanged` in two steps (a default, then the removal). The messages that were in `identity-events` before keep their addresses until the topic is emptied (written in 0045). `PasswordResetRequested` still carries the address (I-52).

**E14-S3 [P7] Limits on login, sign-up, and refresh.** A limit on the attempts per address and per account (and a pause or lockout after repeated failures).
Done when: many failed logins in a row are answered with a refusal that does not depend on the password.
**Status:** done on 2026-11-26 (decision 0044): `AttemptLimiter` counts attempts in the table `attempt_counters` of the `auth` database; `LimitedLogin` locks an email (5 wrong passwords) and an address (30) for 15 minutes, `LimitedRegisterAccount` limits sign-ups per address, `LimitedRefresh` limits refreshes with a bad token per address; the refusal is `429` with `Retry-After`, and a locked email is refused before the password is checked.

**E14-S4 [P7] Health and backlog of the outbox publisher.** A liveness signal for the `<service>-outbox-publisher` process and the metric "size of the unpublished outbox" (promised in `architecture/observability.md`); an alert when it grows.
Done when: a stuck publisher is visible in Grafana.

**Status:** done on 2026-11-27: `common` 0.11.0 measures the age of the oldest event and the time since the last round and touches a heartbeat file; two alert rules in `infra/prometheus/alerts.yml`, two panels in the dashboard, and a liveness probe (`heartbeatFile`) of the publisher pods in the chart (`deploy/tools/check.sh` requires it).

**E14-S5 [P7] Password check outside the transaction.** `Login` keeps a database connection while Argon2 verifies the password.
Done when: the connection is released before the slow check and the tests still pass.
**Status:** done on 2026-11-26: `Login` reads the account in one short unit of work, checks the password with none open, and stores the refresh token in a second one (a unit test counts the open units during the check).

**E14-S6 [P7] Rotation of the refresh token.** A new refresh token on every refresh, the old one revoked, and a reuse of a revoked token treated as theft (all the tokens of the account revoked).
Done when: reusing an old refresh token revokes the whole session.
**Status:** done on 2026-11-26: `RefreshAccessToken` rotates the token (the old one is revoked, a new cookie is set) and a revoked token that comes back revokes every token of the account; the row is read `FOR UPDATE`, so two refreshes with one token at the same moment cannot both win. Cost: two tabs that refresh at the same moment with the same cookie look like a theft (I-50).

**E14-S7 [P7] Compatibility of changed schemas checked in CI.** A fresh registry in CI knows no earlier versions, so the schemas of `main` are registered first, then those of the pull request; an incompatible change fails the build.
Done when: a pull request that breaks a schema fails CI.
**Status:** done on 2026-11-26: the job `smoke` of `infra.yml` registers the schemas of the base of the pull request first, then those of the branch. Checked with a throwaway pull request (#148, closed, not merged) that added a required field without a default to `UserRegistered`: the job failed with `READER_FIELD_MISSING_DEFAULT_VALUE`.
