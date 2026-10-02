# Flow: password reset

**Services:** frontend, auth, notification · **Phase:** P5 · **Stories:** E3-S7, E3-S8, E8-S6, E10-S9, E12-S7

## Steps

1. The client sends an email to `auth`.
2. If the account exists, `auth` creates a single-use, short-lived token, stores its hash, and publishes `PasswordResetRequested` with the reset link to `password-resets` through the outbox.
3. `auth` responds the same way whether or not the email exists.
4. `notification` sends an email with the link (locally — to Mailpit).
5. The user follows the link and sets a new password.
6. `auth` validates the token, changes the password, marks the token as used, and revokes all of the user's refresh tokens.

## Notes

- The token passes through Kafka, so `password-resets` has short retention and, in the Kubernetes phase, ACLs. Details: `architecture/security.md`.
- A used or expired token is rejected.
