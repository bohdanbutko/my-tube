# 0032. Kafka client and Avro: confluent-kafka

**Status:** accepted · **Date:** 2026-10-15

## Context

The outbox publisher needs a Kafka implementation of `EventBroker`, and consumers need a way to read events (E2-S4). The client must work with Schema Registry and Avro (0005), with the `asyncio` code of the services (0029), and leave room for idempotency, retries with a DLQ, and trace headers (E2-S7…S9).

## Options

- **confluent-kafka** (librdkafka) with its Schema Registry and Avro serializers. The package has asyncio wrappers (`AIOProducer`, `AIOConsumer`) and async Avro serializers. Checked on a real Kafka and Schema Registry: `AIOProducer` refuses message headers (`NotImplementedError`), and our envelope lives in headers; `AIOConsumer` and the async serializers work.
- **aiokafka** (pure asyncio): no Schema Registry, so the message format (magic byte, schema id, Avro), the registry client, and the cache would be written and maintained by us (with fastavro).
- **FastStream**: a framework that owns the consumer loop, retries, and DLQ, which collides with E2-S7…S9 and the event envelope; its Avro and registry support is limited.

Schema registration:

- Automatically on the first publish.
- Explicitly, as a separate step in CI or at deploy.

## Decision

- **confluent-kafka** with its Avro serializers in `mytube_common.kafka`: the industry standard, and the registry integration (`TopicRecordNameStrategy`, reader schema, schema id cache) comes with it.
- The services publish with `auto.register.schemas=False`; schemas are **registered explicitly** (CI or deploy), after the compatibility check (`event-contracts.md`). Tests register their schemas through the registry client.
- The **producer** is the plain `confluent_kafka.Producer`, which supports headers, with a thin asynchronous adapter of our own: the delivery callback resolves an `asyncio` future, `flush` runs in an executor. The **consumer** is `AIOConsumer`.
- The Kafka implementation of `EventBroker` serializes the payload with the schema of the event type (the Avro record name, the envelope `type`); the envelope attributes go to the `ce_*` headers and `key` to the message key.
- The consumer takes a table "event type → handler", skips the types without a handler by the `ce_type` header before deserializing, and commits the offset after the handler succeeds.

## Consequences

- `confluent-kafka` is a runtime dependency of `common` (a wheel with librdkafka inside).
- `AIOConsumer` runs the blocking calls in a thread pool and the producer adapter uses an executor for `flush`: the code is asynchronous for the caller, but it is not a native event loop client.
- The producer adapter is ours, a few dozen lines, and has to be tested (delivery success and failure).
- A schema reaches the registry only through the explicit step, so a service cannot publish an unregistered or incompatible type by accident.
- Retries, a DLQ, idempotency, and trace headers are added later (E2-S7…S9) on the same consumer; a failing handler in S4 stops the consumer without committing, so the message is delivered again after a restart.
