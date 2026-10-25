# Flow: video processing

**Services:** video_processing · **Phase:** P2 (retries and DLQ — P4) · **Stories:** E5-S1…S5

## Steps

1. `video_processing` consumes `VideoUploaded` from `video-uploads`.
2. It enqueues a transcoding job in its own RabbitMQ queue (idempotently: a repeated event does not create a second job).
3. A worker takes the job: ffmpeg → HLS at several resolutions + preview → results to object storage.
4. The worker publishes `VideoReady` or `VideoFailed` to `video-processing` through the outbox and acks the job.

## Errors

- A failed attempt (an error, a timeout, a dead worker) is counted in the job and goes to a delayed retry through the retry queue.
- After the last attempt the job is `failed`, `VideoFailed` is published, and the message goes to the DLQ (0037).
- A corrupt file results in `VideoFailed`, not a hang.

## Notes

- RabbitMQ is an internal detail of the service, not a contract (see `architecture/event-driven.md`).
- When a worker stops, the current job is either finished or returned to the queue.
