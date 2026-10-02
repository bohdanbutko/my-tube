# 0016. mise for tools, uv for Python

**Status:** accepted · **Date:** 2026-10-02

## Context

The repository has three languages, and each service has its own tool versions and environment variables.

## Options

- Separate managers per language (pyenv, nvm, rustup) plus direnv for variables.
- mise — one entry point for tool versions, environment variables, and tasks.

## Decision

mise with hierarchical `mise.toml` files (root and service folders). Python dependencies are managed with uv. mise installs Python and uv and automatically activates the service's `.venv` (`python.uv_venv_auto`).

## Consequences

- `mise install` at the root installs everything needed.
- Tool versions are managed only by mise: uv does not install its own Python.
- mise monorepo tasks are experimental; critical CI should not depend on them without verification.
