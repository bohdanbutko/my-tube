---
paths:
  - "src/settings.rs"
  - "compose.yml"
  - ".env.example"
  - "Dockerfile"
---

# Configuration

Environment variables with the `VIDEO_STREAMING_` prefix, read once at the start into `Settings` (`src/settings.rs`; a value that makes no sense stops the start and names the variable). Locally mise loads `.env` (git-ignored); `.env.example` lists every variable. Put a JSON value in single quotes: mise removes the double quotes inside an unquoted value.

| Variable                                 | Meaning                                                                          | Default                |
| ---------------------------------------- | -------------------------------------------------------------------------------- | ---------------------- |
| `VIDEO_STREAMING_BIND_ADDRESS`           | Address and port the server listens on                                           | `0.0.0.0:8000`         |
| `VIDEO_STREAMING_CORS_ORIGINS`           | Allowed browser origins, JSON list                                               | `[]`                   |
| `VIDEO_STREAMING_JWKS_URL`               | The keys of `auth` (`<auth>/.well-known/jwks.json`)                              | required               |
| `VIDEO_STREAMING_JWT_ISSUER`             | The `iss` the tokens must have (the `AUTH_JWT_ISSUER` of `auth`)                 | `mytube-auth`          |
| `VIDEO_STREAMING_JWT_AUDIENCE`           | The `aud` the tokens must have (the `AUTH_JWT_AUDIENCE` of `auth`)               | `mytube`               |
| `VIDEO_STREAMING_STORAGE_ENDPOINT`       | The object storage as the service reaches it                                     | required               |
| `VIDEO_STREAMING_STORAGE_ACCESS_KEY`     | Access key of the storage (its own, read only; the same name in the root `.env`) | required               |
| `VIDEO_STREAMING_STORAGE_SECRET_KEY`     | Secret key of the storage; never printed (`Secret`)                              | required               |
| `VIDEO_STREAMING_BUCKETS`                | The buckets that are served, JSON list                                           | `["processed-videos"]` |
| `VIDEO_STREAMING_MAX_STREAMS`            | How many files are sent at once; the next request gets a 503                     | `256`                  |
| `VIDEO_STREAMING_STREAM_TIMEOUT_SECONDS` | The longest time of one response; a slower one is cut off                        | `300`                  |

The export of the spans is configured by the standard variables, read by `telemetry::init` (`rules/observability.md`): `OTEL_SERVICE_NAME` (default `video-streaming`) and `OTEL_EXPORTER_OTLP_ENDPOINT` (in Compose `http://otel-collector:4318`; without it the spans are not exported and the logs stay).

In Compose the service listens on host port 8006. Logs are JSON on stdout; the level is `RUST_LOG` (default `info`).
