# 0008. A shared library for infrastructure code only

**Status:** accepted · **Date:** 2026-10-02

## Context

Services behave like separate repositories (see 0001), but some code is needed everywhere: the outbox, event serialization, observability, JWT verification.

## Options

- Duplicate everything in each service — independent, but infrastructure gets implemented differently (for example, end-to-end tracing breaks).
- A shared library for everything, including the domain — becomes a trap where every change needs all services to agree.
- How to depend on the library: a path dependency or a git dependency with a tag.

## Decision

The `common` library holds infrastructure code only. Domain code and event models stay in each service (tolerant reader). Versioned with git tags; services depend on it as a uv git dependency pinned to a tag.

## Consequences

- Upgrading `common` in a service is a deliberate action.
- Slight friction while developing the library compared with a path dependency.
- The Rust service implements infrastructure concerns itself.
