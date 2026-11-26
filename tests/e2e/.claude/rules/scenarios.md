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
- **`specs/resilience.spec.ts` (E11-S4, `mise run resilience`):** a separate Playwright project, because the scenarios stop containers of the stack (`support/stack.ts` runs `docker compose`); `mise run e2e` skips it. (1) The transcoding worker is down: the job waits in the queue and the video is ready, and the author is emailed once, when the worker is back. (2) Kafka is down: the upload is accepted, the events wait in the outbox (`mytube_outbox_unpublished` in Prometheus is at least 1; the catalog knows nothing of the video meanwhile), and when Kafka is back the video is ready and the author is emailed once. (3) The events are delivered again: both consumers read every topic again from its first event (offsets reset to the earliest); nobody is emailed twice (the mailbox has the same number of emails) and no video is made twice. Each scenario puts the stack right in a `finally`. Not in CI.
- **`specs/account.spec.ts` (E10-S9, E3-S6):** a user who forgot the password asks for a link, finds it in Mailpit, sets a new password (the old one no longer works, and the same link does not work twice); and a user changes the email and then the password on the account page (the old email is gone, the password change signs the user out).
- **`specs/profile.spec.ts` (E10-S8):** a user waits for the profile that the sign-up made, sets a name and a bio, sends a picture straight to the storage (a real PNG through RustFS), reloads and finds all of it, and the picture is in the header.
- **`specs/feed.spec.ts` ends with an edit:** the author changes the title on the page of the video, and the page and the feed show the new one (E6-S5).
