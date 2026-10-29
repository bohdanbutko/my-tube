---
paths:
  - "src/auth/adapters/inbound/http/**"
  - "openapi.json"
---

# The HTTP API

| Endpoint                     | What it does                                                                                                                                          |
| ---------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------- |
| `POST /accounts`             | Sign-up. 201 with the id, 409 for a taken email, 422 for invalid input (the password is never echoed)                                                 |
| `POST /login`                | Checks the password. Access token (ES256 JWT) in the body, refresh token in an httpOnly `SameSite=Strict` cookie (0034). One 401 for every wrong pair |
| `POST /refresh`              | The refresh cookie gives a new access token; 401 and the cookie dropped if the token is unknown, expired, or revoked                                  |
| `POST /logout`               | Revokes the refresh token and drops the cookie; 204 whether or not there was a token                                                                  |
| `GET /.well-known/jwks.json` | The public key (a JWKS with the `kid` of the tokens), cacheable for 5 minutes, for the services that verify tokens                                    |
| `GET /health`, `GET /ready`  | Liveness; readiness (answers 503 while the database is down)                                                                                          |
