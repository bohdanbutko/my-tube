# 0031. Schema changes are made in expand/contract steps

**Status:** accepted · **Date:** 2026-10-15

## Context

During a deploy the old and the new version of a service run against the same database at the same time (rolling update, an outbox publisher and an API of different versions, a rollback after a failed release). A migration that the old version cannot work with breaks it. The same applies to the `outbox` table, which `common` defines and every service migrates on its own (0029). Events already have compatibility rules (0005, `FULL_TRANSITIVE`); database schemas had none.

## Options

- Change the schema and the code in one release, accepting a short outage or a precise deploy order.
- Expand/contract (parallel change): each breaking change is split into compatible steps over several releases.

## Decision

Every database schema change is made as expand/contract:

1. **Expand:** add the new thing next to the old one (a nullable column or one with a default, a new table, a new index). The old code keeps working.
2. **Migrate:** the code writes to both or reads from the new one; existing data is copied in batches, not in one long transaction.
3. **Contract:** after no running version uses the old thing, remove it in a later release.

Consequences for common cases: a rename is add + copy + switch + drop; a new `NOT NULL` column is added nullable, filled, then constrained; a column or table is dropped only after the code stopped using it. The outbox table in `common` changes only in expand steps within a minor version; removing or renaming its columns needs a new major version of `common` (see `rules/common-library.md`).

## Consequences

- A change takes several releases instead of one; simple additive changes stay a single step.
- A migration can be applied before the new code is deployed, and a rollback of the code does not need a rollback of the schema.
- A review of a migration checks that the previous version of the service still works with it.
