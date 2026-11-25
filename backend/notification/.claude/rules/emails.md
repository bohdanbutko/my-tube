---
paths:
  - "src/notification/application/**"
  - "src/notification/domain/**"
  - "src/notification/adapters/**"
---

# The directory and the emails (E8-S1…S3)

The container `notification-consumer` reads three topics with its own consumer group, `notification`, from the beginning (a tolerant reader: only the fields it uses, `adapters/inbound/messaging/events.py`). A handler calls `Notifications` (`application/notifications.py`).

- **The directory** (`emails`): `UserRegistered` of `identity-events` fills `user_id → email`. The topic is kept without a limit, so a service that starts later learns every user from the first one. The service never asks `auth`, so it sends emails when `auth` is down.
- **The videos** (`videos`): `VideoUploaded` gives the author and the title, `VideoReady` or `VideoFailed` the result. The three topics are independent, so these come in any order: each event fills only its part (`VideoRecord`, `domain/video_record.py`), and after each one the service tries to deliver.
- **When an email is sent:** the author, the title, the result, and the address of the author are all known, and the author has not been told this result (`notified`). `UserRegistered` also delivers the videos of that user that were waiting for an address.
- **Once for each result:** `notified` remembers the result that was told, so an event that comes twice sends no second email. A video that failed and is processed again gets a second email when it is ready.
- **At least once:** the email is sent before the video is marked as told, in one transaction with the row of the video locked (`SELECT … FOR UPDATE`). A stop between the two sends it again after the restart, never loses it. When the mail server is down the handler fails, the offset is not committed, and the event is delivered again.
- **The words** are in `application/messages.py`: the reasons of `VideoFailed` as sentences; a reason it does not know gets the message of the event.
- A message that cannot be read at all (the earliest events of the dev topic have no `ce_id`) stops the consumer and is read again: the retries and the dead-letter topic are E2-S8.
