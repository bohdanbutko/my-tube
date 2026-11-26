---
paths:
  - "src/config.ts"
  - ".env.example"
---

# Configuration

Variables of the build, read once in `src/config.ts` (a missing one stops the start with a clear message). `.env` is git-ignored, `.env.example` lists every variable.

| Variable                   | Meaning                                  |
| -------------------------- | ---------------------------------------- |
| `VITE_AUTH_URL`            | Address of the `auth` service            |
| `VITE_VIDEO_UPLOADING_URL` | Address of the `video_uploading` service |
| `VITE_VIDEO_CATALOG_URL`   | Address of the `video_catalog` service   |
| `VITE_VIDEO_STREAMING_URL` | Address of the `video_streaming` service |
| `VITE_NOTIFICATION_URL`    | Address of the `notification` service    |
| `VITE_USER_URL`            | Address of the `user` service            |
