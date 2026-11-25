---
paths:
  - "src/user/**"
---

# Profiles (E9-S1…S3)

- **A profile** (`domain/profile.py`) is what others see of a user: `display_name` (1 to 50 characters), `bio` (up to 500), and the avatar (a key in the bucket `avatars`). It has nothing secret: the account (the email, the password) is in `auth`. The first name is made from the id (`user-<last 6 digits of the id>`), not from the email: a profile is public and the email is not.
- **Created from the event** (E9-S1): the container `user-consumer` (`python -m user.consumer`, the same image) reads `identity-events` from its first event with its own consumer group `user`, so the users who signed up before the service existed get a profile too, and `UserRegistered` twice is one profile (`INSERT … ON CONFLICT DO NOTHING`: a profile that the user edited is not overwritten by a replay). An event it cannot handle goes to `identity-events.dlq` (`common` 0.7.0, `RetryPolicy`).
- **The API** (E9-S2): `GET /profiles/{user_id}` is public (404 for a profile nobody made); `PUT /profile` changes the name and the bio of **the profile of the access token**: there is no way to name another profile, so a user edits only their own. A profile that is not there yet (the event of the sign-up is a moment behind) is made by the first edit. 401 without a token (the same check of the JWKS of `auth` as in the other services), 422 with the field in `loc` for a name that is blank or too long and a bio that is too long.
- Both texts are trimmed. The name is shown to everybody, so it is not an identifier: two users may have the same one.
- **The avatar** (E9-S3, 0042): `POST /profile/avatar` (`{content_type, size}`; `image/jpeg`, `image/png`, `image/webp`, up to 2 MiB, else 422 with the field in `loc`) gives `{key, url, headers, expires_in}`: one `PUT` of exactly that length and kind to the URL, with those headers, in 10 minutes. Then `POST /profile/avatar/confirm` (`{key}`) sets it: 422 for a key outside the folder of the user, 409 when no picture is there, 503 when the storage is down; the answer is the profile. The key is `<user_id>/<uuid7>`; the file is read through `video_streaming` (`/files/avatars/<key>`). `S3AvatarStorage` signs for the public address of the storage and calls the internal one.
