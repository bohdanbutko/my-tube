# 0038. `video_catalog`: classic DDD layers and a read side apart from the write side

**Status:** accepted · **Date:** 2026-10-29

## Context

`video_catalog` is the one service with a rich domain (the `Video` aggregate), event sourcing (P3), and reads that differ in shape from the writes (the feed, the video page, "my videos"). The other Python services use the hexagonal structure of `architecture/hexagonal.md` (`domain`, `application` with the ports, `adapters/inbound`, `adapters/outbound`). For the catalog the author wants to practice the classic layering of domain-driven design and to see CQRS done the way it is done in real projects. The move from tables (P2) to the event store and projections (P3) should change as little as possible outside the storage.

## Options

- The hexagonal structure of the other services. One structure everywhere, but it teaches nothing new for the catalog, and the repository of the aggregate sits in `application`, away from the domain it describes.
- Classic DDD layers: `domain`, `application`, `infrastructure`, `presentation`; commands and queries in `application`.
- Names of the outer layer: `interfaces` (Vernon), `entrypoints` (Cosmic Python), `api` (common in FastAPI projects), `presentation` (the `clean-python` package and the Python examples of Clean Architecture). `interfaces` is also used for abstract ports in Python, and `api` is narrow for a layer that holds Kafka consumers too.
- CQRS with a separate database for reads, a command bus, or a separate read service. Real infrastructure for a service with a single feed.
- Reads through the repository in P2 and a separate read side only in P3. Less code now, but the switch to event sourcing then changes `application` and `presentation`, and the comparison of the two approaches (E6-S8) compares unlike things.

## Decision

- **Layers of `video_catalog`:**
  - `domain`: the aggregate, value objects, domain events, domain errors, and the interface `VideoRepository` (the repository of an aggregate is part of the language of the domain).
  - `application`: `commands/` (a command and its handler, which loads the aggregate through the repository, calls its method, and saves it) and `queries/` (a query, its handler, the read models returned as plain data, and the interfaces of reading, for example `FeedReadModel`), and the interfaces the use cases need (unit of work, clock, event store).
  - `infrastructure`: Postgres (the repository, later the event store, the tables), the implementations of the reading interfaces, the Kafka client.
  - `presentation`: `http/` (routers and their schemas) and `messaging/` (Kafka consumers that turn an integration event into a command).
  - `bootstrap.py` composes them.
- **Dependency rule:** `presentation` and `infrastructure` are independent of each other; both depend on `application`, which depends on `domain`; `domain` imports nothing outside itself. The import linter has one `layers` contract (`presentation | infrastructure`, `application`, `domain`) and the contract that keeps frameworks out of `domain` and `application`.
- **CQRS in the form of interfaces, not of infrastructure.** A command changes state through the aggregate and returns at most an id. A query changes nothing, does not touch the aggregate, and reads a read model through an interface of `application`. One handler per use case, called directly by `presentation`; there is no command bus.
- **The read side is separate already in P2**, on the same table as the write side. In P3 the write side becomes the event store and the reads come from the projection tables; only `infrastructure` changes (a new implementation of the reading interfaces), the handlers and the routes stay.
- **Integration events are not domain events.** A consumer in `presentation/messaging` turns `VideoUploaded`, `VideoReady`, and `VideoFailed` into commands; the domain events of the aggregate are the business of the catalog and are not published to Kafka.
- The tests have the same two kinds as in other services: `tests/unit/` for `domain` and `application` with in-memory fakes, `tests/integration/` for `infrastructure` and `presentation`.

## Consequences

- `video_catalog` is built differently from the other Python services; `architecture/hexagonal.md` says so and `rules/video-catalog.md` holds the structure. The existing skeleton (`adapters/`) is reorganized in the first story that adds code.
- The repository of an aggregate is in `domain` here and in `application` in the other services; the rule "the core declares the ports" holds in both.
- A little more code in P2 (a reading interface and its implementation for each screen) in exchange for a switch to event sourcing that touches only `infrastructure`, and a fair comparison of both approaches.
- After a write the read side may lag behind in P3 (projections are updated after the event is stored); the client must tolerate it. In P2 the table is the same, so there is no lag.
