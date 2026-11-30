---
paths:
  - "src/video_processing/consumer.py"
  - "src/video_processing/application/enqueue_transcoding.py"
  - "src/video_processing/adapters/inbound/kafka/**"
  - "src/video_processing/outbox_publisher.py"
  - "src/video_processing/adapters/outbound/postgres/events.py"
  - "schemas/**"
---

# Events in and out

How an uploaded video becomes a job (E5-S1, `flows/video-processing.md`), and how the result leaves the service.

- The container `video-processing-consumer` (`python -m video_processing.consumer`, the same image) reads `video-uploads` with its own consumer group, `video-processing`. It reads `VideoUploaded` with a **schema of its own** that has only the five fields it uses (`adapters/inbound/kafka/video_uploaded.py`), a tolerant reader; that schema is not registered anywhere, the schema of the event belongs to `video_uploading`.
- `EnqueueTranscoding` saves the job in `processing_jobs` (the **id of the video is the key**: `INSERT ... ON CONFLICT DO NOTHING`, so two events at the same moment make one job), then puts the id in the durable queue `transcoding` of RabbitMQ (a persistent message, returned only when the broker has confirmed it), then writes down `enqueued_at`. The same event again changes nothing: the job exists and `enqueued_at` is set.
- The database and the queue are two places, so the order is the whole guarantee: the job is saved first, the message second. A stop between them is healed by the next delivery of the event (the offset is committed only after the handler succeeded). A stop between the message and `enqueued_at` puts a **second message** in the queue; it is harmless because a worker skips a job that is already taken (E5-S2). A message that is lost would not be.
- **A message that is lost afterwards is healed too (I-03).** `RequeueStaleJobs` runs in the consumer process every `VIDEO_PROCESSING_REQUEUE_EVERY_SECONDS` (300): the jobs that are `queued` and that the queue has not taken for `VIDEO_PROCESSING_REQUEUE_AFTER_MINUTES` (30; `enqueued_at` is the last time it did, and is written again when a failed attempt goes to the retry queue) are put in the queue again. A job that only waits behind others gets a second message, which a worker answers and leaves alone.
- When the queue or the database is down the handler fails, the consumer stops, waits 5 seconds, and starts again; the event is delivered again. A broken event (a poison message) would stop the consumer for good until the retries and the DLQ of the Kafka consumers are done (E2-S8).
- **The result** (`VideoReady` or `VideoFailed`) is written to the outbox in the same transaction as the state of the job, and the container `video-processing-outbox-publisher` publishes it to `video-processing` (the schemas are in `schemas/video-processing/`). Only the worker that finds the job still in process tells the result, so a slow worker that is taken over does not tell it twice.
- **Topics.** The service publishes through the outbox: `video-processing` (`VideoReady`, `VideoFailed`, key `video_id`; the schemas are `schemas/video-processing/*.avsc`, registered by `mise run schemas-register`). Consumes `video-uploads` (`VideoUploaded`).
