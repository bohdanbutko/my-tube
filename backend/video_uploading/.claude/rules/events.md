---
paths:
  - "src/video_uploading/outbox_publisher.py"
  - "src/video_uploading/adapters/outbound/postgres/events.py"
  - "src/video_uploading/domain/events.py"
  - "schemas/**"
---

# Events out

Publishes through the outbox: `video-uploads` (`VideoUploaded`, key `video_id`; the schema is `schemas/video-uploads/VideoUploaded.avsc`, registered by `mise run schemas-register` from the root). Consumes nothing.

- The container `video-uploading-outbox-publisher` (`python -m video_uploading.outbox_publisher`, the same image) publishes the outbox; it has its own settings, `PublisherSettings`: `VIDEO_UPLOADING_DATABASE_URL`, `VIDEO_UPLOADING_KAFKA_BOOTSTRAP_SERVERS`, `VIDEO_UPLOADING_SCHEMA_REGISTRY_URL`, and `VIDEO_UPLOADING_SCHEMAS_DIR` (default `schemas`). The bucket of the raw file is added to the message by the outbox adapter: it is a matter of the deployment, not of the domain.
