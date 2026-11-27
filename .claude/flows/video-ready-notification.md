# Flow: video-ready notification

**Services:** notification, frontend · **Phase:** P4 (email updates — P5) · **Stories:** E8-S1…S5, E10-S7

## Steps

1. `notification` consumes `VideoReady` (or `VideoFailed`) from `video-processing`, and `VideoUploaded` from `video-uploads` (the result does not tell the author or the title; the topics are read independently, so the pieces come in any order).
2. When the author, the title, and the result of a video are known, it asks `auth` for the author's email.
3. It sends an email (locally — to Mailpit).
4. It tells the author in the application, too: an entry in the inbox that the open tab of the client receives over SSE (`GET /notifications/stream`, 0041), whether or not the address or the mail server is there.

## The address comes from `auth`

`notification` keeps no addresses (E14-S2, decision 0045). It asks `auth` (`GET /accounts/{id}/email`) with a service token, at the moment it sends the email:

- an address that changed is the one used, and no personal data stays in this service after the account is gone;
- the cost: when `auth` is down no email is sent; the consumer stops and the event is delivered again when `auth` is back (the entry in the application does not wait for `auth`).

## Notes

- Redelivering `VideoReady` does not send a second email: each video remembers the result its author was told. A video that failed and is processed again gets a second email, for the new result.
- Later: notifying the author's subscribers.
