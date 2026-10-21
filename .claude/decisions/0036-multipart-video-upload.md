# 0036. Video upload in parts: S3 multipart with presigned part URLs

**Status:** accepted · **Date:** 2026-10-21

## Context

A video is uploaded by the client straight to object storage with presigned URLs (the file never passes through a service). The first plan was one presigned `PUT` for the whole file. What matters for the choice: a video can be large (YouTube accepts files up to 256 GB), a network that drops in the middle of a large file should cost one part and not the whole file, and one flow for every size is simpler than a flow for small files and another for large ones.

Checked on the local RustFS (1.0.1), not taken from its documentation: presigned `PUT` with a signed `Content-Length` and `Content-Type` (a different length or type is refused with 403); presigned form `POST` with `content-length-range`; multipart upload with presigned `upload_part` URLs (the signed length is enforced for each part), `ListParts`, `CompleteMultipartUpload`, `AbortMultipartUpload`; a part smaller than 5 MiB that is not the last one is refused when the upload is completed (`EntityTooSmall`); the lifecycle rule `AbortIncompleteMultipartUpload`; CORS on the bucket.

## Options

- One presigned `PUT` (a limit of 5 GiB, a drop of the network costs the whole file).
- A presigned form `POST` with `content-length-range` (the limit does not need the size in advance, but the form is more work for the client, and it is a single request as well).
- S3 multipart upload with presigned URLs for the parts.
- The `tus` protocol (a resumable upload through the service or a tus server): the file would pass through a service or need one more component.
- The S3 client: `boto3` with `asyncio.to_thread`, `aiobotocore`, or `aioboto3`.

## Decision

- **Multipart upload for every video**, one flow for any size. The service chooses the size of a part and the client follows it: 16 MiB by default (a setting; at least 5 MiB, the rule of S3), increased to `ceil(size / 10000)` when the file would need more than 10,000 parts (the limit of S3). The largest accepted file is a setting too (20 GiB by default).
- The API of `video_uploading`:
  - `POST /uploads {title, description, content_type, size}` creates the record and the multipart upload in the storage and returns `{video_id, part_size, parts_count}` (E4-S1);
  - `POST /uploads/{video_id}/parts {numbers}` signs the URLs of the parts asked for, in batches, with the exact `Content-Length` of each part signed, so the storage refuses any other size (E4-S1);
  - `GET /uploads/{video_id}` gives the status and the parts the storage already has (`ListParts` is the source of truth), so an upload continues after a drop or a reload (E4-S1);
  - `POST /uploads/{video_id}/complete` (E4-S2): the service does not trust the client with etags, it lists the parts itself, checks that all of them are there and their sizes add up to the declared size, completes the upload, and writes `VideoUploaded` to the outbox. A repeated call is answered from the status and writes no second event; a call without the parts is refused.
- The object key is `{video_id}/source` in the bucket `raw-videos`; no name that came from the user is used in a key. The content type is given when the upload starts.
- The bucket has the CORS rule for the origin of the client and a lifecycle rule that aborts incomplete uploads after a day (`mise run storage-buckets` sets both); records stuck in `started` are cleaned later (E14).
- The service signs with the public address of the storage, the one the browser uses (0022), a setting of its own. The local keys of RustFS are used for now; a key limited to one bucket is a part of the hardening (E14).
- **The S3 client is `boto3`, called with `asyncio.to_thread` in one adapter** (the presigning is local and needs no thread). `aioboto3` was measured and rejected: its last release is from 2025-10-30 and it pins `aiobotocore 2.25.1`, hence `botocore 1.40.61`, three minor versions behind the current `1.43`; it adds 14 packages and a second HTTP stack (`aiohttp` next to `httpx`) for five calls of the client. `aiobotocore` itself is current but pins `botocore` to a window of a few releases. Moving to it later changes one adapter.

## Consequences

- The client (E10-S3) cuts the file with `Blob.slice`, sends three or four parts in parallel, repeats a part that failed, shows the common progress, and resumes with `GET /uploads/{id}`.
- The service keeps the state of an upload in its database (the table `uploads`), which the confirmation and the outbox need anyway.
- The storage is called over the network when an upload starts, is listed, and is completed, so these calls can fail; the port of the storage has them, and the errors are told apart from the errors of the user's input.
- The check of the duration and of the format of a video is not done here but after the upload, by `ffprobe` in `video_processing` (E5), which publishes `VideoFailed` with the reason when a video does not fit; the size of a file says little about the cost of processing it.
- Avatars (E9-S3) can use the same pattern or a single presigned `PUT`, as a file of a few megabytes does not need parts.
