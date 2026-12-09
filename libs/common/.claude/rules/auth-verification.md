---
paths:
  - "src/mytube_common/auth/**"
---

# Verifying access tokens

`mytube_common.auth` has no web framework in it (the FastAPI dependency that turns its errors into HTTP is `mytube_common.http.create_current_account`, `rules/http.md`). A service builds one `JwtVerifier(JwksClient(url, http_client), issuer, audience)` at start (the URL is `<auth>/.well-known/jwks.json`, the issuer and the audience are the `AUTH_JWT_ISSUER` and `AUTH_JWT_AUDIENCE` of `auth`; a token meant for another audience, or for none, is refused: E14-S1, 0.11.0) and calls `await verifier.verify(bearer_token(authorization_header))`, which returns a `Principal(account_id)`. Turning the errors into HTTP is done by that dependency:

- `InvalidToken` (a missing, expired, forged, or foreign token) is a **401** with `WWW-Authenticate: Bearer`;
- `JwksUnavailable` (auth cannot be reached and no key is known yet) is a **503**: it is not the fault of the token.

Rules the code keeps, each with a test that fails without it: the algorithm is fixed to ES256 and never read from the token; `exp`, `iss`, and `sub` are required; the keys are cached (TTL 300 s, like the `Cache-Control` of the endpoint) and fetched again for an unknown `kid` at most every 30 s, so made-up key ids cannot make a service hammer `auth`; requests that arrive together share one fetch; when `auth` is down the known keys stay in use. The audience claim comes with E14-S1.


## Asking `auth` for something (0.12.0)

`AuthClient(base_url, http_client, client_id, client_secret)` (0045) is what a service uses to ask `auth` for the email of a user: `await client.email_of(user_id)` returns the address, or `None` for an account that does not exist. It gets a service token with the client id and secret, keeps it until 30 seconds before it expires, and takes a new one once when `auth` answers 401. Every other failure (`auth` down, 5xx, a secret `auth` does not know) is `AuthUnavailable`: a consumer lets it go, and the retries and the dead letters of E2-S8 handle it.

`JwksClient` counts the minimum interval from the last *attempt*, not from the last success: while `auth` is down and no key was ever had, a request does not call it again before the interval ends, and every such request is `JwksUnavailable` (a 503), never `UnknownKey` (a 401).
