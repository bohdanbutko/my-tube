# Flow: login, refresh, logout

**Services:** frontend, auth (+ every service that verifies JWTs) · **Phase:** P1 · **Stories:** E3-S2…S5, E2-S6, E7-S2, E10-S2

## Steps

1. **Login:** the client sends an email and a password → `auth` checks the password → issues an access JWT (short-lived) and a refresh token (long-lived).
2. **Requests:** the client sends the access JWT. Services verify the signature with the public key from `auth`'s JWKS (keys are cached).
3. **Refresh:** when the access token expires, the client exchanges the refresh token for a new access token.
4. **Logout:** `auth` revokes the refresh token.

## Notes

- A wrong password and an unknown email return the same response.
- A revoked or expired refresh token is rejected.
- Access token renewal is invisible to the user.
- Details: `architecture/security.md`.
