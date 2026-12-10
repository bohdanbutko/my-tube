# 0013. An event-fed email directory in notification

**Status:** superseded by 0045 · **Date:** 2026-10-02

## Context

The `VideoReady` notification needs the author's email, which lives in `auth`.

## Options

- A. A local copy: `notification` subscribes to `identity-events` and keeps `user_id → email` (event-carried state transfer).
- B. A synchronous email lookup in `auth`.
- C. The email inside `VideoUploaded`, passed along the chain.

## Decision

Option A. When an email changes, `auth` publishes `UserEmailChanged`.

## Consequences

- `notification` is autonomous: notifications go out even when `auth` is down. No service-to-service authentication is needed.
- After an email change, emails may briefly go to the old address.
- Personal data is duplicated. If account deletion is added, an event will be needed to clean up the copy.
- Option C was rejected: the email spreads across topics and can go stale.
