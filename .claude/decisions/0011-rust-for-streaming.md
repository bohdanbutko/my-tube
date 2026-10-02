# 0011. Rust for the streaming service

**Status:** accepted · **Date:** 2026-10-02

## Context

We want to use Rust, but where it actually fits rather than as a box to tick.

## Options

- Streaming — lots of bytes, range requests, long connections, little logic.
- Transcoding — ffmpeg does the real work; Rust would just be a wrapper.
- CRUD services — Rust brings no benefit; Python is faster to write.

## Decision

Rust for `video_streaming`.

## Consequences

- A narrow, self-contained task for learning Rust.
- `common` is not available; the service implements JWT verification and OpenTelemetry itself.
- In real systems a CDN usually serves segments, and the service issues signed URLs. After a move to the cloud the service's role may shift.
