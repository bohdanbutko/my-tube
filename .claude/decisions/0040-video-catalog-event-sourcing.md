# 0040. `video_catalog`: the `Video` aggregate as events, with optimistic concurrency

**Status:** accepted · **Date:** 2026-11-25

## Context

Phase P3 (E6-S6…S9) changes how the catalog keeps its videos: not as the present state in a row, but as the history of what happened to each video, from which the state is rebuilt. Two events of one video (`VideoUploaded` from one topic, `VideoReady` from the other) may be handled at the same moment, and neither may be lost. In P2 this was done by a lock (`SELECT … FOR UPDATE` on the row of the video). The author chose to replace the tables with the event store at once (the rows stay as the projection) and not to keep both versions side by side.

## Options

- **Keep the pessimistic lock.** A stream has no row to lock, only appended events, so the lock would need a row made for the purpose (or `pg_advisory_xact_lock`), held for the whole handling. Nobody has to retry, but everybody waits, and the lock is a thing outside the model.
- **Optimistic concurrency.** No lock: the command reads the events, decides, and appends the new ones with the version it expects; the primary key `(video_id, version)` refuses a version that exists. The loser reads again and decides again.
- Keep both versions of the catalog side by side to compare them (E6-S8 as written). The comparison is more vivid, but it doubles the code for a few days and keeps the old path alive.

## Decision

- **The aggregate decides and applies.** A command method of `Video` checks the rules and records a domain event (`UploadRegistered`, `VideoBecameReady`, `ProcessingFailed`, in `domain/events.py`), or records nothing when nothing changes (a repeated event). `apply(event)` is the only thing that changes the state; `Video.replay(events)` is how a loaded video gets its state. The old rules stay: uploaded → ready | failed, failed → ready, a ready video does not fail, the first `ready_at` stays.
- **The event store** is the table `video_events (video_id, version, type, data jsonb, recorded_at)`, primary key `(video_id, version)`. Records are only appended. How an event is written and read is in `infrastructure/postgres/event_records.py`, which is where an old record will be upgraded when an event changes (E6-S9).
- **Optimistic concurrency.** `save` appends with versions after the one the video was loaded at; a unique violation becomes `ConcurrentChange` and nothing is stored. `change_video` runs the whole load-decide-save again, up to 5 times, then gives up (the consumer does not commit the offset, and the event is delivered again). The commands are safe to repeat: a decision has no effect outside the transaction.
- **The projection** is the table `videos`, one row per video with its present state, written in the same transaction as the events (`VideosTableProjection`). The feed, the page, and "my videos" read it as before, so their code and the API did not change. A rebuild from the events (E6-S7) writes the same rows by the same code.
- **Domain events stay inside the catalog**: not published to Kafka, not registered in Schema Registry.
- **The rebuild** (E6-S7): `mise run rebuild` empties `videos` and writes every video again from its events, in one transaction (`infrastructure/postgres/projection_rebuild.py`).
- **Evolution of events** (E6-S9). Every stored record has `schema_version` (1 for what was written before the column). On reading, an upcaster per step (`UPCASTERS` in `infrastructure/postgres/event_records.py`) turns a record into the next version until it is the latest; the stored record is never changed. A version newer than the code knows is refused, not guessed. The first change made this way: `ProcessingFailed` version 2 has `retryable` (the file itself is the problem, so another try would not help). The upcaster for version 1 carries its own copy of the rule of that day and does not import it from the domain, so a later change of the rule is a new version with a new upcaster.
- **The migration** `b7d4e2a91c05` makes the events of the videos that exist from their rows, with the times the rows have.
- **No second version kept.** The comparison asked for by E6-S8 is the notes in this record and what the author saw on the way: the unit tests of the aggregate need no database now; the pessimistic version waited, and the optimistic one retries; the store is bigger than the row and needs a projection to be read quickly.

## Consequences

- A change of the structure of an event needs an upcaster and is the exercise of E6-S9.
- Every change of a video reads all its events. A video has a few, so there are no snapshots (optional in E6-S9).
- The projection is updated by the code that writes the events, not by a reader that follows the store, so it cannot lag. If it ever must follow the store (another projection, another service), it needs a global position of events, which is not there yet.
