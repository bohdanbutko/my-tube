---
paths:
  - "src/auth/outbox_publisher.py"
  - "src/auth/adapters/outbound/postgres/events.py"
  - "src/auth/domain/events.py"
  - "schemas/**"
---

# Events out

A sign-up writes `UserRegistered` to the outbox in the same transaction. The container `auth-outbox-publisher` (`python -m auth.outbox_publisher`) publishes it to `identity-events` with the Avro schema in `schemas/identity-events/`.

Publishes through the outbox: `identity-events` (`UserRegistered` now, `UserEmailChanged` planned), `password-resets` (`PasswordResetRequested`). Consumes nothing.
