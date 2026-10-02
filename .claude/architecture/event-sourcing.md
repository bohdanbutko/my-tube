# Event sourcing and CQRS

## Where it is used

Only in `video_catalog`, for the `Video` aggregate. Every other service stores state in regular tables. Until phase P3 the catalog also uses regular tables — the switch to event sourcing and the comparison of both approaches are part of the plan.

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

- **Domain event evolution:** stored events are immutable and kept forever. When an event's structure changes, old records are read through upcasting.
- **Snapshots:** if an aggregate's stream grows long, a state snapshot is saved periodically and only later events are replayed.

## Tests

Aggregate tests use a given / when / then form: given past events, when a command runs, then expect new events. No database, no mocks.
