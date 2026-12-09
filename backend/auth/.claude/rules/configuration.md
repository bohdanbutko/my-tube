---
paths:
  - "src/auth/settings.py"
  - "compose.yml"
  - ".env.example"
  - "Dockerfile"
  - "src/auth/bootstrap.py"
---

# Configuration

Environment variables with the `AUTH_` prefix, read once into `Settings` (`src/auth/settings.py`). Locally mise loads `.env` (git-ignored); `.env.example` lists every variable. Put a JSON value in single quotes (`AUTH_CORS_ORIGINS='["http://localhost:5173"]'`): mise removes the double quotes inside an unquoted value, and the JSON breaks.

| Variable                                | Meaning                                                                                                                                                                                | Default                                |
| --------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------- |
| `AUTH_CORS_ORIGINS`                     | Allowed browser origins, JSON list                                                                                                                                                     | `[]`                                   |
| `AUTH_DATABASE_URL`                     | SQLAlchemy URL of the service's Postgres, driver psycopg                                                                                                                               | required                               |
| `AUTH_JWT_PRIVATE_KEY_FILE`             | PEM file with the ES256 (P-256) signing key; in Compose a file secret                                                                                                                  | required                               |
| `AUTH_JWT_ISSUER`                       | `iss` of the access tokens                                                                                                                                                             | `mytube-auth`                          |
| `AUTH_JWT_AUDIENCE`                     | `aud` of the access tokens: who they are meant for (the services check it)                                                                                                             | `mytube`                               |
| `AUTH_SERVICE_CLIENTS`                  | The services that may ask for a service token (0045): JSON from a client id to the SHA-256 of its secret (`python -c "import hashlib;print(hashlib.sha256(b'<secret>').hexdigest())"`) | `{}`                                   |
| `AUTH_ACCESS_TOKEN_LIFETIME`            | Access token lifetime (seconds or ISO 8601)                                                                                                                                            | 15 minutes                             |
| `AUTH_REFRESH_GRACE`                    | After a refresh the old token still gets a pair of its own for this long: a second tab that sent the same cookie, not a theft (I-50)                                                   | 10 seconds                             |
| `AUTH_REFRESH_TOKEN_LIFETIME`           | Refresh token and cookie lifetime                                                                                                                                                      | 30 days                                |
| `AUTH_COOKIE_SECURE`                    | `Secure` flag of the refresh cookie; `false` only for plain-HTTP development                                                                                                           | `true`                                 |
| `AUTH_PASSWORD_RESET_URL`               | The page of the client that sets a new password; the emailed link is this address with `?token=<secret>`                                                                               | `http://localhost:5173/reset-password` |
| `AUTH_PASSWORD_RESET_LIFETIME`          | How long a link works (once)                                                                                                                                                           | `30 minutes`                           |
| `AUTH_LOGIN_MAX_FAILURES_PER_EMAIL`     | Wrong passwords for one email within the window before it is locked (E14-S3)                                                                                                           | `5`                                    |
| `AUTH_LOGIN_MAX_FAILURES_PER_ADDRESS`   | Failed logins from one address before it is locked                                                                                                                                     | `30`                                   |
| `AUTH_SIGNUP_MAX_PER_ADDRESS`           | Sign-up attempts from one address before it is locked (Compose and the cluster set `1000` for e2e)                                                                                     | `20`                                   |
| `AUTH_REFRESH_MAX_FAILURES_PER_ADDRESS` | Refreshes with a token that does not work, from one address                                                                                                                            | `30`                                   |
| `AUTH_ATTEMPT_WINDOW`                   | The period in which the attempts are counted                                                                                                                                           | `15 minutes`                           |
| `AUTH_ATTEMPT_CLEANUP_INTERVAL`         | How often the counters whose window and lock are over are deleted (a task of the service; I-51)                                                                                        | `1 hour`                               |
| `AUTH_TOKEN_CLEANUP_INTERVAL`           | How often the refresh tokens and the reset links whose time is over are deleted (a task of the service)                                                                                | `1 hour`                               |
| `AUTH_PASSWORD_CHECK_MAX_FAILURES`      | Wrong current passwords for one account within the window, on `/account/password` and `/account/email` together, before it is locked (429)                                             | `5`                                    |
| `AUTH_PASSWORD_RESET_MAX_PER_ADDRESS`   | Requests for a link from one address within the window before it gets a 429 (Compose and the cluster set `1000` for e2e)                                                               | `10`                                   |
| `AUTH_PASSWORD_RESET_MAX_PER_EMAIL`     | Links made for one email within the window; the later requests are dropped without a word (still 202)                                                                                  | `3`                                    |
| `AUTH_ATTEMPT_LOCKOUT`                  | How long a locked email or address is refused (`429` with `Retry-After`)                                                                                                               | `15 minutes`                           |

**The address of a client** (what every limit "by address" counts) is the address of the connection, unless the connection comes from a proxy that uvicorn is told to trust: then it is the address the proxy forwards in `X-Forwarded-For`. Behind an ingress or a load balancer set `FORWARDED_ALLOW_IPS` (read by uvicorn, not by `Settings`) to the addresses of the proxies, and only those: with `*` any client could write its own address in the header and never be limited. Without it the default is `127.0.0.1`, so every user behind a proxy would share one address and one limit. `tests/integration/test_client_address.py` shows what the limits see in each case. Compose and the local cluster have no proxy in front of `auth`, so they set nothing.

OpenTelemetry is configured by the standard variables, read by the SDK and not by `Settings`: `OTEL_SERVICE_NAME` (`auth`) and `OTEL_EXPORTER_OTLP_ENDPOINT` (the collector: `http://localhost:4318` when run on the host, `http://otel-collector:4318` in Compose, set in `compose.yml`). The tests set `OTEL_SDK_DISABLED=true`.

The outbox publisher has its own settings, read in `PublisherSettings`: `AUTH_DATABASE_URL`, `AUTH_KAFKA_BOOTSTRAP_SERVERS`, `AUTH_SCHEMA_REGISTRY_URL`, and `AUTH_SCHEMAS_DIR` (default `schemas`). The schemas of the events are registered by `mise run schemas-register` from the repository root (done by `stack:up`).
