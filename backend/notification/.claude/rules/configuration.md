---
paths:
  - "src/notification/settings.py"
  - "compose.yml"
  - ".env.example"
  - "Dockerfile"
  - "src/notification/bootstrap.py"
---

# Configuration

Environment variables with the `NOTIFICATION_` prefix, read once into `Settings` (`src/notification/settings.py`). Locally mise loads `.env` (git-ignored); `.env.example` lists every variable. Put a JSON value in single quotes (`NOTIFICATION_CORS_ORIGINS='["http://localhost:5173"]'`): mise removes the double quotes inside an unquoted value, and the JSON breaks.

| Variable                    | Meaning                            | Default |
| --------------------------- | ---------------------------------- | ------- |
| `NOTIFICATION_CORS_ORIGINS` | Allowed browser origins, JSON list | `[]`    |

| Variable                               | Meaning                                                                                           | Default       |
| -------------------------------------- | ------------------------------------------------------------------------------------------------- | ------------- |
| `NOTIFICATION_DATABASE_URL`            | SQLAlchemy URL of the service's Postgres (the stream)                                             | required      |
| `NOTIFICATION_JWKS_URL`                | The keys of `auth` (`<auth>/.well-known/jwks.json`)                                               | required      |
| `NOTIFICATION_JWT_ISSUER`              | The `iss` the tokens must have                                                                    | `mytube-auth` |
| `NOTIFICATION_JWT_AUDIENCE`            | The `aud` the tokens must have (the `AUTH_JWT_AUDIENCE` of `auth`)                                | `mytube`      |
| `NOTIFICATION_STREAM_WAIT_SECONDS`     | The longest an open stream waits for the wake-up of a new entry before it looks anyway            | `10.0`        |
| `NOTIFICATION_STREAM_MAX_SECONDS`      | How long a stream stays open before the server ends it (the client reconnects with a fresh token) | `600.0`       |
| `NOTIFICATION_MAX_STREAMS_PER_ACCOUNT` | Streams one account may have open at once in a process; the next is a 429                         | `5`           |

The consumer has its own settings, `ConsumerSettings`:

| Variable                                                   | Meaning                                                                                           | Default                           |
| ---------------------------------------------------------- | ------------------------------------------------------------------------------------------------- | --------------------------------- |
| `NOTIFICATION_DATABASE_URL`                                | SQLAlchemy URL of the service's Postgres, driver psycopg                                          | required                          |
| `NOTIFICATION_KAFKA_BOOTSTRAP_SERVERS`                     | `host:port` of Kafka                                                                              | required                          |
| `NOTIFICATION_SCHEMA_REGISTRY_URL`                         | Schema Registry                                                                                   | required                          |
| `NOTIFICATION_CONSUMER_GROUP`                              | The consumer group                                                                                | `notification`                    |
| `NOTIFICATION_SMTP_HOST`                                   | The mail server (`mailpit` in Compose)                                                            | required                          |
| `NOTIFICATION_SMTP_PORT`                                   | Its SMTP port                                                                                     | `1025`                            |
| `NOTIFICATION_SMTP_SECURITY`                               | `none` (Mailpit), `starttls` (port 587) or `tls` (port 465)                                       | `none`                            |
| `NOTIFICATION_SMTP_USERNAME`, `NOTIFICATION_SMTP_PASSWORD` | The login to the mail server; both or neither, and only with a security (never sent in the clear) | not set                           |
| `NOTIFICATION_MAIL_FROM`                                   | The sender of the emails                                                                          | `my-tube <noreply@my-tube.local>` |
| `NOTIFICATION_AUTH_URL`                                    | `auth`, asked for the address of an author (0045)                                                 | required                          |
| `NOTIFICATION_AUTH_CLIENT_ID`                              | The client id of the service in `auth`                                                            | `notification`                    |
| `NOTIFICATION_AUTH_CLIENT_SECRET`                          | Its secret (`auth` keeps the hash, `AUTH_SERVICE_CLIENTS`)                                        | required                          |
| `NOTIFICATION_RETENTION`                                   | How long the entries of the inbox are kept (ISO 8601 or seconds)                                  | 30 days                           |
| `NOTIFICATION_CLEANUP_INTERVAL`                            | How often the old entries are deleted                                                             | 1 hour                            |

The password of the database is `NOTIFICATION_DB_PASSWORD` in the `.env` at the root of the repository (Compose reads it). The Postgres is published on `localhost:5436`, Mailpit on `localhost:1025` (SMTP) and `localhost:8025` (the mailbox in the browser and its API).
