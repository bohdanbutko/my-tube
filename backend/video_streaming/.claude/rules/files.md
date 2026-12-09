---
paths:
  - "src/files.rs"
  - "src/object_path.rs"
  - "src/storage.rs"
  - "src/app.rs"
  - "tests/files.rs"
  - "tests/support/storage.rs"
---

# Serving the files (E7-S3)

`GET /files/{bucket}/{key...}` gives an object of the storage to whoever has a valid token (decision 0039). One route for manifests, segments, and previews.

- **Which paths (`object_path.rs`).** Only the buckets of `VIDEO_STREAMING_BUCKETS` (`processed-videos`) are served, and the key must be a plain list of names: no empty part, no `.` or `..`, no backslash or control character. Anything else, and a missing object, is the same 404 with no detail, so the answer does not tell which buckets or objects exist. `raw-videos` can never be read here. The path comes decoded by axum, so `%2e%2e` is caught as `..`.
- **The storage (`storage.rs`).** `ObjectStore` reads with `aws-sdk-s3` (path-style addressing, any region; a connect timeout of 3 s and two attempts, as a player asks again by itself). The headers `Range` and `If-None-Match` are passed to the storage as they are and it decides: a part is a 206 (`Content-Range`), a range past the end is a 416, and a file the browser already has is a 304. The body is streamed (`ReaderStream` over the body of the SDK), a file never sits in memory.
- **The headers (`files.rs`).** `Content-Type` and `ETag` are the ones the storage has (the worker of `video_processing` sets the types), `Accept-Ranges: bytes`. A manifest is `private, max-age=60` (it may be made again); everything else is `private, max-age=31536000, immutable` (the key has the id of the video). `private` because a file is for whoever has a token, and a cache that serves many people must not give it to the others.
- **Errors.** A storage that cannot be reached, or that takes the connection and does not start to answer within 15 seconds (`RESPONSE_TIMEOUT` of `storage.rs`; the place of the request is given back), is a 503 (the detail goes to the log) and `/ready` is 503 too. A 503 because too many files are being sent has `Retry-After: 1`. A bad or missing token never reaches the storage (`rules/authentication.md`).
- **Tests.** `tests/files.rs` runs the service against a real RustFS in a container (`tests/support/storage.rs` starts it once for the test file, in a thread of its own, because every test has a runtime that ends with it), so Docker must run. The tests make their own objects.
- **No cache (I-13).** Measured with `tools/bench.py` on one machine (RustFS in a container, the service in a release build, a segment of 1.5 MB): the storage alone answers in 6.6 ms, through the service in 7.0 ms (0.4 ms more; a playlist of 1 KB 0.6 ms to 1.2 ms), and the service uses 1.9 ms of CPU and 31 MB for a segment, so one core serves about 500 segments a second, which is thousands of viewers at one segment in 6 seconds. The time is the storage's, and a cache in the memory of the service would save only that read, 6 ms on a local network. Look again when the storage is far (a cloud bucket: tens of milliseconds), and then prefer a CDN to a cache in the service: a CDN needs the files without `private` and a token it can check, which is a decision of its own.
- **A key under `pending/` is never served** (`ObjectPath::parse`): it is a picture a user sent and has not confirmed (`user`), and nobody else is to see it.
- **The key of the storage only reads** `processed-videos` and `avatars` (decision 0048, `infra/storage/access.yml`): this service cannot change or delete a file. A missing object is still a 404, not a 403.
