# 0018. ruff and ty as per-service dev dependencies

**Status:** accepted · **Date:** 2026-10-02

## Context

Python services need a linter/formatter (ruff) and a type checker (ty). Each Python service is an independent uv project with its own `pyproject.toml` and `uv.lock` (see 0016).

## Options

- Install ruff and ty once in the root `mise.toml`: one version for the whole monorepo, but not tied to any service's lock file.
- Add them as dev dependencies of each service: the version lives in that service's `uv.lock`.

## Decision

ruff and ty are dev dependencies of each Python service (`uv add --dev ruff ty`) and run through `uv run ruff ...` and `uv run ty check`. Their configuration lives in each service's `pyproject.toml`, copied from the service template. They are not installed in the root `mise.toml`.

## Consequences

- Tool versions are reproducible together with the service's code and lock file.
- ty needs the project's environment to resolve imports; `uv run` provides it.
- Versions can drift between services; the service template (E1-S6) is the reference for the shared configuration.
- ty is pre-1.0 (`0.0.x`): versions stay pinned in `uv.lock` and are upgraded deliberately.
