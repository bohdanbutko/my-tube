---
paths:
  - "src/features/upload/**"
  - "tests/mocks/uploading.ts"
  - "tests/features/upload/**"
---

# The upload of a video

E10-S3, decision 0036. `src/features/upload/`:

- `upload.ts` is the logic and never throws (how it ended is the result: `ok`, `invalid-input` with the fields, `interrupted`, `cancelled`). It starts the upload, signs the URLs of the parts in batches, sends the parts straight to the storage (3 at a time, each part up to 3 tries; a 403 means the URL has expired, so it asks for a new one), and confirms. If the confirmation names missing parts it sends them and confirms again (up to 3 times).
- It goes on after a reload or a drop: the id of the upload is kept in `localStorage` by the name, size, and time of change of the file (`upload-record.ts`); the next call asks the service which parts the storage has (`GET /uploads/{id}`) and sends only the rest. A service that no longer knows the upload (it expired) means a new one is started. The record is dropped when the upload is confirmed.
- `put-part.ts` sends a part with `XMLHttpRequest`, the only API that tells how much of a body has gone. It sends no `Authorization`: the signed URL is the credential, and the access token must not go to the storage. The browser asks the bucket first (CORS preflight): the rule of the bucket is in `infra/storage/buckets.yml`.
- `UploadPage.tsx` is the form (title, description, a file), the progress bar (`role="progressbar"`, animated by `motion`), Cancel, and Try again. The page keeps the values of the form, so Try again continues the same upload.
- The tests fake both the service and the storage with one state (`tests/mocks/uploading.ts`: parts, failures, a part held in the air, the CORS answer of the bucket), so they follow a file from the first PUT to the confirmation.
