# video-streaming

Streaming service (Rust, epic E7): checks the access token and serves the files of the player (manifests, segments, previews) from the object storage. Principles are in `.claude/` (`rules/video-streaming.md`, decisions 0011 and 0039, `flows/video-streaming.md`); this file holds only what is specific to `video-streaming`.

## Status

E7 is done: the skeleton (S1), the verification of the token against the keys of `auth` (S2), and the serving of the files from the storage (S3): `GET /files/{bucket}/{key}`, with `Range` and `ETag`, for a valid token only (0039). `/ready` is 503 while the storage is down. Traces and logs through OpenTelemetry (E7-S4) are done too: a request is a span in Tempo, in the trace of its caller when it sends `traceparent`, and the logs are JSON lines like those of the Python services, with the ids of the trace.

## Run and test

From `backend/video_streaming` (mise installs Rust):

```sh
cargo run                      # http://127.0.0.1:8000, or VIDEO_STREAMING_BIND_ADDRESS from .env
mise run test                  # cargo test: the unit tests in the modules, the integration tests in tests/
mise run check                 # cargo fmt --check and clippy with warnings as errors: what CI runs, changes nothing
mise run format                # cargo fmt
```

The same tasks run from the repository root: `mise run test video_streaming`, `mise run check`, `mise run format`.

Docker: `docker compose -f compose.yml up -d --build --wait` here, or the whole stack from the root. The service listens on host port 8006. The image has no curl: its healthcheck is `video_streaming healthcheck` (the program asks its own `/health`).

## Details

They live in `.claude/rules/` and load by themselves when you open the files they describe:

| Rule                      | About                                                                       |
| ------------------------- | --------------------------------------------------------------------------- |
| `rules/authentication.md` | the keys of auth, the rules of the token, the 401 and the 503               |
| `rules/files.md`          | the route of the files, the paths that are served, the headers, the storage |
| `rules/observability.md`  | the spans of the requests, the JSON logs, the export over OTLP              |
| `rules/configuration.md`  | the variables, the ports, the settings                                      |

## Local specifics

- The crate is a library (`src/lib.rs`: `app`, `authentication`, `files`, `jwks`, `object_path`, `settings`, `storage`, `token`) and a program (`src/main.rs`: logging, the settings, the server, the stop). The router is built by `app::router(&Settings, verifier)`, so the tests call it without a network (a stand-in of `auth` runs on a free port of the machine); the tests of the files start a real RustFS in a container, so Docker must run.
- Unit tests that need private items stay inline in the modules (`#[cfg(test)]`); the tests of the HTTP behaviour are in `tests/`.
- The version of Rust is in `rust-toolchain.toml` only (with `rustfmt` and `clippy`); `mise.toml` asks mise to read it, and the `FROM rust:` of the `Dockerfile` must be the same (CI checks it). `Cargo.lock` is committed.
- `libs/common` is Python and is not available here: whatever the service needs of it (the verification of the token) is written again.
