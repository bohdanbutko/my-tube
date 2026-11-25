---
paths:
  - "src/auth/outbox_publisher.py"
  - "src/auth/adapters/outbound/postgres/events.py"
  - "src/auth/domain/events.py"
  - "schemas/**"
---

# Events out

A sign-up writes `UserRegistered` to the outbox in the same transaction. The container `auth-outbox-publisher` (`python -m auth.outbox_publisher`) publishes it to `identity-events` with the Avro schema in `schemas/identity-events/`.

A change of the email (`POST /account/email`) writes `UserEmailChanged` (`user_id`, and `email`, the **new** address) to the outbox in the same transaction as the change; the topic is the same, the key is the user id, so the events of one user stay in order, and the consumers (`notification`, E8-S5) take the address as they do from `UserRegistered`.

Publishes through the outbox: `identity-events` (`UserRegistered`, `UserEmailChanged`), `password-resets` (`PasswordResetRequested`, planned). Consumes nothing.
