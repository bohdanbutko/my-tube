---
paths:
  - "src/video_catalog/application/queries/**"
  - "src/video_catalog/infrastructure/postgres/feed.py"
  - "src/video_catalog/infrastructure/postgres/video_page.py"
  - "src/video_catalog/application/queries/get_my_videos.py"
  - "src/video_catalog/infrastructure/postgres/my_videos.py"
  - "src/video_catalog/presentation/http/**"
  - "migrations/**"
---

# The feed and the page of a video (E6-S2, E6-S3)

`GET /videos?cursor=&limit=` needs an access token, like every endpoint of the catalog (only a signed-in user may watch, `architecture/security.md`; a missing or bad token is a 401, keys of `auth` that cannot be had a 503). It answers `{items, next_cursor}`: the ready videos that are described, newest first. An item has `preview` (`bucket`, `key`) and `master_playlist_key` (in the same bucket): the card of the client plays the start of the lowest rendition when the pointer rests on it (I-33).

- **A query, not a command** (decision 0038): `GetFeedHandler` (`application/queries/get_feed.py`) reads through the interface `FeedReadModel`; `PostgresFeedReadModel` (`infrastructure/postgres/feed.py`) is one SELECT of the columns of the screen from `videos`, with no aggregate. In P3 the same interface is read from the projection and nothing above it changes.
- **What it shows:** `status = 'ready'` and an author (the upload event was read), see `rules/event-handling.md`. The partial index `videos_feed (ready_at DESC, video_id DESC)` has the same condition.
- **The order and the cursor:** by the time the video became ready, then by its id, both descending; the cursor is the last video of the page, and the next page is `(ready_at, video_id) < cursor`. Videos that became ready at the same moment are not skipped or repeated. A new video lands at the head and never in the middle of pages already read (which an order by the upload time would do).
- **The page:** `limit` 1 to 100 (20 by default); the handler asks the read model for one more video to know whether a next page exists. The cursor is opaque to the client (URL-safe base64 of JSON, `presentation/http/feed.py`); one that is not ours is a 422, as is a `limit` out of range.
- **An item** has the id, the title, the author id, the preview (`bucket` and `key`, not a URL: how the client reaches the storage is not the catalog's business), the duration, and `ready_at`. The name of the author is in the `user` service; the catalog holds only the id.
- `/ready` answers 503 while the database is down (0020).

## The rebuild of the table (E6-S7)

`videos` is a projection of `video_events` (0040), so it can be dropped and made again: `mise run rebuild` (`python -m video_catalog.rebuild`, also in the image: `docker compose run --rm video-catalog python -m video_catalog.rebuild`) replays every stream and writes the rows with the same code that writes them on each change (`VideosTableProjection`), in one transaction: a reader sees the old rows or the new ones, a row that disagreed with the events is corrected, and one that has no events is gone. Use it after a change of how the rows are made from the events (a new column, an upcaster), and when a row looks wrong. A rebuild of unchanged data leaves the same rows (checked on the dev database by the hash of the table).

## The page of a video

`GET /videos/{video_id}` needs the token too. It is a query like the feed (`GetVideoPageHandler`, `VideoPageReadModel`, `PostgresVideoPageReadModel`) and shows the same videos: ready and described. For any other video (unknown, still processing, failed, no upload event read yet) the answer is a **404**, so the page does not tell that a hidden video exists; the author sees the statuses of their own videos in "my videos" (below). A value that is not an id is a 422.

The answer has the id, title, description, author id, `ready_at`, the duration, the `preview` (`bucket`, `key`), and `playback`: the `bucket`, the key of the master playlist, and the renditions (name, size, bitrate, the key of the playlist). Keys, not URLs, as in the feed: how the player reaches the files is the job of `video_streaming` (E7).

## My videos (E6-S4)

`GET /me/videos?cursor=&limit=` needs the access token too (the JWKS check of `mytube_common.http.create_current_account`). It answers `{items, next_cursor}`: the videos of the author in the token, in **any** status, newest upload first.

- **A query like the feed** (`GetMyVideosHandler`, `MyVideosReadModel`, `PostgresMyVideosReadModel`); the page is cut by the same `cut_page` and the cursor is the same opaque string (`presentation/http/cursor.py`).
- **The order is the time of the upload** (`uploaded_at`, the time of the `VideoUploaded` event), then the id: the feed's `ready_at` does not exist while a video is processing. The index is `videos_by_author (author_id, uploaded_at DESC, video_id DESC)`. A video whose upload event has not been read has no author and is not listed. Migration `a3c1f0b8d2e4` fills `uploaded_at` of the old videos with `ready_at` (the real time was not kept), or with the time of the migration.
- **An item** has the id, title, `status` (`uploaded` is a video that is being processed, `ready`, `failed`), `uploaded_at`, and only when they exist: the `preview` and the duration (ready), the `failure_reason` code (failed; the message is not shown).
- The path is `/me/videos`, not `/videos/mine`: `/videos/{video_id}` would take `mine` and answer 422.

## Changing the title and the description (E6-S5)

`PUT /videos/{video_id}/details` with `{title, description}` needs the access token (the same check as "my videos") and answers 204. **Only the author** may: the aggregate decides (`Video.change_details`, decision 0040), not the router. A video whose upload event has not been read has no author and is unknown to everybody, so it is a **404** (the answer does not tell a video that exists from one that does not); a video of somebody else is a **403**; a title that is blank or longer than 100 characters, or a description longer than 5000 (the limits of the upload), is a **422** that names the field in `loc`. Both texts are trimmed. The same text again, or only different spaces, records no event.

The change is the domain event `DetailsChanged` (version 1 of its record, `event_records.py`), appended with the version check like every other; it is allowed in any status of the video, ready or not, and does not touch the status, `ready_at`, or `uploaded_at`. The projection takes the new text in the same transaction, so the feed, the page, and "my videos" show it at once, and a rebuild gives the same rows. `notification` keeps the title it was told at the upload for its emails; it is not told of a change (it would have to read a new event).
