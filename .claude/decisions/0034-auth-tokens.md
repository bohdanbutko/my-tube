# 0034. Auth tokens: ES256 access JWT, opaque refresh token in an httpOnly cookie, the key from a file

**Status:** accepted · **Date:** 2026-10-20

## Context

`auth` issues the tokens of a signed-in user (E3-S2…S5). Other services verify the access token on their own with the public key (`security.md`). The client is a single-page application that calls each service directly (0019).

## Options

- Signature: ES256, RS256, EdDSA.
- Refresh token: a JWT or an opaque random string that is stored (hashed) on the server.
- Delivery to the client: both tokens in the JSON body, or the refresh token in an httpOnly cookie.
- The private key: an environment variable or a file (a Docker or Kubernetes secret mounted as a file).

## Decision

- **ES256** for the access JWT (short keys and signatures, fast signing; PyJWT and the Rust `jsonwebtoken` support it). The header has a `kid`, the public keys are published as a JWKS (E3-S5); the claims are `sub` (the account id), `iss`, `aud` (`mytube`, E14-S1: the token is meant for the services of this application), `iat`, `exp`. The lifetime is minutes.
- The **refresh token is an opaque random string** (32 bytes); the database holds only its SHA-256 hash, the expiry, and the revocation time, so that logout can revoke it. The lifetime is weeks. Its rotation is E14-S6: every refresh revokes the old token and sets a new one, and the use of a revoked token ends every session of the account.
- **The access token is returned in the JSON body** of `POST /login` (`access_token`, `token_type`, `expires_in`); the client keeps it in memory and sends it as `Authorization: Bearer`. **The refresh token is set as an httpOnly cookie** (`HttpOnly`, `SameSite=Strict`, `Secure` unless the setting `AUTH_COOKIE_SECURE=false` turns it off for plain-HTTP development, `Max-Age` of the refresh lifetime), so a script on the page cannot read it. `POST /refresh` and `POST /logout` read it from the cookie; logout clears it. After a page reload the client calls `/refresh` to get a new access token.
- CORS of `auth` allows credentials (`allow_credentials`), with the origins listed explicitly (never `*`); the client sends its requests with `credentials: "include"`.
- The private key is a **PEM file**, its path in `AUTH_JWT_PRIVATE_KEY_FILE`. In Compose it is a file secret, locally a mise task creates it in a folder that git ignores, tests generate a key in memory.
- A wrong password and an unknown email give the same response and cost the same work: for an unknown email the password is verified against a dummy hash.

## Consequences

- A cross-site scripting hole cannot steal the refresh token. The price: CORS with credentials, and the cookie has to be protected against cross-site request forgery: `SameSite=Strict`, state-changing endpoints are POST with a JSON body, and only the listed origins pass CORS. This needs the client and `auth` on the same site (the same registrable domain: `localhost` with different ports locally, subdomains of one domain in the cloud); on different sites the cookie would need `SameSite=None`, and the decision would be revisited.
- Cookies ignore ports: locally the cookie of `auth` also goes to the other services on `localhost`, which ignore it.
- Browsers differ on the `Secure` cookies over plain HTTP on `localhost`, hence the setting.
- Rotating the signing key means publishing several public keys in the JWKS; the `kid` is there for it.
- Nothing limits the number of login attempts yet (rate limiting and lockout are a later step).
- Rotation has a grace window (I-50): a token that a refresh replaced gets a pair of its own for `AUTH_REFRESH_GRACE` (10 s) after the refresh, because two tabs of one browser send the same cookie at the same moment. Only a replaced token counts (`replaced_by`); a token revoked by a logout or a password change is never a retry. For those seconds a stolen old cookie works too.
