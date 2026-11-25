---
paths:
  - "src/notification/adapters/inbound/http/**"
  - "src/notification/application/follow.py"
  - "src/notification/adapters/outbound/postgres/inbox_reader.py"
---

# Real-time notifications (E8-S4, decision 0041)

- **The inbox:** when the consumer learns the result of a video (author, title, and result known), `Notifications` adds an entry to `notifications` (an id that only goes up, the user, the video, `video_ready` or `video_failed`, the title, and for a failure the reason in words). It is done before, and apart from, the email: a mail server that is down or an address that is not known holds nothing back. `announced` of the video remembers the result already announced, so a repeated event adds no second entry.
- **The stream:** `GET /notifications/stream` (`adapters/inbound/http/stream.py`) answers `text/event-stream` for the user of the access token. Each entry is an event: `id` (the number), `event: notification`, `data` (JSON with `video_id`, `kind`, `title`, `message`). `follow` (`application/follow.py`) looks for the entries of the user after the last number every `NOTIFICATION_STREAM_POLL_SECONDS` and gives `None` when there are none; the route turns it into a beat (a `: beat` comment line) at the start and after 15 quiet seconds.
- **Where it starts:** after `Last-Event-ID` when the client sends it (what it missed, in order), from the newest entry otherwise (a new page is not flooded with the past).
- **The token** goes in the `Authorization` header (the page reads the stream with `fetch`, not `EventSource`, which cannot send it): 401 for a missing, expired, or forged token, 503 when the keys of `auth` cannot be had. CORS allows `Authorization` and `Last-Event-ID`.
- Each look is its own short transaction (`PostgresInboxReader`): an open tab holds no connection between looks.
