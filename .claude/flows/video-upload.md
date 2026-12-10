# Flow: video upload

**Services:** frontend, video_uploading · **Phase:** P2 · **Stories:** E4-S1, E4-S2, E10-S3, I-34, I-57

## Steps

1. The client sends the title, description, content type, and size of the file to `video_uploading` (with a JWT).
2. `video_uploading` creates a `video_id` and a multipart upload in the storage, and answers with the size of a part and the number of parts.
3. The client asks for presigned URLs of the parts (in batches), cuts the file, and uploads the parts directly to object storage, several at a time, repeating a part that failed and showing progress. After a drop or a reload it asks which parts the storage already has and sends the rest.
4. The client tells the service that all the parts are uploaded.
5. `video_uploading` lists the parts in the storage, checks that all are there and that their sizes add up to the declared size, completes the upload, and publishes `VideoUploaded` (id, author, title, description, raw file path) to `video-uploads` through the outbox.

## Notes

- The file never passes through the service — see `architecture/cloud-ready.md` and `architecture/security.md`.
- Why in parts and how: decision 0036.
- A confirmation without all the parts is rejected. A repeated confirmation does not produce a second event.
- **Giving up:** the author can cancel an upload that was not sent (`DELETE /uploads/{video_id}`). The storage aborts the parts and the upload is `cancelled`: it no longer counts as open, but it still counts for the day. A sent upload cannot be cancelled (409).
- **Limits:** an account has a few uploads open at once and may start a limited number a day; the next start is a 429.
- **Abandoned uploads:** the parts of an upload that was never confirmed are dropped by the lifecycle rule of the bucket, and the service forgets its record later.
- **Processing again:** the author of a video that failed for a reason that may pass (`retryable` in "my videos") asks `video_uploading` to process it again (`POST /uploads/{video_id}/retry`). The service writes `ProcessingRetryRequested` to `video-uploads` through the outbox; `video_processing` makes a new job, and the catalog follows the result. The number of requests per video in a window is limited.
- Next: `video-processing.md` and `video-catalog.md`.
