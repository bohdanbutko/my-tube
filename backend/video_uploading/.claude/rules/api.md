---
paths:
  - "src/video_uploading/adapters/inbound/http/**"
  - "openapi.json"
---

# The HTTP API

Every endpoint needs an access token (`Authorization: Bearer`): a missing, expired, or forged one is a **401** with `WWW-Authenticate: Bearer`; when the keys of `auth` cannot be had at all it is a **503** (`mytube_common.http.create_current_account`, built on `mytube_common.auth`).

| Endpoint                      | What it does                                                                                                                                                                                                                                                                                                                                                                                 |
| ----------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `POST /uploads`               | `{title, description, content_type, size}` -> 201 `{video_id, part_size, parts_count}`. Starts the multipart upload in the storage and keeps the record. A title is 1 to 100 characters on one line (no control characters: it is in the subject of an email), a description is up to 5000. 422 names the field                                                                                                                                                                                                                 |
| `POST /uploads/{id}/parts`    | `{numbers}` -> the presigned URLs of those parts (at most 100 at a time), each made for the exact length of its part, and the time they expire. 404 for an unknown or foreign upload                                                                                                                                                                                                         |
| `GET /uploads/{id}`           | The status and the parts the storage already has (`ListParts` is the source of truth): how an interrupted upload continues                                                                                                                                                                                                                                                                   |
| `POST /uploads/{id}/complete` | The client says it sent every part (no body). The service lists the parts itself and checks that every one is there with the length it was signed for: otherwise **409** with `missing_parts`. Then it finishes the upload in the storage and, in one transaction, marks the upload `confirmed` and writes `VideoUploaded` to the outbox. Asking again gives the same 200 and writes nothing |
| `POST /uploads/{id}/retry` | The author of a sent (confirmed) video asks for the processing again (I-34). 202, no body; 404 for a video that is not the caller's or not sent. The service only writes `ProcessingRetryRequested`; whether the video can be done again is decided by `video_processing`. |
| `GET /health`, `GET /ready`   | Liveness; readiness (503 while the database is down)                                                                                                                                                                                                                                                                                                                                         |

- The OpenAPI document says the endpoints need a bearer token (`HTTPBearer`), so the generated client has no `authorization` parameter to fill in. The Bruno requests are in `bruno/backend/video-uploading/` (log in first: the folder sends `{{access_token}}`).
