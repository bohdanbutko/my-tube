# 0022. RustFS instead of MinIO for local object storage

**Status:** accepted · **Date:** 2026-10-11

## Context

The architecture used MinIO as the local S3-compatible object storage (raw uploads, HLS renditions, previews, avatars). As of 2026-10-11 the `minio/minio` repository is archived (last release `RELEASE.2025-10-15T17-29-55Z`) and the `latest` image tags on Docker Hub and Quay can no longer be pulled. Building on it would mean running unmaintained software.

Services reach the storage only through an S3-compatible outbound adapter (see `cloud-ready.md`), so the product can be replaced without touching the core.

## Options

- Keep MinIO from an old pinned image or build it from source: unmaintained, no security fixes.
- RustFS: Apache-2.0, `1.0.0` released 2026-09-16, multi-arch image (amd64 and arm64). Its compatibility matrix lists multipart upload, presigned GET and PUT URLs, and CORS as supported.
- Other S3-compatible stores (SeaweedFS, Garage): possible, not evaluated in depth.

## Decision

RustFS for local development, with an exact image version pinned in Compose. The requirements for any replacement stay the same: the S3 API, presigned URLs, multipart upload, and CORS for direct browser uploads. In GCP the target is still Cloud Storage (see 0015).

## Consequences

- The project is young (1.0 about a month old): versions are upgraded deliberately, and a problem can be answered with another S3-compatible store by changing configuration.
- Presigned URLs are signed for a specific host, so services must sign with the public endpoint the browser uses, not the Docker-internal name.
- The container runs as UID/GID 10001; a named volume needs its ownership set before first start.
- Mentions of MinIO in `architecture/`, `backlog.md`, `flows/`, and `rules/` are replaced with "object storage" or "RustFS". Records 0007, 0015, and 0020 keep their original wording as history.
