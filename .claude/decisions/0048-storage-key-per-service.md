# 0048. A storage key for each service, limited to its buckets

**Status:** accepted · **Date:** 2026-11-30

## Context

Every service used the root key of RustFS, so `video_streaming`, which only reads, could also delete, and a leaked key of any service opened every bucket (I-06). Loki and Tempo used it too.

## Options

- **Keep the root key.** Nothing to do, and nothing limited.
- **A key and a policy for each service, made by a task.** RustFS has the admin API of MinIO (`add-user`, `add-canned-policy`, `set-user-or-group-policy`) and enforces the policies of S3.
- **Temporary credentials (STS) from a broker.** Better against a leak, but a new component for a local project.

## Decision

The second option. `infra/storage/access.yml` says which user opens which buckets and how (`read`, `write` with the steps of a multipart upload, `all` for Loki and Tempo). `mise run storage-users` makes the users and the policies (after `storage-buckets`, in `stack:up` and `cluster:install`), and each call replaces what is there, so it can run again. `mise run storage-access-check` proves it: for every user and every bucket it tries to read, write, and delete, and a multipart upload, and fails when the result is not what the file says. Nobody deletes (the services keep no file they made; the buckets drop unfinished uploads by their own rule), so only Loki and Tempo have `all`.

The keys are variables of the root `.env` (`VIDEO_UPLOADING_STORAGE_*`, `VIDEO_PROCESSING_STORAGE_*`, `VIDEO_STREAMING_STORAGE_*`, `USER_STORAGE_*`, and the existing `LOKI_S3_*`, `TEMPO_S3_*`), read by Compose and by `cluster:secrets`. The root key (`RUSTFS_*`) is for the storage itself, the buckets, and the users. A user whose key equals the root key is skipped with a message, so an `.env` that still has the old values keeps working until it is changed.

## Consequences

- A leaked key of a service opens only its buckets; `video_streaming` cannot change what it serves.
- A new service or bucket is one more entry in `access.yml`, and the check covers it.
- The `.env` of a machine that ran the stack before needs the new variables (Compose says which ones are missing). Rotating a key is a new value in `.env` and `mise run storage-users`; the service is restarted.
- The probe cannot see a policy that is too narrow for a real flow (a missing action shows only when the service does it); the real flows are covered by the integration tests of the services, which run against RustFS with the root key. The actions of a multipart upload are in the probe.
