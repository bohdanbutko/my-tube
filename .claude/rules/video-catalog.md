---
paths:
  - "backend/video_catalog/**"
---

# video_catalog

- Structure (0038): `domain` (aggregate, value objects, domain events, `VideoRepository`), `application` (`commands/`, `queries/`, the interfaces of reading and the other interfaces the use cases need), `infrastructure` (Postgres, event store, implementations of the interfaces, Kafka client), `presentation` (`http/`, `messaging/`). `presentation` and `infrastructure` do not import each other; both depend on `application`, which depends on `domain`. Not the `adapters/` structure of the other services.
- A command goes through the aggregate and returns at most an id. A query never touches the aggregate: its handler reads a read model through an interface of `application`. One handler per use case, called directly, no command bus. The read side is separate in P2 too (same table), so P3 changes only `infrastructure`.
- Kafka consumers live in `presentation/messaging` and turn integration events into commands. The events of a video come from two topics in any order, so a command works the same whichever comes first and when it comes twice (see `backend/video_catalog/CLAUDE.md`).
- Until phase P3 the catalog uses regular tables. From P3 on, the `Video` aggregate is event-sourced.
- The event store is append-only. Existing records are never modified or deleted.
- Catalog domain events are not integration events. Do not publish them to Kafka and do not confuse them with `VideoReady` and `VideoFailed` from `video_processing`.
- Reads (feed, video page, "my videos") come only from projections. Projections can be rebuilt from the event store from scratch.
- When a domain event's structure changes, old stored records are read through upcasting.
- Aggregate tests use the given / when / then form.

More: `.claude/architecture/event-sourcing.md`, `.claude/flows/video-catalog.md`.
