# 0007. Hexagonal architecture in every Python service

**Status:** accepted · **Date:** 2026-10-02

## Context

We want to learn DDD and TDD. TDD requires domain logic to be testable without a database or frameworks.

## Options

- Classic layered architecture — business logic depends on the data access layer.
- Hexagonal (ports & adapters) — dependencies point inward, the core declares ports, adapters implement them.
- Hexagonal only in services with a rich domain.

## Decision

Hexagonal architecture is a single standard for every Python service: `domain`, `application`, `adapters/inbound`, `adapters/outbound`. The dependency rule is enforced by a linter in CI.

## Consequences

- The core is tested with in-memory port implementations.
- Swapping infrastructure (MinIO → Cloud Storage, RabbitMQ → share groups) touches only adapters.
- Thin services (`auth`, `user`) have the same structure but a thin domain layer, without unnecessary ceremony.
