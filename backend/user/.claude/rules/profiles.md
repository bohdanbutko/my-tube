---
paths:
  - "src/user/**"
---

# Profiles (E9-S1, E9-S2)

- **A profile** (`domain/profile.py`) is what others see of a user: `display_name` (1 to 50 characters), `bio` (up to 500), and the avatar (a key in the bucket of avatars, later). It has nothing secret: the account (the email, the password) is in `auth`. The first name is made from the id (`user-<last 6 digits of the id>`), not from the email: a profile is public and the email is not.
- **Created from the event** (E9-S1): the container `user-consumer` (`python -m user.consumer`, the same image) reads `identity-events` from its first event with its own consumer group `user`, so the users who signed up before the service existed get a profile too, and `UserRegistered` twice is one profile (`INSERT … ON CONFLICT DO NOTHING`: a profile that the user edited is not overwritten by a replay). An event it cannot handle goes to `identity-events.dlq` (`common` 0.7.0, `RetryPolicy`).
- **The API** (E9-S2): `GET /profiles/{user_id}` is public (404 for a profile nobody made); `PUT /profile` changes the name and the bio of **the profile of the access token**: there is no way to name another profile, so a user edits only their own. A profile that is not there yet (the event of the sign-up is a moment behind) is made by the first edit. 401 without a token (the same check of the JWKS of `auth` as in the other services), 422 with the field in `loc` for a name that is blank or too long and a bio that is too long.
- Both texts are trimmed. The name is shown to everybody, so it is not an identifier: two users may have the same one.
