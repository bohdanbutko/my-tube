# 0030. The outbox publisher

**Status:** accepted · **Date:** 2026-10-15

## Context

A service must save data and publish an integration event as one atomic step, but a database and Kafka have no common transaction. The event is therefore written to an `outbox` table in the same transaction as the data, and something has to publish it (E2-S3, `event-driven.md`).

## Options

How the rows get to Kafka:

- Polling: a process reads the unpublished rows at an interval.
- Change data capture (Debezium): reads the Postgres log and publishes the changes of the `outbox` table.
- Polling plus `LISTEN/NOTIFY` to wake the process after a commit.

Where the publisher runs:

- Inside the API process as a background task.
- As a separate process (container) from the same image.

## Decision

- **Polling** with an interval. CDC is a heavy extra component (Kafka Connect, replication setup); it can replace polling later with a new record.
- The **outbox publisher** is a separate container of each service that publishes events, built from the service's image. An API crash does not stop it, and the two scale independently.
- **One publisher instance per service.** The rows are read with `FOR UPDATE SKIP LOCKED` in order of `seq`, so a second instance would not take the same rows, but the order of events of one entity is guaranteed only with one instance.
- A batch is published in one transaction: the rows are marked published only after the broker accepted them. On the first failure the batch stops, so the order is kept and nothing after the failed row is published.
- Delivery is **at-least-once**: a crash between publishing and marking publishes the row again. Consumers are idempotent and deduplicate by the event `id`.
- The publisher talks to an `EventBroker` interface (`publish(topic, envelope)`); the Kafka implementation with Avro comes in E2-S4. The payload stays JSON in the table; the Schema Registry is never called inside a database transaction.

## Consequences

- One more container per publishing service (`<service>-outbox-publisher`).
- A failing ("poison") event blocks the events after it until it passes. Attempt counters and the move to a DLQ come in E2-S8.
- Delay between a commit and publishing is up to the polling interval.
- The `outbox` table grows; cleaning of old published rows is to be added.
- Running several publishers needs ordering per key (advisory locks or sharding by key); not needed now.
