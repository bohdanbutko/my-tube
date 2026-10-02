---
paths:
  - "backend/video_streaming/**"
---

# video_streaming (Rust)

- `common` is not available here: JWT verification and OpenTelemetry setup are implemented in the service.
- The JWT is verified on every manifest and segment request. Public keys come from `auth`'s JWKS endpoint and are cached.
- There are no per-video permissions — every video is public; only a valid token is required.
- The service follows the cloud-ready principles: env configuration, health and readiness, graceful shutdown, logs to stdout.
- Traces and logs go through the `tracing` crate with an OpenTelemetry exporter.
- Tests use `cargo test`.

More: `.claude/flows/video-streaming.md`, `.claude/architecture/security.md`.
