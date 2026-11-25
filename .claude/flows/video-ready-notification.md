# Flow: video-ready notification

**Services:** notification, frontend · **Phase:** P4 (email updates — P5) · **Stories:** E8-S1…S5, E10-S7

## Steps

1. `notification` consumes `VideoReady` (or `VideoFailed`) from `video-processing`, and `VideoUploaded` from `video-uploads` (the result does not tell the author or the title; the three topics are read independently, so the pieces come in any order).
2. When the author, the title, and the result of a video are known, it looks up the author's email in its local directory.
3. It sends an email (locally — to Mailpit).
4. It pushes a notification to the client's open tab over WebSocket or SSE.

## Email directory

`notification` does not ask `auth` for emails; it keeps its own `user_id → email` table (event-carried state transfer):

- populated from `UserRegistered`, updated on `UserEmailChanged` (both in `identity-events`, keyed by `user_id`, so per-user ordering is guaranteed);
- on first start the service replays `identity-events` from the beginning;
- notifications go out even when `auth` is down;
- the cost: after an email change, emails may briefly go to the old address.

## Notes

- Redelivering `VideoReady` does not send a second email: each video remembers the result its author was told. A video that failed and is processed again gets a second email, for the new result.
- Later: notifying the author's subscribers.
