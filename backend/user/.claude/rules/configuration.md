---
paths:
  - "src/user/settings.py"
  - "compose.yml"
  - ".env.example"
  - "Dockerfile"
  - "src/user/bootstrap.py"
---

# Configuration

Environment variables with the `USER_` prefix, read once into `Settings` (`src/user/settings.py`). Locally mise loads `.env` (git-ignored); `.env.example` lists every variable. Put a JSON value in single quotes (`USER_CORS_ORIGINS='["http://localhost:5173"]'`): mise removes the double quotes inside an unquoted value, and the JSON breaks.

| Variable                                              | Meaning                                                                                  | Default       |
| ----------------------------------------------------- | ---------------------------------------------------------------------------------------- | ------------- |
| `USER_CORS_ORIGINS`                                   | Allowed browser origins, JSON list                                                       | `[]`          |
| `USER_DATABASE_URL`                                   | SQLAlchemy URL of the service's Postgres, driver psycopg                                 | required      |
| `USER_JWKS_URL`                                       | The keys of `auth` (`<auth>/.well-known/jwks.json`), to check who edits a profile        | required      |
| `USER_JWT_ISSUER`                                     | The `iss` the tokens must have                                                           | `mytube-auth` |
| `USER_JWT_AUDIENCE`                                   | The `aud` the tokens must have (the `AUTH_JWT_AUDIENCE` of `auth`)                       | `mytube`      |
| `USER_STORAGE_ENDPOINT`                               | The object storage the service calls (`HEAD` of a picture)                               | required      |
| `USER_STORAGE_PUBLIC_ENDPOINT`                        | The address of the storage the browser reaches; the upload URLs are made for it          | the endpoint  |
| `USER_STORAGE_ACCESS_KEY` / `USER_STORAGE_SECRET_KEY` | The keys of the storage (its own, for `avatars` only; the same names in the root `.env`) | required      |
| `USER_STORAGE_BUCKET`                                 | The bucket of the avatars                                                                | `avatars`     |

The consumer has its own settings, `ConsumerSettings`: `USER_DATABASE_URL`, `USER_KAFKA_BOOTSTRAP_SERVERS`, `USER_SCHEMA_REGISTRY_URL`, and `USER_CONSUMER_GROUP` (default `user`). The password of the database is `USER_DB_PASSWORD` in the `.env` at the root of the repository (Compose reads it); the Postgres is published on `localhost:5437`.
