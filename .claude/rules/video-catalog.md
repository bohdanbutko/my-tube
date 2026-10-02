---
paths:
  - "backend/video_catalog/**"
---

# video_catalog

- Until phase P3 the catalog uses regular tables. From P3 on, the `Video` aggregate is event-sourced.
- The event store is append-only. Existing records are never modified or deleted.
- Catalog domain events are not integration events. Do not publish them to Kafka and do not confuse them with `VideoReady` and `VideoFailed` from `video_processing`.
- Reads (feed, video page, "my videos") come only from projections. Projections can be rebuilt from the event store from scratch.
- When a domain event's structure changes, old stored records are read through upcasting.
- Aggregate tests use the given / when / then form.

More: `.claude/architecture/event-sourcing.md`, `.claude/flows/video-catalog.md`.
