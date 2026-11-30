---
paths:
  - "src/jwks.rs"
  - "src/token.rs"
  - "src/authentication.rs"
  - "tests/jwks.rs"
  - "tests/token.rs"
  - "tests/support/**"
---

# Checking the token (E7-S2)

The same rules as `mytube_common.auth` (Python), written again because `common` is not available here (0039). Each rule has a test that fails without it.

- **`jwks.rs`, the keys of auth.** `JwksClient::key_for(kid)` gives the public key of a token. The keys are kept for 300 seconds (the `Cache-Control` of the endpoint of `auth`); after that, and when a token names a key nobody knows (auth rotated its key), they are fetched again, but **not more often than every 30 seconds**, so tokens with made-up key ids cannot turn into requests to `auth`. Requests that arrive together share one fetch (a `Mutex` is the queue). When `auth` is down the known keys stay in use (`KeyError::Unavailable` only when nothing is known). The clock is a parameter (`with_settings`), so the tests move time by hand.
- **`token.rs`, the token.** `TokenVerifier::verify` accepts only **ES256**; the algorithm is fixed in the code and never read from the token (the header of a token is chosen by whoever made it). `exp`, `iss`, `aud`, and `sub` are required, the issuer must be `VIDEO_STREAMING_JWT_ISSUER`, the audience must be `VIDEO_STREAMING_JWT_AUDIENCE`, the subject must be an account id (UUID), and the clocks of two machines get 10 seconds of leeway. `TokenError::Invalid` is the fault of the token (401); `TokenError::KeysUnavailable` is not (503).
- **`authentication.rs`, the glue with axum.** A handler that takes a `Principal` as an argument is reached only by a request with a valid token (`FromRequestParts`). A 401 has `WWW-Authenticate: Bearer` and always the same text (`the token is not valid`): the reason, which says how the check is made, goes to the log; a 503 says only that the token cannot be checked now (the detail goes to the log).
- The tests sign tokens with two fixed ES256 key pairs (`tests/support/keys.rs`, not secrets) and talk to a stand-in of `auth` that serves the keys, counts the requests, and can go down (`tests/support/mod.rs`).
