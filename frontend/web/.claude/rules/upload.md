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
- Since I-49 the upload is not a page but a tile of "my videos" (`/my-videos`): the first tile is a plus that opens `UploadDialog.tsx` (title, description, a file). The dialog hands the file to `pending-uploads.ts` and closes; the store (zustand, kept in `localStorage` as `pending-uploads`) runs `uploadVideo` in the background, so the upload goes on when the user leaves the page. `PendingTile.tsx` shows its state (`uploading` with the bar and Cancel, `interrupted` with Try again, `sent` as "Processing", `refused` with the reason of the service). The file and the way to stop it are only in memory: after a reload a cut upload has a tile that asks to choose the same file again with the plus (the record of `upload-record.ts` makes it go on from the missing parts). A `sent` tile is dropped when the service lists its video, or after a day (`reconcile`); while one waits the list is asked again every 3 s, and it is asked at once when an upload ends. While a file is on its way the browser asks to confirm a reload or a close (`use-warn-while-uploading.ts`, in `AppLayout`): they cut the upload. A failed video has "Upload again", which opens the dialog with its title, and, when the catalog says `retryable`, "Process again" (I-34): `retries.ts` asks `POST /uploads/{id}/retry` of `video_uploading`, the card says "Processing" at once (the list may still say `failed` while the catalog reads the request) and the list is asked again every 3 s until it shows the result; a second failure shows the failure and the button again.
- The tests fake both the service and the storage with one state (`tests/mocks/uploading.ts`: parts, failures, a part held in the air, the CORS answer of the bucket), so they follow a file from the first PUT to the confirmation.
