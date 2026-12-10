---
paths:
  - "src/video_catalog/settings.py"
  - "compose.yml"
  - ".env.example"
  - "Dockerfile"
  - "src/video_catalog/bootstrap.py"
---

# Configuration

Environment variables with the `VIDEO_CATALOG_` prefix, read once into `Settings` (`src/video_catalog/settings.py`). Locally mise loads `.env` (git-ignored); `.env.example` lists every variable. Put a JSON value in single quotes (`VIDEO_CATALOG_CORS_ORIGINS='["http://localhost:5173"]'`): mise removes the double quotes inside an unquoted value, and the JSON breaks.

| Variable                     | Meaning                                                              | Default       |
| ---------------------------- | -------------------------------------------------------------------- | ------------- |
| `VIDEO_CATALOG_CORS_ORIGINS` | Allowed browser origins, JSON list                                   | `[]`          |
| `VIDEO_CATALOG_DATABASE_URL` | SQLAlchemy URL of the service's Postgres, driver psycopg             | required      |
| `VIDEO_CATALOG_JWKS_URL`     | The keys of `auth` (`<auth>/.well-known/jwks.json`), for "my videos" | required      |
| `VIDEO_CATALOG_JWT_ISSUER`   | The `iss` the tokens must have (the `AUTH_JWT_ISSUER` of `auth`)     | `mytube-auth` |
| `VIDEO_CATALOG_JWT_AUDIENCE` | The `aud` the tokens must have (the `AUTH_JWT_AUDIENCE` of `auth`)   | `mytube`      |

The consumer has its own settings, `ConsumerSettings`: `VIDEO_CATALOG_DATABASE_URL`, `VIDEO_CATALOG_KAFKA_BOOTSTRAP_SERVERS`, `VIDEO_CATALOG_SCHEMA_REGISTRY_URL`, and `VIDEO_CATALOG_CONSUMER_GROUP` (default `video-catalog`).

The password of the database is `VIDEO_CATALOG_DB_PASSWORD` in the `.env` at the root of the repository (Compose reads it). The Postgres is published on `localhost:5435`.
