# 0004. Transactional outbox and at-least-once delivery

**Status:** accepted · **Date:** 2026-10-02

## Context

A service writes data to its database and publishes an event to Kafka. If the service crashes between the two steps, the data is saved but the event is lost.

## Options

- Publishing directly after commit — loses events on a crash.
- Transactional outbox — the event is written to a table in the same transaction, and a separate process publishes it.

## Decision

Transactional outbox for every integration event. The mechanism lives in `common`.

## Consequences

- At-least-once guarantee: an event may arrive twice, so every handler is idempotent.
- Handlers that cannot process a message need retries and a DLQ.
- The unpublished outbox size is an important metric.
