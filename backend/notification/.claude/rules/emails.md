---
paths:
  - "src/notification/application/**"
  - "src/notification/domain/**"
  - "src/notification/adapters/**"
---

# The emails (E8-S1…S3, E8-S5, E8-S6, E14-S2)

The container `notification-consumer` reads three topics (`password-resets`, `video-uploads`, `video-processing`) with its own consumer group, `notification`, from the beginning (a tolerant reader: only the fields it uses, `adapters/inbound/messaging/events.py`). A handler calls `Notifications` (`application/notifications.py`).

- **No address of its own.** The service keeps no addresses (E14-S2, decision 0045): when an email is to be sent it asks `auth` for the address of the author (`AuthClient.email_of` of `common` 0.12.0, with the service token of the client `notification`), so an address that changed is the one used, and nothing personal outlives the account in this database. An author `auth` does not know is not emailed (the entry in the application is made anyway). When `auth` cannot be asked (`AuthUnavailable`) the consumer stops and the event is delivered again, like a mail server that is down. `UserRegistered` and `UserEmailChanged` are no longer read; the topic `identity-events` is not in the rights of the service.
- **The videos** (`videos`): `VideoUploaded` gives the author and the title, `VideoReady` or `VideoFailed` the result. The topics are independent, so these come in any order: each event fills only its part (`VideoRecord`, `domain/video_record.py`), and after each one the service tries to deliver.
- **When an email is sent:** the author, the title, and the result are known, and the author has not been told this result (`emailed`).
- **Once for each result:** `notified` remembers the result that was told, so an event that comes twice sends no second email. A video that failed and is processed again gets a second email when it is ready.
- **At least once:** the email is sent before the video is marked as told, in one transaction with the row of the video locked (`SELECT … FOR UPDATE`). A stop between the two sends it again after the restart, never loses it. When the mail server is down the handler fails, the offset is not committed, and the event is delivered again.
- **The words** are in `application/messages.py`: the reasons of `VideoFailed` as sentences; a reason it does not know gets the message of the event.
- **Dead letters (E2-S8, `common` 0.7.0):** an event the handler cannot make anything of is tried 3 times and goes to `<topic>.dlq` (`video-uploads.dlq`, `video-processing.dlq`) with the error in its headers; a message that cannot be read at all (the earliest events of the dev topic have no `ce_id`) goes there at once, so it no longer holds the directory back. A mail server that is down (`SMTPException`) or a database that is down is not a poison: the consumer stops, starts again, and the event is delivered again.

## A link to set a new password (E8-S6)

- **`PasswordResetRequested`** (`password-resets`, from `auth`; fields `user_id` and `reset_link`, no address since I-52) gives the link (`Notifications.password_reset_requested`). It is sent to the address `auth` has of the user, asked with the service token like the others (an unknown user gets nothing; an `auth` that is down fails the event, which is delivered again). Each event is emailed once: the id of the event is written down (`reset_emails`) in the transaction that sends the email, so a delivery again sends nothing, and a failure of the mail server rolls the note back (at least once, like the other emails). Two requests are two events and two emails. The text says what to do when it was not the user.
- The topic has a short life (1 hour) because the link carries a secret, and so does its dead-letter topic `password-resets.dlq`.
