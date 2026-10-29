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
