# 0025. Layout: clients under frontend, cross-service tests under tests

**Status:** accepted · **Date:** 2026-10-14

## Context

Decision 0017 put the client directly in `frontend/` and the cross-service e2e project in `e2e/`. A mobile client is possible later, and more kinds of cross-service tests may follow (for example resilience tests). The repository root should stay readable.

## Options

- Keep `frontend/` and `e2e/` as they are and rename when a second client or a second kind of cross-service test appears.
- `frontend/web/` and `frontend/mobile/` for the clients, and a root `tests/` that holds only the cross-service projects (`tests/e2e/`).
- A mirrored test tree at the root: rejected already in 0017.

## Decision

The second option. The web client lives in `frontend/web/` (`src/`, `tests/` inside it); a mobile client, if it comes, goes next to it as `frontend/mobile/`. Cross-service tests are separate projects under `tests/`: the first is `tests/e2e/`. The root `tests/` never holds the tests of a single service or library: those stay in the project they test, as decided in 0017.

The rest of 0017 stands: `backend/`, `libs/`, `src/` and `tests/` inside every project, services as separate repositories.

## Consequences

- The folders are empty today, so moving them costs nothing; paths in `overview.md`, `testing.md`, `rules/`, the backlog, and the README follow the new layout.
- A client project defines its own `test`, `check`, and `format` tasks in its `mise.toml`, like a service. The root tasks find a project two levels deep (`frontend/web`, `tests/e2e`).
- The e2e project needs a running stack and is slow, so it defines the task `e2e` and not `test`: `mise run test` must not start it.
- `.editorconfig` at the root keeps the basics (charset, line endings, final newline, indentation) the same in every editor; formatters remain the authority for code.
