# 0039. `video_streaming`: how the Rust service serves the files of the player

**Status:** accepted · **Date:** 2026-10-30

## Context

The catalog gives the client the `bucket` and the keys of the manifest, the renditions, and the preview of a video, but the bucket of the processed files is private and has no CORS rule: a browser cannot read it. Only a signed-in user may watch (`architecture/security.md`), so the files must go through a service that checks the access token. Decision 0011 chose Rust for it; this record chooses how it is built. `libs/common` is Python and cannot be used (`rules/video-streaming.md`).

## Options

- A public bucket: simple, but anyone with a link watches, and the rule "only signed-in users" is gone.
- Presigned URLs for each file, issued by the catalog: the token is checked once, but the player must ask for a new URL for every segment, and the catalog (Python) is on the path of every play.
- A Rust service that checks the token on every request and streams the object from the storage. The job the plan gave it.
- The S3 client: the official `aws-sdk-s3`, or signing requests by hand (SigV4) over `reqwest`. The SDK is heavy to compile but is the reference implementation, with ranges, streaming bodies, and error types ready; the hand-made one is short but is one more piece of security code to own.
- Routes: one for every file, or separate ones for manifests, segments, and previews.
- The preview: with a token like the video, or without one. A picture in `<img>` cannot send the `Authorization` header, so the client loads it with `fetch` and shows the blob if the token is required.

## Decision

- **One route** `GET /files/{bucket}/{key...}` for every file, with `Authorization: Bearer`. The client builds the path from the `bucket` and the keys that the catalog gives. The token is required for **every** file, the preview included; the client loads a preview with `fetch`.
- **The bucket is checked.** Only the buckets in the settings (`processed-videos`) are served; a key with `..`, an empty part, or a leading slash, and any other bucket, is a 404. `raw-videos` can never be read through this service.
- **JWT:** ES256 only (the algorithm is fixed, never read from the token), `exp`, `iss`, and `sub` required; the keys come from the JWKS of `auth`, cached by `kid` for 300 seconds, fetched again for an unknown `kid` at most every 30 seconds, and the known keys stay in use while `auth` is down. The same rules as `mytube_common.auth`, written again in Rust. No token or a bad one is a 401 with `WWW-Authenticate: Bearer`; keys that cannot be had at all are a 503.
- **The files:** the storage is read with `aws-sdk-s3` and the body is streamed, never loaded whole. `Content-Type` and `ETag` come from the storage; `Range` is honoured (206); `If-None-Match` gives a 304. Manifests are cacheable for a short time, segments and previews are `immutable` (their keys have the id of the video and never change).
- **CORS** for the origins in the settings, with the headers `Authorization` and `Range`.
- **Stack:** `axum` on `tokio`, `tower-http`, `jsonwebtoken`, `reqwest`, `serde`, and `tracing` (JSON logs to stdout). Configuration only from environment variables with the prefix `VIDEO_STREAMING_`; `/health`, `/ready` (the storage answers), graceful shutdown. Tests with `cargo test`; the integration tests use a real RustFS container and a fake JWKS server.
- **Built in three pull requests:** the skeleton (this record, a service that runs in Compose and in CI), the verification of the token, and the serving of the files.

## Consequences

- The player needs only the token it already has; the catalog is not on the path of a play, and the storage stays private.
- The rules of the token are written twice (Python in `common`, Rust here). The risk is that they drift apart; each side has tests for the same rules.
- Every segment is one authorized request through this service, so its speed bounds the speed of watching. That is the narrow, performance-sensitive task 0011 gave to Rust.
- A preview in the feed is a `fetch` with the token, not an `<img src>`; the client keeps the picture as a blob.
