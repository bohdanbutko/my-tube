# Ubiquitous language

Names in code, events, and documentation must match this glossary. A new term is added here first.

| Term                    | Meaning                                                                                                                                                                 |
| ----------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Video                   | A video as a catalog entity: metadata, author, status                                                                                                                   |
| Author                  | The user who uploaded a video                                                                                                                                           |
| Upload                  | The sending of a raw file to storage in parts, from its start to its confirmation (`started`, then `confirmed`, or `cancelled` when the author gives it up)             |
| Processing again        | The request of the author of a failed video to process it once more (`ProcessingRetryRequested` in `video-uploads`); the catalog says whether it may help (`retryable`) |
| Pending avatar          | The one picture of a user on its way (`avatars/pending/<user_id>`): it becomes the avatar when the user confirms it, and the bucket forgets it after a day              |
| Part                    | A piece of a raw file that is uploaded separately (a part of the multipart upload); the last one may be small                                                           |
| Raw file                | The uploaded source file before processing                                                                                                                              |
| Processing              | Turning a raw file into a set of renditions and a preview                                                                                                               |
| Transcoding job         | A job to transcode one video in the RabbitMQ queue                                                                                                                      |
| Failure reason          | Why a video failed, a name a program can act on: `not_a_video`, `transcoding_failed`, `too_long`, `too_large`, `source_missing`, `retries_exhausted`                    |
| Attempt                 | One try of a worker at a transcoding job; a failed one is counted in the job (`attempts`)                                                                               |
| Retry queue             | The RabbitMQ queue where a job waits before its next attempt (`transcoding.retry`)                                                                                      |
| Dead letter queue (DLQ) | The RabbitMQ queue for jobs that are over for good and messages that are not jobs (`transcoding.dlq`)                                                                   |
| Rendition               | A version of a video at a specific resolution after transcoding                                                                                                         |
| Preview                 | A video's preview image                                                                                                                                                 |
| Manifest                | An HLS playlist the player uses to request segments                                                                                                                     |
| Segment                 | A short chunk of video in HLS                                                                                                                                           |
| Ready                   | The video is processed and available for watching                                                                                                                       |
| Failed                  | Video processing failed after all retries, or at once for a reason that no retry can mend                                                                               |
| Command                 | In `video_catalog`: an intention to change state (`MarkVideoReady`); its handler works through the aggregate                                                            |
| Query                   | In `video_catalog`: a question that changes nothing (`GetFeed`); its handler reads a read model, not the aggregate                                                      |
| Read model              | The data a query returns, shaped for a screen (the feed, the video page); read through an interface of the application layer                                            |
| Domain event            | In `video_catalog`: a record of what happened to a `Video` (`UploadRegistered`, `VideoBecameReady`, `ProcessingFailed`); kept for ever, never published                 |
| Event store             | In `video_catalog`: the table `video_events`, the domain events of every video, appended and never changed; the state of a video is replayed from them                  |
| Upcaster                | A step that turns a stored record of an event from one version of its structure into the next one when it is read; the stored record stays as it was written            |
| Schema version          | The version of the structure of a stored domain event (`schema_version` of `video_events`); 1 is the first                                                              |
| Optimistic concurrency  | Two writers of one video do not lock: the second append of the same version is refused (`ConcurrentChange`) and the change is decided again                             |
| Projection              | In `video_catalog` (P3): a table updated from the events of the event store, from which the read models are read; it can be rebuilt                                     |
| My videos               | The videos of the signed-in author in any status, newest upload first (`GET /me/videos`); `uploaded_at` is the time of their upload event                               |
| Wake                    | In `notification`: what tells the open streams of a process that an entry was added to the inbox (`Wake`), so they look at once; rung by the `LISTEN` of Postgres       |
| Player data             | What the player needs to play a ready video: the bucket, the manifest, the preview, the duration, the renditions                                                        |
| Feed                    | The list of ready videos                                                                                                                                                |
| Profile                 | A user's public data in the `user` context                                                                                                                              |
| Account                 | A user's credentials in the `auth` context                                                                                                                              |
| Settings                | A service's typed configuration read from environment variables                                                                                                         |
| Common library          | `libs/common`: installed as `mytube-common`, imported as `mytube_common`                                                                                                |
| Event envelope          | The metadata of an integration event (id, type, source, time, key) in Kafka headers; the payload is the Avro value                                                      |
| Outbox                  | A table in a service's database where events are written in the same transaction as the data                                                                            |
| Outbox publisher        | A separate process of a service that publishes the unpublished rows of the outbox to Kafka                                                                              |
| Unit of work            | A port that groups the changes of one use case (repositories and events) into one transaction, committed once                                                           |
| Token pair              | The access token and the refresh token that `auth` gives together at a login and at every refresh (`TokenPair`)                                                         |
| Access token            | A short-lived JWT signed by `auth`; the services verify it with the public key from the JWKS                                                                            |
| Refresh token           | A long-lived opaque string; `auth` keeps only its hash; it is exchanged for a new access token and revoked on logout                                                    |
| Service token           | A JWT that `auth` gives a service for its client id and secret (`sub` = `service:<id>`, a `scope` claim); no user is behind it (0045)                                   |
| JWKS                    | The public keys of `auth` at `/.well-known/jwks.json`, found by `kid`; a service caches them                                                                            |
| Principal               | Who a verified access token belongs to (the account id); what a service gets from the verification                                                                      |

## Video statuses

`uploaded` → `ready` or `failed`.

- There is no separate "processing" status: there is no integration event for the start of processing, so `uploaded` also means "being processed", and the client displays it that way.
- After `failed`, reprocessing is possible (for example, retrying the job from the DLQ). A `VideoReady` then arrives and the video becomes `ready`.
