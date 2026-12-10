# Flow: sign-up

**Services:** frontend, auth, user · **Phase:** P1 (profiles come later) · **Stories:** E3-S1, E10-S2, E9-S1

## Steps

1. The client sends an email and a password to `auth`.
2. `auth` checks that the email is unique, hashes the password, creates the account, and writes `UserRegistered` to the outbox in the same transaction.
3. The outbox publishes `UserRegistered` to `identity-events`.
4. `user` creates a profile.

## Notes

- `user` is built after `auth`, so on first start it replays `identity-events` from the beginning. That is why the topic has long retention.
- The profile appears with a delay after sign-up (eventual consistency).
