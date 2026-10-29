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

| Variable                     | Meaning                            | Default |
| ---------------------------- | ---------------------------------- | ------- |
| `VIDEO_CATALOG_CORS_ORIGINS` | Allowed browser origins, JSON list | `[]`    |
