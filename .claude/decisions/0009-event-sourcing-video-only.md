# 0009. Event sourcing only for the Video aggregate

**Status:** accepted · **Date:** 2026-10-02

## Context

Event sourcing is a valuable concept to learn, but expensive: event evolution, projections, harder queries.

## Options

- Not using it.
- Using it in every service.
- Using it in one place with a natural sequence of events.

## Decision

Event sourcing and CQRS only for the `Video` aggregate in `video_catalog`. The event store is a Postgres table. The catalog is first built on regular tables (P2), then moved to event sourcing (P3) to compare the approaches.

## Consequences

- Event sourcing is learned in isolation without complicating other services.
- Upcasting and possibly snapshots must be handled.
- Catalog domain events are not integration events.
