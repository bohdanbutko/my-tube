# 0002. Hybrid event-driven architecture with choreography

**Status:** accepted · **Date:** 2026-10-02

## Context

We need to choose how services interact: synchronously, through events, or a mix.

## Options

- Synchronous HTTP only — simple, but services are coupled at runtime.
- Everything through events — overkill: the client needs an immediate answer for login or the feed.
- Hybrid: HTTP where the client waits for an answer, events for side effects and long-running work.
- For processes: choreography (services react to events) or orchestration (a central coordinator).

## Decision

Hybrid. Processes use choreography, with no central coordinator.

## Consequences

- A publisher does not know its consumers. New consumers are added without changing the publisher.
- The overall process is not visible in code, so the topic table in `architecture/event-driven.md` is the only map and must be kept up to date.
- Event-driven does not mean event sourcing: most services store state in regular tables (see 0009).
