# 0045. Service tokens: how a service asks `auth` for an email

**Status:** accepted · **Date:** 2026-11-27 · **Changes:** 0013 (the directory of emails in `notification` is gone)

## Context

E14-S2: `UserRegistered` carries the email, and `identity-events` keeps its messages without a limit, so deleting a user's data would never reach them. The email has to leave the events, and the consumers that need it (`notification`, `user`) have to ask `auth`. Nothing authenticates a service to another service yet: an open "email by account id" endpoint would be worse than the email in Kafka, which is at least under the topic ACLs.

## Options

- **Where the clients live:** a table with the secrets as hashes (can be changed at run time, but needs a migration and a way to manage it), or the configuration of `auth` (a fixed list of two or three services, changed with a deploy).
- **What a service token is:** the same kind of JWT as an access token (the services already know how to verify it) with a `sub` that names a service and a `scope` claim, or an opaque token that `auth` looks up.
- **Other ways rejected earlier:** compaction with tombstones (the history of the user's events collapses, and there is no deletion of an account to need it), postponing.

## Decision

- **The clients are configuration.** `AUTH_SERVICE_CLIENTS` is a JSON object from a client id to the SHA-256 of its secret. The secret is random and long (`new_secret`), so a fast hash is enough, as for the refresh tokens. The services get their secret from a Kubernetes Secret or `.env`; the hash is in the configuration of `auth`.
- **`POST /service-token`** takes `client_id` and `client_secret` and returns a JWT signed like an access token: `iss`, `aud`, `exp` as usual, `sub` = `service:<client id>`, `scope` = `email:read`. The lifetime is the one of an access token. Wrong credentials are `401`, whichever part was wrong.
- **`GET /accounts/{id}/email`** accepts only a token that has the scope `email:read`; a user's access token, a token without the scope, or no token is `401`. An unknown account is `404`. Both endpoints are left out of the OpenAPI file: the browser client does not use them.
- **A service token is never a user's token.** Its `sub` is not a UUID, so `JwtVerifier` of `common` and the verification of `auth` itself reject it, and the scope is checked by `auth` for the one endpoint that needs it.
- **The client** (get a token, keep it until shortly before it expires, ask for an email) is one class in `common`, released as 0.12.0 with the services that use it.
- **The field `email` is deprecated, not removed.** First it gets a default `""` (compatible with the versions before it) and `auth` stops filling it. Removing it would be the second step, but `FULL_TRANSITIVE` checks a new version against **every** earlier one, and the first versions had the field without a default: a reader of the first version cannot read a message without it, so the registry refuses the version (found on 2026-11-27 when `schemas-register` rejected it in a registry that had the history; the first attempt of this decision, with the removal, was reverted). The same holds for `PasswordResetRequested` (I-52). A field is really removed only with a new event type (a new record name), or by changing the compatibility of the subject, neither of which is worth it for a field that is always empty.

## Consequences

- **The messages already in `identity-events` keep their addresses.** Publishing without the address stops new leaks only; the topic is kept without a limit, so the old messages stay until the topic is emptied (for this project: delete and create the topic again, or set a retention and wait). Nothing in the application deletes an account yet, so this is a step to do together with that feature.

- A client is added or its secret rotated by changing the configuration of `auth` and restarting it.
- `POST /service-token` has no attempt limit: a secret of 32 random bytes cannot be guessed, and the limits of 0044 protect passwords, which can.
- A consumer now depends on `auth` being up to learn an address: its retries and the dead letters (0027) already cover a service that is down.
