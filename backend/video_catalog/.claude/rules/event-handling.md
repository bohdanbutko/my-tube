---
paths:
  - "src/video_catalog/domain/**"
  - "src/video_catalog/application/**"
  - "src/video_catalog/presentation/messaging/**"
---

# How the catalog takes events

`VideoUploaded` comes from `video-uploads`, `VideoReady` and `VideoFailed` from `video-processing`: two topics, read independently, so the events of one video may come in any order (and a replay of the topics mixes them).

- The first event that mentions a video creates it; each event fills only its own part (`register_upload` the author, the title, and the description; `mark_ready` the player data; `mark_failed` the reason). The result is the same in any order, and an event that comes twice does what it does once.
- The status goes forward: `uploaded` → `ready` or `failed`, and `failed` → `ready` (processed again). A ready video never goes back to `uploaded`, and `mark_failed` on a ready video raises `InvalidTransition`; the command handler logs it and acknowledges the event, so the video stays playable.
- `ready_at` is the time of the `VideoReady` event, not the time it was read, and the first one stays: it orders the feed, and a replay must not move a video.
- A video is shown in the feed only when it is ready **and** its upload event has been read (it has an author and a title); until then it is hidden.
