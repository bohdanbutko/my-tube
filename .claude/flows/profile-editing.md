# Flow: editing the user

**Services:** frontend, user, auth, notification · **Phase:** P5 · **Stories:** E9-S2, E9-S3, E3-S6, E8-S5, E10-S8

## Steps

- **Profile:** the client updates profile data in `user`. Users can edit only their own profile.
- **Avatar:** `user` issues a presigned URL → the client uploads the file directly to object storage → confirms with `user`. Same pattern as video upload.
- **Password change:** in `auth`. All refresh tokens are revoked afterwards.
- **Email change:** in `auth`; publishes `UserEmailChanged` to `identity-events` through the outbox → `notification` updates its directory.

## Notes

- The account (email, password) and the profile (public data) live in different services — see `architecture/overview.md`.
- Until `UserEmailChanged` is processed, notifications may briefly go to the old address.
