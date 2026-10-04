# 0019. TanStack Query and Zustand on the client; FastAPI for all HTTP services

**Status:** accepted · **Date:** 2026-10-02

## Context

The client needs a state management approach. Backend HTTP services need one framework. The client talks to the services directly: there is no API gateway for now.

## Options

- Client state: Redux Toolkit, Zustand only, TanStack Query for server state plus Zustand for client state.
- HTTP framework: FastAPI everywhere, or a different framework (Django REST Framework) in one service to try it.
- Entry point: an API gateway (nginx, Traefik) now, or direct client-to-service calls.

## Decision

- Server state (feed, video, profile, processing status) lives in TanStack Query. Client-only state (access token, player settings, UI) lives in Zustand, added when there is real client state.
- Every HTTP service uses FastAPI. DRF is rejected: Django's ORM and active-record models fit poorly with hexagonal architecture (0007), and it would add a second OpenAPI toolchain.
- No gateway for now. The client calls each service directly; each service allows the client's origin through CORS configured from environment variables. Base URLs come from the client's environment, so a gateway can be added later by pointing every URL at one address.

## Consequences

- The typed client generated from OpenAPI (E10-S1) is the only place that knows service addresses.
- CORS must be configured in every HTTP service (a candidate for `common`).
- Token refresh on 401 and the `Authorization` header live in the request layer, not in components.
- A gateway is a future story. If added, each service still verifies the JWT itself (0012), and `video_streaming` can stay outside it.
