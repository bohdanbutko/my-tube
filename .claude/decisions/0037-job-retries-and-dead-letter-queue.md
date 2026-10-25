# 0037. Job retries: attempts counted in the database, a retry queue, a dead letter queue

**Status:** accepted · **Date:** 2026-10-25

## Context

A worker that cannot do a job now (the storage is down, the job took too long) gave the message back after a pause. Nothing counted the attempts, so a job that always failed was tried for ever, and a job that killed the worker (an out-of-memory kill) came back again and again. A worker that sleeps in the pause also holds its only slot. E5-S5 asks for delayed retries, and for the job that fails the configured number of times to end in a DLQ with a `VideoFailed` for the video.

## Options

- Count in the message: RabbitMQ's `x-death` header or a quorum queue's delivery limit. Nothing is stored in the database, but a worker that dies without answering does not add to `x-death`, the count is not visible next to the job, and the policy hides in the broker.
- Count in the database, in the job (`attempts`). The count is next to the state it belongs to, it is changed in the same transaction as the state and the `VideoFailed` event, and it also counts the attempts that ended with a dead worker.
- Delay with the delayed-message plugin of RabbitMQ: one more plugin to run and to keep in step with the broker.
- Delay with a queue whose messages expire and are dead-lettered back to the work queue. Plain RabbitMQ.
- Sleep in the worker before the message goes back (the old way): simple, but the slot is held and the delay is lost with the worker.

## Decision

- **Attempts are counted in the job.** `attempts` is the number of attempts that failed. An attempt fails when the work raises, when it takes longer than `VIDEO_PROCESSING_JOB_TIMEOUT_MINUTES`, or when the worker that had the job died (the next worker finds the job in process, with the message marked `redelivered`, and takes it over). A job given back because the worker is stopping is not a failed attempt.
- **The limit is `VIDEO_PROCESSING_MAX_ATTEMPTS` (3).** The attempt that reaches it fails the job for good with the reason `retries_exhausted`, and `VideoFailed` goes to the outbox in the same transaction. A job that comes back after the limit is not run again.
- **Three queues**, all durable. `transcoding` is the work queue; its dead letter exchange is the default exchange with the key `transcoding.dlq`. `transcoding.retry` holds a message for `VIDEO_PROCESSING_RETRY_DELAY_SECONDS` (30; the delay is the expiration of each message, the same for all, so the order of expiry is the order of arrival) and dead-letters it back to `transcoding`. `transcoding.dlq` keeps what is dead.
- **What goes where.** A failed attempt with attempts left: the worker publishes the message to `transcoding.retry` (with the confirm of the broker) and acks the original; if the publish fails, the message goes back to `transcoding` at once. A job that is over for good, and a message that is not a job: `reject` without requeue, and the broker moves it to `transcoding.dlq`. The DLQ is for people: a job there is already `failed` and has told `VideoFailed`; to try it again someone puts the message back in `transcoding` (and the job in the database back to `queued`).
- **The arguments of a queue cannot be changed in RabbitMQ.** The queue `transcoding` of a stack that has run before is deleted once so that it can be declared with its dead letter arguments; there was no release, so nothing is migrated.

## Consequences

- A job that fails always, or kills its worker, ends in `failed` after three attempts and the video gets `VideoFailed`; no job is tried for ever.
- The worker does not wait for the retry: it takes the next job at once.
- The count of a worker that dies is added only when another worker takes the job over, so a job that nobody takes stays `processing`; a lost message is not healed by this decision.
- Changing the delay needs no change of a queue (it is on the message); changing the dead letter arguments does.
- Kafka consumers have their own retries and DLQ topic (E2-S8); this decision is about the jobs of RabbitMQ only.
