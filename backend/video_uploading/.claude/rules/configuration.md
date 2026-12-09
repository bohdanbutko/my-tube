---
paths:
  - "src/video_uploading/settings.py"
  - "compose.yml"
  - ".env.example"
  - "Dockerfile"
  - "src/video_uploading/bootstrap.py"
---

# Configuration

Environment variables with the `VIDEO_UPLOADING_` prefix, read once into `Settings` (`src/video_uploading/settings.py`). Locally mise loads `.env` (git-ignored); `.env.example` lists every variable. Put a JSON value in single quotes (`VIDEO_UPLOADING_CORS_ORIGINS='["http://localhost:5173"]'`): mise removes the double quotes inside an unquoted value, and the JSON breaks.

| Variable                                  | Meaning                                                                                                                    | Default                                      |
| ----------------------------------------- | -------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------- |
| `VIDEO_UPLOADING_CORS_ORIGINS`            | Allowed browser origins, JSON list                                                                                         | `[]`                                         |
| `VIDEO_UPLOADING_DATABASE_URL`            | SQLAlchemy URL of the service's Postgres, driver psycopg                                                                   | required                                     |
| `VIDEO_UPLOADING_JWKS_URL`                | The JWKS of `auth` (`<auth>/.well-known/jwks.json`)                                                                        | required                                     |
| `VIDEO_UPLOADING_JWT_ISSUER`              | The `iss` that the tokens must have (the `AUTH_JWT_ISSUER` of `auth`)                                                      | `mytube-auth`                                |
| `VIDEO_UPLOADING_JWT_AUDIENCE`            | The `aud` the tokens must have (the `AUTH_JWT_AUDIENCE` of `auth`)                                                         | `mytube`                                     |
| `VIDEO_UPLOADING_STORAGE_ENDPOINT`        | The object storage as the service reaches it                                                                               | required                                     |
| `VIDEO_UPLOADING_STORAGE_PUBLIC_ENDPOINT` | The storage as the browser reaches it (the URLs are signed for it)                                                         | the storage endpoint                         |
| `VIDEO_UPLOADING_STORAGE_ACCESS_KEY`      | Access key of the storage                                                                                                  | required                                     |
| `VIDEO_UPLOADING_STORAGE_SECRET_KEY`      | Secret key of the storage                                                                                                  | required                                     |
| `VIDEO_UPLOADING_STORAGE_BUCKET`          | Bucket of the raw files                                                                                                    | `raw-videos`                                 |
| `VIDEO_UPLOADING_MAX_UPLOAD_SIZE`         | The largest file, in bytes                                                                                                 | 20 GiB                                       |
| `VIDEO_UPLOADING_PART_SIZE`               | The size of a part, in bytes (at least 5 MiB, the rule of S3)                                                              | 16 MiB                                       |
| `VIDEO_UPLOADING_CONTENT_TYPES`           | The accepted types of file, JSON list                                                                                      | `video/mp4`, `video/webm`, `video/quicktime` |
| `VIDEO_UPLOADING_MAX_PARTS_PER_REQUEST`   | How many URLs of parts one request may ask for                                                                             | 100                                          |
| `VIDEO_UPLOADING_PART_URL_LIFETIME`       | How long a URL of a part works                                                                                             | 1 hour                                       |
| `VIDEO_UPLOADING_MAX_OPEN_UPLOADS`        | Uploads of one account that are started and not yet sent; the next start is a 429 (I-57)                                   | 5                                            |
| `VIDEO_UPLOADING_MAX_UPLOADS_PER_DAY`     | Uploads one account may start within a day; the next start is a 429                                                        | 50                                           |
| `VIDEO_UPLOADING_MAX_RETRY_REQUESTS`      | How many times the processing of one video may be asked for again within the window; the next request is a 429             | 5                                            |
| `VIDEO_UPLOADING_RETRY_WINDOW`            | The window of that limit; it starts again when the last request is older                                                   | 1 day                                        |
| `VIDEO_UPLOADING_ABANDONED_UPLOAD_AGE`    | How old an unconfirmed (or cancelled) upload must be before its record is deleted (the bucket drops its parts after a day) | 2 days                                       |
| `VIDEO_UPLOADING_OPEN_UPLOAD_AGE`         | An upload open for longer has lost its parts in the storage and takes no place of `MAX_OPEN_UPLOADS`                       | 1 day                                        |
| `VIDEO_UPLOADING_CLEANUP_INTERVAL`        | How often the task of the service looks for such records (I-05)                                                            | 1 hour                                       |

The password of the database is `VIDEO_UPLOADING_DB_PASSWORD` in the `.env` at the root of the repository (Compose reads it); the Postgres is published on `localhost:5433` (`auth` has 5432).

- Observability as in `auth`: `setup_observability(app)` (traces to the collector, JSON logs with `trace_id`), `OTEL_SERVICE_NAME` and `OTEL_EXPORTER_OTLP_ENDPOINT` in `compose.yml`; the tests set `OTEL_SDK_DISABLED=true`. The publisher sets up its logs itself.
- Every duration (`PART_URL_LIFETIME`, `RETRY_WINDOW`, `ABANDONED_UPLOAD_AGE`, `CLEANUP_INTERVAL`, `OPEN_UPLOAD_AGE`) must be positive: a window of zero would silently switch off the limit it is the window of, so the service does not start.
