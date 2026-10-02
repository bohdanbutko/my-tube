# 0003. Two brokers: Kafka for events, RabbitMQ for jobs

**Status:** accepted · **Date:** 2026-10-02

## Context

Kafka and RabbitMQ both appear often in job postings. They are different models: Kafka is a distributed log for facts, RabbitMQ is a queue for jobs. Transcoding is a classic job queue: long, heavy jobs that can fail and need retries.

## Options

- Kafka only — transcoding jobs need hand-built plumbing (retry topics, a DLQ), and a long video blocks its partition. Queues for Kafka (share groups) is GA as of Kafka 4.2, but at the time of the decision the share consumer in the Python confluent-kafka client was in Preview.
- RabbitMQ only — no replay or retained history, a worse fit for facts with several consumers.
- Both, with clearly separated roles.

## Decision

Kafka for integration events between services. RabbitMQ only inside `video_processing`, for transcoding jobs. RabbitMQ is not a contract between services.

## Consequences

- Learning value: both models in one project.
- More infrastructure.
- For the `video_processing` core the job queue is an outbound port, so it can be swapped for Kafka share groups by changing only the adapter (experiment E13-S1).
