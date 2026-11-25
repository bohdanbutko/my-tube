# Event sourcing and CQRS

## Where it is used

Only in `video_catalog`, for the `Video` aggregate. Every other service stores state in regular tables. The catalog was moved to event sourcing in E6-S6 (decision 0040); the rows of `videos` are now the projection.

## How it works

- The aggregate's state is not stored directly; it is rebuilt from its event stream.
- The event store is an append-only Postgres table.
- Changes come from Kafka integration events (`VideoUploaded`, `VideoReady`, `VideoFailed`) and from commands via the catalog API. The aggregate turns them into its own domain events and appends them to the store.
- The aggregate enforces invariants and rejects invalid state transitions (for example, a ready video cannot go back to "uploaded").
- **CQRS:** reads (feed, video page, "my videos") come from projections — regular tables updated as new events land in the store. Projections can be rebuilt from scratch from the store.

## Domain events vs integration events

They are different things. `ProcessingFailed` inside the aggregate is a catalog implementation detail. `VideoReady` in Kafka is a public contract of `video_processing`, registered in Schema Registry.

The catalog currently publishes no integration events. If it ever needs to, the event store can act as the outbox, with integration events published from it.

## Things to handle

- **Domain event evolution:** stored events are immutable and kept forever. Each record has the version of its structure (`schema_version`); when an event's structure changes, old records are read through upcasting, one step per version (`event_records.py`, decision 0040). To change an event: add a field or rename it in the domain event, raise its latest version, write the upcaster from the previous version, add a test with a record in the old shape, and `mise run rebuild` if the projection needs the new field.
- **Snapshots:** if an aggregate's stream grows long, a state snapshot is saved periodically and only later events are replayed.

## Tests

Aggregate tests use a given / when / then form: given past events, when a command runs, then expect new events. No database, no mocks.
