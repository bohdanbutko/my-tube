# Flow: video upload

**Services:** frontend, video_uploading · **Phase:** P2 · **Stories:** E4-S1, E4-S2, E10-S3

## Steps

1. The client sends the video title and description to `video_uploading` (with a JWT).
2. `video_uploading` creates a `video_id` and issues a presigned URL.
3. The client uploads the file directly to object storage, showing progress.
4. The client confirms that the upload is complete.
5. `video_uploading` checks that the file exists in storage and publishes `VideoUploaded` (id, author, title, description, raw file path) to `video-uploads` through the outbox.

## Notes

- The file never passes through the service — see `architecture/cloud-ready.md` and `architecture/security.md`.
- A confirmation without a file is rejected. A repeated confirmation does not produce a second event.
- Next: `video-processing.md` and `video-catalog.md`.
