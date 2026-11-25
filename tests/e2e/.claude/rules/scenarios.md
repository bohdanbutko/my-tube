---
paths:
  - "specs/**"
  - "playwright.config.ts"
---

# Scenarios and the stack

- Playwright starts the dev server of the web client itself (`webServer` in `playwright.config.ts`, `mise run dev` in `frontend/web`) and uses one that is already running on 5173. The address of auth is set there (`http://localhost:8000`).
- The stack keeps its data between runs, so a test makes its own data (an email with the time in it) and never relies on an empty database.
- Scenarios so far (`specs/`): sign up, keep the session over a reload, sign out, a wrong password, sign in (`auth.spec.ts`); upload of a 20 MB file in two parts from the browser straight to the storage (`upload.spec.ts`, it needs the CORS rule of the bucket from `mise run storage-buckets`). A video that is uploaded goes the whole way and shows up in the feed with its preview, and has a page (`feed.spec.ts`, with a real 2-second mp4 in `fixtures/`; it needs the worker, the catalog, and the streaming service of the stack). Not in CI yet: it needs the whole stack, which is a job of its own.
- **`specs/feed.spec.ts` also sees the notifications:** after the upload the page of "my videos" gets the toast over the stream (E10-S7), and the email is in Mailpit (`localhost:8025`, E8-S2).
- **`specs/trace.spec.ts` (E11-S1):** an uploaded video has one trace in Tempo (`localhost:3200`) that has a span of each service on its way: the request of the upload, the outbox publishers, the consumer of `video-uploads`, the worker, the catalog, and the notification. The test searches by the service of the last hop and reads the trace; the spans take a few seconds to arrive.
