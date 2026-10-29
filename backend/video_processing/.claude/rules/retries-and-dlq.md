---
paths:
  - "src/video_processing/adapters/outbound/rabbitmq/**"
  - "src/video_processing/adapters/inbound/rabbitmq/**"
  - "src/video_processing/application/process_video.py"
  - "src/video_processing/domain/job.py"
---

# Retries and the dead letter queue

Decision 0037: attempts are counted in the job, a failed attempt waits in a retry queue, and the last one fails the job for good.

- **Anything else** (the storage, the database, an attempt that takes longer than `VIDEO_PROCESSING_JOB_TIMEOUT_MINUTES`) is not the fault of the video. It is a **failed attempt**: counted in `attempts` of the job, the job goes back to `queued`, and the worker puts the message in the queue `transcoding.retry`, from which it returns to `transcoding` after `VIDEO_PROCESSING_RETRY_DELAY_SECONDS` (the delay is the expiration of the message). The worker does not wait, it takes the next job. If the retry queue does not take the message, it goes back to `transcoding` at once.
- **The last attempt** (`VIDEO_PROCESSING_MAX_ATTEMPTS`, 3) fails the job with `retries_exhausted`, writes `VideoFailed` to the outbox in the same transaction, and the message is rejected into `transcoding.dlq`. The same happens to a message that is not a job. A worker that died is counted when the next one takes its job over (the message comes back marked `redelivered`); if that was the last attempt, the job is failed without being run again, as it may be what kills the workers. A job given back because the worker is stopping is not an attempt.
- **The queues** (`adapters/outbound/rabbitmq/topology.py`): `transcoding` dead-letters to `transcoding.dlq`; `transcoding.retry` dead-letters to `transcoding`. Every process declares the three with the same arguments, as RabbitMQ refuses a different declaration. A stack that has run before has `transcoding` without them: delete that queue once (the management console on `localhost:15672`), and the next start declares it anew. To try a job from the DLQ again, put its message back in `transcoding` and the job back to `queued` in the database.
