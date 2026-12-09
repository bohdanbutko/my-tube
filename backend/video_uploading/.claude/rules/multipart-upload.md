---
paths:
  - "src/video_uploading/application/**"
  - "src/video_uploading/domain/**"
  - "src/video_uploading/adapters/outbound/s3/**"
  - "src/video_uploading/adapters/outbound/postgres/repository.py"
---

# How an upload works

Decision 0036; the flow is in `flows/video-upload.md`.

- The service chooses the size of a part (16 MiB, larger when a file would need more than 10,000 parts) and the client follows it. The client `PUT`s the bytes of a part to its URL; the storage refuses a part of any other length than the one signed.
- The object is `raw-videos/{video_id}/source`; no name from the user is used in a key. The storage is told the content type when the upload starts.
- The storage is started first and the record second: if the database fails in between, what is left is an upload nobody uses, which the lifecycle rule of the bucket aborts after a day (`mise run storage-buckets` at the root sets the rule and the CORS of the bucket).
- The URLs are signed for `STORAGE_PUBLIC_ENDPOINT`, the address of the browser (a signature covers the host); the calls of the service go to `STORAGE_ENDPOINT`. In Compose that is `localhost:9000` and `storage:9000`.
- `boto3` runs in threads (`asyncio.to_thread`) in one adapter, `adapters/outbound/s3/storage.py` (`aioboto3` was measured and rejected, 0036).
- Confirming does not trust the client with etags: the parts and their names come from `ListParts`. The storage forgets an upload when it is finished, so if the database fails after that, the next try finds no upload in the storage but finds the object of the right size (`HeadObject`) and goes on to confirm. The row of the upload is read `FOR UPDATE` at the start and held until the commit, **the calls to the storage too** (a connection is held while the storage puts the parts together): a second confirmation at the same moment waits and finds the upload confirmed, so the upload is finished once and the event is written once, and a cancellation waits and finds it sent (409) instead of deleting the record under a finished upload.
