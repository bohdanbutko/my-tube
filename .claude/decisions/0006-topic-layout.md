# 0006. Kafka topic layout

**Status:** accepted · **Date:** 2026-10-02

## Context

Kafka guarantees ordering only within a partition. A single video can go through "failed → reprocessed → ready", and consumers must see that sequence in the right order.

## Options

- One topic per event type — simple, but no ordering between `VideoFailed` and `VideoReady`.
- One topic per entity (`video-events`) — ordered, but two services write to it and ownership is unclear.
- One topic per event stream of a single publisher.

## Decision

A topic holds events that must stay ordered relative to each other, and has a single owner. The key is the entity id. Registry subjects follow TopicRecordNameStrategy. `PasswordResetRequested` has its own `password-resets` topic with short retention because it carries a secret token.

## Consequences

- Consumers skip event types they do not need.
- `identity-events` is kept long so services built later can replay the history.
- Ordering does not replace idempotency or state transition checks.
