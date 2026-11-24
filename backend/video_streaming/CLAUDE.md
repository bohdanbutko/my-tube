# video-streaming

Streaming service (Rust, epic E7): checks the access token and serves the files of the player (manifests, segments, previews) from the object storage. Principles are in `.claude/` (`rules/video-streaming.md`, decisions 0011 and 0039, `flows/video-streaming.md`); this file holds only what is specific to `video-streaming`.

## Status

E7-S1 is done: the skeleton (settings from the environment, `/health`, `/ready`, CORS, a graceful stop, the container and its CI). The verification of the token (E7-S2) and the serving of the files (E7-S3) come next, as separate pull requests (0039). Until then the service has no route for files and `/ready` does not look at the storage.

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

| Rule                     | About                                  |
| ------------------------ | -------------------------------------- |
| `rules/configuration.md` | the variables, the ports, the settings |

## Local specifics

- The crate is a library (`src/lib.rs`: `app`, `settings`) and a program (`src/main.rs`: logging, the settings, the server, the stop). The router is built by `app::router(&Settings)`, so the tests call it without a network.
- Unit tests that need private items stay inline in the modules (`#[cfg(test)]`); the tests of the HTTP behaviour are in `tests/`.
- The versions of Rust are the same in `mise.toml`, `rust-toolchain.toml`, and the `FROM rust:` of the `Dockerfile` (CI checks it). `Cargo.lock` is committed.
- `libs/common` is Python and is not available here: whatever the service needs of it (the verification of the token) is written again.
