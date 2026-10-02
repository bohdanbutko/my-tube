# Flow: sign-up

**Services:** frontend, auth, user, notification · **Phase:** P1 (profiles and the email directory come later) · **Stories:** E3-S1, E10-S2, E9-S1, E8-S1

## Steps

1. The client sends an email and a password to `auth`.
2. `auth` checks that the email is unique, hashes the password, creates the account, and writes `UserRegistered` to the outbox in the same transaction.
3. The outbox publishes `UserRegistered` to `identity-events`.
4. `user` creates a profile.
5. `notification` adds the email to its directory.

## Notes

- `user` and `notification` are built after `auth`, so on first start they replay `identity-events` from the beginning. That is why the topic has long retention.
- The profile appears with a delay after sign-up (eventual consistency).
