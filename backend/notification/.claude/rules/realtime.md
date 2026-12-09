---
paths:
  - "src/notification/adapters/inbound/http/**"
  - "src/notification/application/follow.py"
  - "src/notification/adapters/outbound/postgres/inbox_reader.py"
  - "src/notification/adapters/outbound/postgres/listener.py"
  - "src/notification/application/wake.py"
  - "src/notification/application/clean_old_notifications.py"
---

# Real-time notifications (E8-S4, decision 0041)

- **The inbox:** when the consumer learns the result of a video (author, title, and result known), `Notifications` adds an entry to `notifications` (an id that only goes up, the user, the video, `video_ready` or `video_failed`, the title, and for a failure the reason in words). It is done before, and apart from, the email: a mail server that is down or an address that is not known holds nothing back. `announced` of the video remembers the result already announced, so a repeated event adds no second entry.
- **The stream:** `GET /notifications/stream` (`adapters/inbound/http/stream.py`) answers `text/event-stream` for the user of the access token. Each entry is an event: `id` (the number), `event: notification`, `data` (JSON with `video_id`, `kind`, `title`, `message`). `follow` (`application/follow.py`) looks for the entries of the user after the last number and, when there are none, gives `None` and waits for the `Wake` (at most `NOTIFICATION_STREAM_WAIT_SECONDS`); the route turns the `None` into a beat (a `: beat` comment line) at the start and after 15 quiet seconds.
- **The wake (decision 0047):** `PostgresInbox.add` runs `pg_notify('notifications')` in the transaction that adds the entry, so it is sent when the transaction commits. The HTTP process holds one connection that `LISTEN`s (`adapters/outbound/postgres/listener.py`, a task of the lifespan) and rings the `Wake` for each notification; it rings once more each time the connection is made, since what came while it was away is lost, and when the database is down it tries again after 1, 2, 4 … 30 seconds, not every second. A stream reads `Wake.version` before it looks, so a ring during the look is not missed.
- **Retention:** the consumer deletes the entries older than `NOTIFICATION_RETENTION` every `NOTIFICATION_CLEANUP_INTERVAL` (`CleanOldNotifications`, `run_every`). A client that was away longer than that is sent nothing of what it missed.
- **Where it starts:** after `Last-Event-ID` when the client sends it (what it missed, in order), from the newest entry otherwise (a new page is not flooded with the past).
- **The token** goes in the `Authorization` header (the page reads the stream with `fetch`, not `EventSource`, which cannot send it): 401 for a missing, expired, or forged token, 503 when the keys of `auth` cannot be had. CORS allows `Authorization` and `Last-Event-ID`. The token is looked at only when the stream is opened, so a stream **ends by itself after `NOTIFICATION_STREAM_MAX_SECONDS`** (600 s, less than the life of an access token) and the client comes back with a token that is still good (and `Last-Event-ID`, so nothing is missed); one account may have **`NOTIFICATION_MAX_STREAMS_PER_ACCOUNT`** (5) streams open in a process, the next is a 429 with `Retry-After` (a stream that closes gives its place back).
- Each look is its own short transaction (`PostgresInboxReader`): an open tab holds no connection between looks.
