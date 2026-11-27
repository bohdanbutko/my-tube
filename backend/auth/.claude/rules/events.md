---
paths:
  - "src/auth/outbox_publisher.py"
  - "src/auth/adapters/outbound/postgres/events.py"
  - "src/auth/domain/events.py"
  - "schemas/**"
---

# Events out

A sign-up writes `UserRegistered` to the outbox in the same transaction. The container `auth-outbox-publisher` (`python -m auth.outbox_publisher`) publishes it to `identity-events` with the Avro schema in `schemas/identity-events/`. The events of this topic carry **no address** (E14-S2, 0045): the field `email` stays in the schemas with the default `""` and is always empty, and it stays there for good: the registry is `FULL_TRANSITIVE`, which checks every version since the first, and the first versions had the field without a default, so a version without it is refused (the lesson of 0045). A consumer that needs an address asks `auth` with a service token.

A change of the email (`POST /account/email`) writes `UserEmailChanged` (`user_id` only) to the outbox in the same transaction as the change; the topic is the same, the key is the user id, so the events of one user stay in order. Nobody reads it yet; it is the signal for a service that keeps something derived from the address.

A request for a new password (`POST /password-reset`, for an account that exists) writes `PasswordResetRequested` (`user_id` and `reset_link`; the field `email` is empty and stays, as above; the page of the client with `?token=<secret>`) to the outbox, topic `password-resets`, key the user id. The secret goes through Kafka, so the topic keeps its messages for an hour (`infra/kafka/topics.yml`, `architecture/security.md`), and only `notification` reads it.

Publishes through the outbox: `identity-events` (`UserRegistered`, `UserEmailChanged`), `password-resets` (`PasswordResetRequested`). Consumes nothing.
