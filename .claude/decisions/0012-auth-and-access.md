# 0012. Asymmetric JWT and the video access model

**Status:** accepted · **Date:** 2026-10-02

## Context

Services must verify users without calling `auth` on every request. We also need to decide who can watch videos.

## Options

- Symmetric signing — a shared secret in every service.
- Asymmetric signing — `auth` signs with a private key, everyone else verifies with the public key.
- Video access: a permission model (private, unlisted), all videos public behind login, anonymous viewing.

## Decision

Asymmetric signing, public keys via JWKS with caching. Every video is public, no permission model. Only signed-in users can watch: the streaming service verifies the JWT signature.

## Consequences

- Only `auth` holds the signing secret.
- The Rust service gets a learning task — JWT verification.
- The player sends the JWT with every segment request (`xhrSetup` in hls.js).
- Anonymous viewing is a possible later experiment (E13-S2).
