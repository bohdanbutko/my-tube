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

| Variable            | Meaning                            | Default |
| ------------------- | ---------------------------------- | ------- |
| `USER_CORS_ORIGINS` | Allowed browser origins, JSON list | `[]`    |
