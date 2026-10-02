---
paths:
  - "backend/*/src/*/domain/**"
  - "backend/*/src/*/application/**"
---

# Service core: domain and application

- `domain` does not import `application`, `adapters`, or frameworks (FastAPI, SQLAlchemy, Kafka, RabbitMQ, or MinIO clients).
- `application` does not import `adapters`. External dependencies are reached only through ports declared here.
- Domain logic is written with TDD: test first, then implementation, then refactoring. Core tests use no database and no mocks — only in-memory port implementations.
- Invariants are enforced inside the aggregate, not in a use case or an adapter.
- In thin services (`auth`, `user`) the domain layer stays thin: do not add tactical DDD patterns without a real reason.

More: `.claude/architecture/hexagonal.md`, `.claude/architecture/testing.md`.
