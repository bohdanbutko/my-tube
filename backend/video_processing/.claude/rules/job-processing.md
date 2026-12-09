---
paths:
  - "src/video_processing/application/process_video.py"
  - "src/video_processing/domain/**"
  - "src/video_processing/adapters/inbound/rabbitmq/**"
  - "src/video_processing/worker.py"
---

# How a job is done

The container `video-processing-worker` (`python -m video_processing.worker`, the same image, which has ffmpeg) runs `ProcessVideo` (`application/process_video.py`) for each message of `adapters/inbound/rabbitmq/worker.py`. The statuses of a job are `queued`, `processing`, `ready`, `failed`.

- The worker takes **one job at a time** (prefetch 1) from the queue `transcoding`, so the other workers get the others. The state of the job is in the database: `queued -> processing -> ready | failed`, and the moves are the methods of the job (`start`, `take_over`, `attempt_failed`, `finish`, `fail`, `release`); a job that is over stays over.
- **A job is taken once.** The row is read `FOR UPDATE`. A second message of a job that a worker is busy with is answered and left alone. A message that comes back (`redelivered` is the broker's own mark) for a job still in process means that the worker that had it died without answering: the job is **taken over**. The unanswered message is the lease; there is no heartbeat.
- The raw file is downloaded to a directory of its own, looked at (`probe`), transcoded, and the files are uploaded to the bucket `processed-videos` under `{video_id}/{run}/` (the playlists last; `run` is new for every run of a job, so a file under a key never changes and a video that is processed again writes under new keys, 0039 `immutable`; the files of the other runs of the video are deleted once the result is told (a deletion that the storage answers with an error for some of the files is an error, not done), by the worker whose result stands; one that came late deletes only its own. A run that died leaves files that nothing points to until the next result of the video; a job that fails for good after its attempts, or whose workers kept dying, removes every run of the video, as it has no result to point to them; a storage that cannot do it is only logged). The directory is removed in every case.
- **A file that cannot be made into a video** (`not_a_video`, `transcoding_failed`, `too_long` over `VIDEO_PROCESSING_MAX_DURATION_MINUTES`, `too_large` over `VIDEO_PROCESSING_MAX_PIXELS` or `VIDEO_PROCESSING_MAX_FRAME_RATE`, `source_missing`) fails the job with that reason and the message is acked: trying again would not help, and the job must not hang.
- **If even the state of the job cannot be written**, the job stays `processing` and the message goes back at once, as redelivered, and the next worker takes it over.
- **On a stop** the worker takes no new job, lets the one in hand go on for `VIDEO_PROCESSING_GRACE_SECONDS` (it must be shorter than the `stop_grace_period` of the container), and then cancels it (which stops its ffmpeg and gives the job back) and puts the message back. A job is never lost.
