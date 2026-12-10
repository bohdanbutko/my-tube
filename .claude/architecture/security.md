# Security

## Authentication

- `auth` issues a short-lived **access JWT** with an asymmetric signature and a long-lived **refresh token**. The refresh token is exchanged for a new access token; each refresh replaces the refresh token with a new one and revokes the old; the use of a revoked token is taken for theft and revokes every refresh token of the account, except within 10 seconds after the refresh that replaced it (a second tab of one browser sends the same cookie: it gets a pair of its own); logout revokes the refresh token.
- Passwords are hashed with argon2 or bcrypt.
- A wrong password and an unknown email return the same response.

## JWT verification

- JWTs are verified locally with the public key, without calling `auth` for every check.
- `auth` publishes its public keys through a JWKS endpoint. Services fetch and cache them.
- Python services use the implementation in `common`; the Rust service has its own.

## Service tokens

- A service that needs something from `auth` gets a service token with its client id and secret (`POST /service-token`), and sends it as a bearer token. The token has `sub` = `service:<client id>` and a `scope`; `auth` checks the scope of the endpoint (`email:read` for `GET /accounts/{id}/email`). A user's access token does not work there, and a service token does not work as a user's (its `sub` is not an account id). Decision 0045.
- The secrets of the clients are random, kept by the services as Secrets or `.env`; `auth` keeps only their hashes in its configuration.

## Video access

- Every video is public: there are no per-video permission checks. Every endpoint of the catalog (the feed, the page of a video, "my videos", the edit) and of `video_streaming` still needs a valid access token.
- Only signed-in users can watch: `video_streaming` verifies the JWT signature on every manifest and segment request.
- Only the author can edit a video's metadata.
- Anonymous viewing is a possible later experiment (see `backlog.md`, E13).

## Password reset

- The reset token is single-use and short-lived. `auth` stores only its hash.
- The response to a reset request is the same whether or not the email exists.
- After a new password is set, all of the user's refresh tokens are revoked.
- The token itself (inside the email link) passes through Kafka in the `PasswordResetRequested` event. That is why the event has its own `password-resets` topic with short retention, and in the Kubernetes phase topic access is restricted with ACLs: only `auth` writes and only `notification` reads.

## Storage

Clients upload files directly to object storage using time-limited presigned URLs. Services issue these URLs only after verifying the JWT.
