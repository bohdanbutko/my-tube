# 0017. Repository layout: backend, frontend, libs, with src and tests per project

**Status:** superseded by 0025 · **Date:** 2026-10-02

## Context

The repository holds Python services, a Rust service, a TypeScript client, and a shared Python library. Services behave as separate repositories (see 0001).

## Options

- Flat `services/`, `frontend/`, `libs/` with tests inside each project.
- `src/` at the repository root with a top-level `tests/` tree mirroring it (unit, integration, e2e).
- Top-level grouping `backend/`, `frontend/`, `libs/` with `src/` and `tests/` inside each project.

## Decision

Top-level `backend/`, `frontend/`, `libs/`, and `e2e/`. Every service, the client, and every library has its own `src/` and `tests/`. Python projects use the src layout (`src/<package>/`) with `tests/unit/` and `tests/integration/`. The Rust service follows cargo conventions. Cross-service e2e tests live in `e2e/` as a separate project.

## Consequences

- Each project is self-contained: a service can be moved to its own repository as one folder.
- Tests run in the environment of the project they belong to; CI path filters watch a single folder per project.
- The top-level mirrored `tests/` tree was rejected: it separates a service from its tests, ties test subtrees to different environments by hand, needs two paths per CI filter, and fights cargo and frontend conventions.
- Rule globs in `.claude/rules/` follow this layout (for example, `backend/*/src/*/domain/**`).
