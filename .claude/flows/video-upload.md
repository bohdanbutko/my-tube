# Flow: video upload

**Services:** frontend, video_uploading · **Phase:** P2 · **Stories:** E4-S1, E4-S2, E10-S3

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
- Next: `video-processing.md` and `video-catalog.md`.
