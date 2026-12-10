# Event-driven architecture

## Style: hybrid

- **Synchronous (HTTP):** everything where the client needs an answer right away — login, feed, presigned URLs, video delivery.
- **Asynchronous (events):** side effects and long-running work — creating a profile after sign-up, processing after upload, updating the catalog and notifying after processing.
- **Choreography, not orchestration:** there is no central coordinator; services react to events and publish their own. The topic table below is the only shared map of the processes and must be kept up to date.
- **Long-running work runs only in workers**, never inside an HTTP request.

## Brokers: separate roles

**Kafka — between services, for facts ("this happened").**

- All integration events go through Kafka. They are public contracts between bounded contexts (see `event-contracts.md`).
- The message key is the entity id, so events for one entity stay in order within one partition.
- Each consuming service reads with its own consumer group. Replay lets services rebuild data and lets new consumers read history.
- Replay works only within the topic's retention, and Kafka keeps messages for 7 days by default. Topics whose full history must be replayable get longer retention, up to unlimited.

**RabbitMQ — inside `video_processing`, for jobs ("do this").**

- The service consumes `VideoUploaded` from Kafka and enqueues a transcoding job in its own RabbitMQ queue. Workers take jobs one at a time.
- Per-job ack/nack, prefetch to limit worker load, delayed retries through a retry queue, and a DLQ via a dead letter exchange (0037).
- RabbitMQ is an internal detail of the processing context, not a contract between services. For the core it is an outbound port, so the broker can be replaced by changing only the adapter.

## Topics

Rule: **a topic holds events that must stay ordered relative to each other, and every topic has exactly one owner — the publishing service.**

| Topic              | Owner            | Events                                      | Key        | Consumers                                     | Retention |
| ------------------ | ---------------- | ------------------------------------------- | ---------- | --------------------------------------------- | --------- |
| `identity-events`  | auth             | `UserRegistered`, `UserEmailChanged`        | `user_id`  | user (`UserRegistered`)                       | unlimited |
| `password-resets`  | auth             | `PasswordResetRequested`                    | `user_id`  | notification                                  | 1 hour    |
| `video-uploads`    | video_uploading  | `VideoUploaded`, `ProcessingRetryRequested` | `video_id` | video_processing, video_catalog, notification | unlimited |
| `video-processing` | video_processing | `VideoReady`, `VideoFailed`                 | `video_id` | video_catalog, notification                   | unlimited |

- `VideoReady` and `VideoFailed` share a topic, so the "failed → reprocessed → ready" order for one video is guaranteed.
- Ordering between `VideoUploaded` and processing events is not needed: processing can only start after `VideoUploaded` has been consumed.
- `identity-events` is kept long so `user` and `notification` can replay the full history. `PasswordResetRequested` has its own topic because it carries a secret token (see `security.md`).
- Consumers skip event types they do not need.
- Topic settings (partitions, retention, segment size) live in `infra/kafka/topics.yml` and are applied by `mise run kafka-topics`. `password-resets` also gets a small `segment.ms`: Kafka deletes whole segments, so without it a message could outlive its retention by days.

## Reliability

- **Transactional outbox:** the event is written to an `outbox` table in the same transaction as the data. A separate process, the outbox publisher (0030), publishes it to Kafka. This guarantees at-least-once delivery.
- **Idempotent handlers:** because of at-least-once delivery and replay, an event may arrive twice without corrupting state. This applies to Kafka consumers and RabbitMQ workers alike.
- **Ordering does not replace defensive handling:** the `Video` aggregate in the catalog rejects invalid state transitions on its own.
- **Retries and DLQs:**
  - RabbitMQ (transcoding jobs): attempts counted in the job, a delayed retry through a queue whose messages expire back into the work queue, and a DLQ via a dead letter exchange; after the last attempt `VideoFailed` is published (0037).
  - Kafka (all consumers): a few retries inside the handler (`RetryPolicy` of `common`, E2-S8), then the message goes to the DLQ topic `<topic>.dlq` with the error in its headers; a message that cannot be read goes there at once (`mise run dlq:list` shows the dead letters of the Compose stack with their errors, `mise run dlq:replay <topic>.dlq` puts them back in the topic they came from once the cause is mended, each message once; the jobs of RabbitMQ are not covered), and an outage (a database that is down) stops the consumer instead, so it is not mistaken for a poison.
- **Correlation ID** is implemented through OpenTelemetry trace context (see `observability.md`).

## Event-carried state transfer

When a service needs another service's data, it does not query it synchronously; it keeps a local copy updated from events. Example: `notification` keeps what it knows of each video (the author, the title, the result) from `video-uploads` and `video-processing` (see `flows/video-ready-notification.md`). The cost is that the copy is updated with a delay. Where a copy would keep personal data, the service asks the owner when it needs it instead: `notification` asks `auth` for an address when it sends an email (0045).
