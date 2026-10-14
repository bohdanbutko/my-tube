# 0029. Database access and migrations

**Status:** accepted · **Date:** 2026-10-14

## Context

Each service owns a Postgres (0020). The outbox in `common` (E2-S3) writes to a service's own database, so the library needs a database access layer, and the services need a way to change their schemas.

## Options

Access:

- A bare driver (psycopg, asyncpg) with hand-written SQL.
- SQLAlchemy 2, Core or ORM.

Sync or async:

- Synchronous code.
- Asynchronous code (`async`/`await`) in the services.

Migrations:

- Each service has its own Alembic; `common` ships only the table definition.
- `common` ships its own migration chain that runs in the service's database.

## Decision

- **SQLAlchemy 2** with the **async** engine and **psycopg 3** as the only driver (it serves async in the application and sync in Alembic). The outbox uses Core; an ORM is used only where a service's domain needs it.
- **Alembic in every service**, with its own migration chain in the service's repository folder. `common` provides the outbox table as a function that takes the service's `MetaData`; `alembic revision --autogenerate` then puts it into the service's own migration.
- The Kafka client is chosen in E2-S4. A synchronous client may be called from a thread, so this decision does not force the choice.

## Consequences

- Services use `async`/`await`; tests need `pytest-asyncio`, and blocking calls inside the event loop must be avoided.
- Schema changes live next to the service and do not depend on `common` releases; a service can leave the monorepo (0001).
- A change of the outbox table in a new `common` version needs a migration in each service that upgrades. The table is small and changes rarely.
- A separate migration chain from `common` was rejected: two chains and two version tables in one database, and a `common` upgrade would interfere with the service's migrations.
