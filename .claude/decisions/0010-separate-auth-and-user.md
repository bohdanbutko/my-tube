# 0010. Separate auth and user services

**Status:** accepted · **Date:** 2026-10-02

## Context

Credentials and the user profile can live in one service or in two.

## Options

- One service — less infrastructure.
- Two services.

## Decision

Two services: `auth` (credentials, tokens) and `user` (profile, avatar).

## Consequences

- Different load: authentication happens far more often than profile edits.
- Credential isolation: a vulnerability in profiles does not expose password hashes.
- Different pace of change: `auth` changes rarely and carefully, while the profile accumulates features.
- The profile is created asynchronously on `UserRegistered`.
