---
paths:
  - "src/notification/application/**"
  - "src/notification/domain/**"
  - "src/notification/adapters/**"
---

# The directory and the emails (E8-S1…S3, E8-S5, E8-S6)

The container `notification-consumer` reads three topics with its own consumer group, `notification`, from the beginning (a tolerant reader: only the fields it uses, `adapters/inbound/messaging/events.py`). A handler calls `Notifications` (`application/notifications.py`).

- **The directory** (`emails`): `UserRegistered` of `identity-events` fills `user_id → email`. The topic is kept without a limit, so a service that starts later learns every user from the first one. The service never asks `auth`, so it sends emails when `auth` is down.
- **The videos** (`videos`): `VideoUploaded` gives the author and the title, `VideoReady` or `VideoFailed` the result. The three topics are independent, so these come in any order: each event fills only its part (`VideoRecord`, `domain/video_record.py`), and after each one the service tries to deliver.
- **When an email is sent:** the author, the title, the result, and the address of the author are all known, and the author has not been told this result (`notified`). `UserRegistered` also delivers the videos of that user that were waiting for an address.
- **Once for each result:** `notified` remembers the result that was told, so an event that comes twice sends no second email. A video that failed and is processed again gets a second email when it is ready.
- **At least once:** the email is sent before the video is marked as told, in one transaction with the row of the video locked (`SELECT … FOR UPDATE`). A stop between the two sends it again after the restart, never loses it. When the mail server is down the handler fails, the offset is not committed, and the event is delivered again.
- **The words** are in `application/messages.py`: the reasons of `VideoFailed` as sentences; a reason it does not know gets the message of the event.
- **Dead letters (E2-S8, `common` 0.7.0):** an event the handler cannot make anything of is tried 3 times and goes to `<topic>.dlq` (`identity-events.dlq`, `video-uploads.dlq`, `video-processing.dlq`) with the error in its headers; a message that cannot be read at all (the earliest events of the dev topic have no `ce_id`) goes there at once, so it no longer holds the directory back. A mail server that is down (`SMTPException`) or a database that is down is not a poison: the consumer stops, starts again, and the event is delivered again.

## An address that changes, and a link to set a new password (E8-S5, E8-S6)

- **`UserEmailChanged`** (`identity-events`, fields `user_id` and `email`, the new address) is handled like `UserRegistered`: the directory takes the address of the user, and the videos that waited for one are delivered (`Notifications.email_changed`). The topic is ordered by user, so a replay from the start ends with the newest address. A notification that is already on its way may still go to the old address: the cost of a local copy (`flows/video-ready-notification.md`).
- **`PasswordResetRequested`** (`password-resets`, from `auth`) gives the email with the link (`Notifications.password_reset_requested`). It is sent to the address **in the event**, not the one of the directory: the event is the word of `auth`, and the link must reach whoever `auth` meant. Each event is emailed once: the id of the event is written down (`reset_emails`) in the transaction that sends the email, so a delivery again sends nothing, and a failure of the mail server rolls the note back (at least once, like the other emails). Two requests are two events and two emails. The text says what to do when it was not the user.
- The topic has a short life (1 hour) because the link carries a secret, and so does its dead-letter topic `password-resets.dlq`.
