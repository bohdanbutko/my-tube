---
paths:
  - "src/mytube_common/http/**"
  - "src/mytube_common/outbox/events.py"
  - "src/mytube_common/testing/auth.py"
---

# What every HTTP service has the same (0.8.0)

`mytube_common.http` holds helpers, not endpoints: the code the services had copied from one another, which a service uses in its composition root and keeps no copy of. The endpoints (`/health`, `/ready`, `/uploads`, ...) are the service's own, each in its own router, as they are its API.

- **`database_is_up(engine)`**: the check a service's `/ready` usually makes (`SELECT 1`, false on any SQLAlchemy error). A service with more dependencies (the broker of `video_processing`) writes its own `is_ready` that calls it.
- **`create_current_account(verifier)`**: the FastAPI dependency that gives the `Principal` of the access token. A missing, expired, or forged token is a 401 with `WWW-Authenticate: Bearer`; keys of auth that cannot be had are a 503. The bearer scheme is also what puts "needs a token" into the OpenAPI document.
- **`invalid_field(field, message)`**: the 422 for a field of the body that the domain refused, in the shape of the validation errors of FastAPI (`loc`, `msg`, `type`). **`register_validation_error_handler(app)`** makes the 422 of the framework itself never repeat what the client sent (`input`), as that may be a password.
- **`outbox.OutboxEvents[Event]`**: what a unit of work collects before its commit writes the events to the outbox (`add`, `collected`).
- **`testing.auth`**: a fake `auth` for the tests of a service that verifies tokens: `SigningKey` (`token(account_id)`), `FakeAuth` (the JWKS endpoint that counts calls and can be `down`), `verifier_with(*keys)`, and `Clock`. The issuer is `mytube-auth`, the default of the services.

`fastapi` is a dependency of the library from 0.8.0 (every service already has it).
