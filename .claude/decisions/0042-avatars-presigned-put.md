# 0042. Avatars: one presigned PUT, a confirmation, and the files served by `video_streaming`

**Status:** accepted · **Date:** 2026-11-26

## Context

A user sets a picture for their profile (E9-S3). Videos already go to the storage straight from the browser with presigned URLs (0036), and the files come back through `video_streaming` with the access token (0039). A picture is small (at most 2 MiB), so the multipart upload of a video is more than it needs.

## Options

- **Through the service** (the browser sends the picture to `user`). Simple, but every byte passes the service and its limits, and it is a second way to receive files.
- **Presigned POST with a policy.** The storage checks the size and the kind itself, but not every S3-compatible storage supports a policy the same way.
- **Presigned PUT that signs the length and the kind**, then a confirmation call.

## Decision

- `POST /profile/avatar` checks the kind (`image/jpeg`, `image/png`, `image/webp`) and the size (up to 2 MiB) and returns a URL for one `PUT` of **exactly** that length and kind (10 minutes), with the key `<user_id>/<uuid7>`. The storage refuses a file that differs from what was signed, so the limits are kept by the storage, not by trust in the client.
- `POST /profile/avatar/confirm` takes the key, checks that it is under the user's own folder and that the object is there and within the limit (`HEAD`), and only then saves it as the avatar of the profile. Nothing is saved before; a picture that was never confirmed is just an object nobody points to.
- The avatar is read like a preview: `GET /files/avatars/<key>` of `video_streaming` with the token (the bucket was added to its list). The bucket `avatars` has a CORS rule for the web client, like `raw-videos`.

## Consequences

- An old picture stays in the storage after a new one is confirmed (a cleanup is a later improvement).
- The service signs for `USER_STORAGE_PUBLIC_ENDPOINT`, the address the browser reaches; it calls `USER_STORAGE_ENDPOINT` itself.
- The picture is not checked to be a real image: only the declared kind. The client shows it in an `img`, which does not run it.
