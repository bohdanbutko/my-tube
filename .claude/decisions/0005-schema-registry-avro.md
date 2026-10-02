# 0005. Event contracts: Schema Registry, Avro, FULL_TRANSITIVE

**Status:** accepted · **Date:** 2026-10-02

## Context

The services are physically separated, and the only thing linking them is the event format. A breaking schema change at the publisher is discovered only when consumers fail.

## Options

- JSON Schema in a shared `contracts/` folder with CI checks — no extra infrastructure, but separate repositories would have no shared folder (see 0001).
- Schema Registry — the industry standard for Kafka; checks compatibility when a schema is registered.
- Compatibility mode: `BACKWARD` (the registry default), `FORWARD`, `FULL`, and their transitive variants.

## Decision

Confluent Schema Registry, Avro schemas, owned by the publisher. Mode `FULL_TRANSITIVE`: the publisher changes a schema before consumers update (forward compatibility needed), and replay requires new code to read old messages (backward compatibility needed), against all previous versions.

## Consequences

- Only adding and removing fields with default values is allowed.
- A breaking change means a new event type.
- `BACKWARD` was considered first, based on the mistaken belief that it forbids removing fields. It actually allows it, so `FULL_TRANSITIVE` was chosen.
- GCP's Managed Service for Apache Kafka supports the Schema Registry API, so the decision carries over to the cloud.
