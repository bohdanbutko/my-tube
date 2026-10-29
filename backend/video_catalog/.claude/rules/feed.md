---
paths:
  - "src/video_catalog/application/queries/**"
  - "src/video_catalog/infrastructure/postgres/feed.py"
  - "src/video_catalog/presentation/http/**"
  - "migrations/**"
---

# The feed (E6-S2)

`GET /videos?cursor=&limit=` is public (every video is public, `architecture/security.md`), no token. It answers `{items, next_cursor}`: the ready videos that are described, newest first.

- **A query, not a command** (decision 0038): `GetFeedHandler` (`application/queries/get_feed.py`) reads through the interface `FeedReadModel`; `PostgresFeedReadModel` (`infrastructure/postgres/feed.py`) is one SELECT of the columns of the screen from `videos`, with no aggregate. In P3 the same interface is read from the projection and nothing above it changes.
- **What it shows:** `status = 'ready'` and an author (the upload event was read), see `rules/event-handling.md`. The partial index `videos_feed (ready_at DESC, video_id DESC)` has the same condition.
- **The order and the cursor:** by the time the video became ready, then by its id, both descending; the cursor is the last video of the page, and the next page is `(ready_at, video_id) < cursor`. Videos that became ready at the same moment are not skipped or repeated. A new video lands at the head and never in the middle of pages already read (which an order by the upload time would do).
- **The page:** `limit` 1 to 100 (20 by default); the handler asks the read model for one more video to know whether a next page exists. The cursor is opaque to the client (URL-safe base64 of JSON, `presentation/http/feed.py`); one that is not ours is a 422, as is a `limit` out of range.
- **An item** has the id, the title, the author id, the preview (`bucket` and `key`, not a URL: how the client reaches the storage is not the catalog's business), the duration, and `ready_at`. The name of the author is in the `user` service; the catalog holds only the id.
- `/ready` answers 503 while the database is down (0020).
