---
paths:
  - "src/video_catalog/domain/**"
  - "src/video_catalog/application/**"
  - "src/video_catalog/presentation/messaging/**"
---

# How the catalog takes events

`VideoUploaded` comes from `video-uploads`, `VideoReady` and `VideoFailed` from `video-processing`: two topics, read independently, so the events of one video may come in any order (and a replay of the topics mixes them).

- The first event that mentions a video creates it; each event fills only its own part (`register_upload` the author, the title, the description, and `uploaded_at` (the time of the event); `mark_ready` the player data; `mark_failed` the reason). The result is the same in any order, and an event that comes twice does what it does once.
- The status goes forward: `uploaded` → `ready` or `failed`, and `failed` → `ready` (processed again). A ready video never goes back to `uploaded`, and `mark_failed` on a ready video raises `InvalidTransition`; the command handler logs it and acknowledges the event, so the video stays playable.
- `ready_at` is the time of the `VideoReady` event, not the time it was read, and the first one stays: it orders the feed, and a replay must not move a video.
- A video is shown in the feed only when it is ready **and** its upload event has been read (it has an author and a title); until then it is hidden.

How the events arrive (`consumer.py`, `presentation/messaging/video_events.py`):

- The container `video-catalog-consumer` reads `video-uploads` and `video-processing` with its own consumer group, `video-catalog`, from the beginning. It reads with schemas of its own that have only the fields it uses (a tolerant reader, `architecture/event-contracts.md`); they are not registered anywhere.
- A handler turns an event into a command and runs it in one transaction: the command loads the events of the video, decides, and appends the new ones with the next version. When another handler stored a version meanwhile, the append is refused (`ConcurrentChange`) and the command is decided again from the stored events (up to 5 times), so two events of one video at the same moment cannot lose each other's part (0040). The offset is committed after the handler succeeded; when the database is down the consumer stops, waits 5 seconds, and starts again, and the event is delivered again.
- `ready_at` is the time of the envelope of `VideoReady`.
- **Dead letters (E2-S8):** the consumer has a `RetryPolicy` of `common` (0.7.0): a handler that fails is tried 3 times (1 s, then 2 s), and an event that still fails goes to `<topic>.dlq` (`video-uploads.dlq`, `video-processing.dlq`, `infra/kafka/topics.yml`) with the error in its headers, so one poison event does not stop the others. A message that cannot be read goes there at once. A database that is down, or a video that others keep changing (`ConcurrentChange`), is not a poison: the consumer stops, starts again, and the event is delivered again.
- **Traces and metrics:** `video-catalog` (`setup_observability`) and `video-catalog-consumer` (`run_process`) send spans and metrics to the collector; an event handled by the consumer continues the trace of the event.
- The topics keep 7 days (`infra/kafka/topics.yml`). A video whose `VideoUploaded` is older than that when the catalog first reads the topics has no author or title, and stays hidden. After the P3 switch the event store is the history, not the topics.
- **Processing again (I-34).** `ProcessingRetryRequested` (from `video_uploading`) becomes the command `RestartProcessing`: a video that is `failed` with `retryable` true records `ProcessingRestarted` and is `uploaded` again (the failure is forgotten); anything else is left as it is, and a second request does nothing. `GET /me/videos` has `retryable` for a failed video (the column `failure_retryable` of the projection, backfilled by its migration with the rule of the day). The event of the request is on `video-uploads` and the result on `video-processing`, so the failure of the second try may be read before the request that started it (I-55). Both commands carry the time of their event: `ProcessingFailed` keeps it (`at`, `failed_at` of the aggregate; version 3 of the record, the older ones have none), and a request that is older than the failure the video has is ignored, so the video stays failed and is not left `uploaded` for a try that is over. A later failure that is the same as the last is recorded too, for its time.
