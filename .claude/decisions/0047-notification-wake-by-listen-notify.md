# 0047. The stream of notifications is woken by `LISTEN/NOTIFY`, and old entries are deleted

**Status:** accepted · **Date:** 2026-11-30 · **Builds on:** 0041

## Context

Decision 0041 put a table between the consumer and the HTTP process, and the stream looked at it every second for each open tab, so a tab cost a query a second to hear about something that happens a few times a day. The inbox also grew for ever.

## Options

- **Keep the look every second.** Simple, but the cost is per tab and constant.
- **A broker between the processes** (Redis, a Kafka topic read by the HTTP process): a new component for one signal.
- **`LISTEN/NOTIFY` of the Postgres the service already has.** The consumer sends a notification in the transaction that adds the entry; the HTTP process listens and wakes its streams.

## Decision

The third option. `pg_notify` is part of the transaction of `Inbox.add`, so it is delivered only when the entry is committed. The HTTP process holds one `LISTEN` connection (not one per tab) and rings a `Wake`; a stream looks at the table when it is rung, and anyway after `NOTIFICATION_STREAM_WAIT_SECONDS` (10 s), which also keeps the beat going. The table stays the source of truth and what resumes a stream (`Last-Event-ID`): a notification is only a wake-up, with no payload, and one that is lost costs at most the wait.

A stream reads the version of the `Wake` before it looks and waits with it, so a ring during the look is not lost. When the listening connection breaks it connects again and rings, since what came meanwhile is lost.

The consumer deletes the entries older than 30 days every hour (`run_every`, like the cleanup of `video_uploading`). A client that was away longer than that gets nothing of what it missed.

## Consequences

- An idle tab costs one look every 10 s instead of every second; a new entry reaches it at once.
- The listening connection is one more connection of the HTTP process to the database, held for its whole life; behind a pooler in transaction mode `LISTEN` does not work (there is none here).
- Every stream of the process wakes for an entry of any user and looks; with few entries and few tabs this is cheaper than a filter. Waking only the streams of one user (the user id as the payload) is possible if the count of tabs grows.
