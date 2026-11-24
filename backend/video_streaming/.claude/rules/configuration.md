---
paths:
  - "src/settings.rs"
  - "compose.yml"
  - ".env.example"
  - "Dockerfile"
---

# Configuration

Environment variables with the `VIDEO_STREAMING_` prefix, read once at the start into `Settings` (`src/settings.rs`; a value that makes no sense stops the start and names the variable). Locally mise loads `.env` (git-ignored); `.env.example` lists every variable. Put a JSON value in single quotes: mise removes the double quotes inside an unquoted value.

| Variable                       | Meaning                                | Default        |
| ------------------------------ | -------------------------------------- | -------------- |
| `VIDEO_STREAMING_BIND_ADDRESS` | Address and port the server listens on | `0.0.0.0:8000` |
| `VIDEO_STREAMING_CORS_ORIGINS` | Allowed browser origins, JSON list     | `[]`           |

In Compose the service listens on host port 8006. Logs are JSON on stdout; the level is `RUST_LOG` (default `info`).
