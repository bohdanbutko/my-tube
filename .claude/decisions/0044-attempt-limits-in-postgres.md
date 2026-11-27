# 0044. Limits on the attempts to log in, sign up, and refresh: counters in the Postgres of `auth`

**Status:** accepted · **Date:** 2026-11-26

## Context

E14-S3: nothing stops a script from trying passwords for one email, or from signing up thousands of accounts. A limit needs a counter that lives between requests.

## Options

- **Where the counters live:** in the memory of the process (simple, but every pod counts alone and a restart forgets everything), Redis (the usual choice of large systems, but a new component in Compose and in the cluster for one feature), a table in the Postgres of `auth` (works with many pods and survives a restart, no new component).
- **What is counted:** an email, an address, or both.

## Decision

- **A table `attempt_counters`** in the `auth` database: a key, the number of attempts in the current window, the start of the window, and the end of the lock. One statement (`INSERT … ON CONFLICT DO UPDATE`) counts an attempt and sets the lock, so attempts at the same moment are all counted.
- **Login:** the wrong passwords are counted by the email (5) and by the address (30) within 15 minutes; a key that reaches the limit is locked for 15 minutes. While a key is locked, even the right password gets `429` with `Retry-After`, and the password is not checked, so the answer does not depend on it. An email that does not exist is counted the same way (otherwise the lock would show which emails exist). The email is kept as a hash in the counter. A good login clears the counter of the email.
- **Sign-up** is limited by the address (every attempt counts), **refresh** by the address (only the tokens that do not work count).
- The limits live in the application layer as wrappers (`LimitedLogin`, `LimitedRegisterAccount`, `LimitedRefresh`) around the use cases, which stay as they were. The limits are settings (`AUTH_LOGIN_MAX_FAILURES_PER_EMAIL`, …). Compose and the cluster raise the sign-up limit, because the e2e tests sign up many users from one address.
- The address is the one of the connection (`request.client.host`). Behind a proxy the address of the client is known only if uvicorn is told to trust the proxy (`--forwarded-allow-ips`); without it all clients look like one address. This is for the cloud phase.

## Consequences

- An attacker who knows an email can keep it locked by failing again and again (a denial of service for that user). The cost of the other choice (no lock) is guessing without limit, so the lock stays; a longer-term answer is a lock that grows with the repeats, or a CAPTCHA.
- Every failed login writes to the database. A task inside each `auth` process (`CleanAttemptCounters`, every `AUTH_ATTEMPT_CLEANUP_INTERVAL`) deletes the counters whose window and lock are over (I-51); several pods delete the same rows harmlessly.
- One counter per key and a fixed window, not a sliding one: a client can make twice the limit around the edge of two windows. Fine for this limit.
